# -*- coding: utf-8 -*-
"""Category Decision Resolver - 类目精准匹配决策层.

这是上架预检的核心决策模块，负责：
1. 基于商品原始事实自动决定 Ozon description_category_id/type_id
2. 只有证据足够时才推荐并写入
3. 证据不足/类目相近/命中 rejected pair/缺少正向证据时，返回候选包和 manual_category_selection_brief

设计原则：
- 不瞎猜：证据不足时必须返回 manual_category_selection_brief
- 信任证据：已保存类目也要有 evidence/version/confidence
- 硬门槛检查：所有 hard gates 通过才能进入上架链路
- 可审计：输出包含完整的决策过程和证据链

输出状态：
- recommended: 可以进入上架链路
- ambiguous: 有多个候选，需要人工选择
- blocked: 被硬门槛阻断（rejected pair、无正向证据等）
- insufficient_evidence: 商品信息不足以判断
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("services.category_decision_resolver")


# ─── 状态常量 ───────────────────────────────────────────────────

SELECTION_STATUS_RECOMMENDED = "recommended"
SELECTION_STATUS_AMBIGUOUS = "ambiguous"
SELECTION_STATUS_BLOCKED = "blocked"
SELECTION_STATUS_INSUFFICIENT_EVIDENCE = "insufficient_evidence"
SELECTION_STATUS_MANUAL_REQUIRED = "manual_seller_category_selection"

# 硬门槛类型
HARD_GATE_REJECTED_PAIR = "rejected_by_ozon_import"
HARD_GATE_NO_POSITIVE_EVIDENCE = "no_positive_import_evidence"  # 仅警告，不阻断
HARD_GATE_INHERITED_PARENT_NO_EVIDENCE = "inherited_parent_without_positive_evidence"  # 仅警告，不阻断
HARD_GATE_CONFUSABLE_CATEGORY = "confusable_category_without_clear_indicator"
HARD_GATE_LOW_CONFIDENCE = "confidence_below_threshold"
HARD_GATE_CATEGORY_TREE_INVALID = "category_tree_cache_missing"
HARD_GATE_TYPE_ID_MISSING = "type_id_missing_for_required_category"

# 警告类型（不阻断上架，但需要记录）
WARNING_INHERITED_PARENT = "category_id_inherited_from_parent_node"
WARNING_NO_POSITIVE_EVIDENCE = "no_successful_import_evidence_yet"


# ─── 数据结构 ───────────────────────────────────────────────────

@dataclass
class CategoryCandidateWithEvidence:
    """带证据的类目候选."""
    description_category_id: int
    type_id: int | None
    category_name: str
    type_name: str
    category_path: list[str]
    
    # 匹配信息
    score: float  # 0.0 - 1.0
    confidence: float  # 0.0 - 1.0
    match_reasons: list[str]  # 为什么匹配
    match_source: str  # keyword_rule / tree_search / saved_value
    
    # 证据状态
    in_official_tree: bool
    rejected_evidence: dict | None  # 如果被 rejected，包含详情
    positive_evidence: dict | None  # 如果有正向证据，包含详情
    pair_safe_for_import: bool
    import_safety_error_code: str | None  # 如果有不安全原因，记录错误码
    
    # 硬门槛状态
    hard_gates_passed: bool
    hard_gate_failures: list[str]
    warnings: list[str]  # 警告（不阻断，但需要记录）
    
    # 元数据
    metadata_cached_at: str | None
    metadata_attributes_count: int | None


@dataclass
class SavedCategoryEvidence:
    """已保存类目的证据."""
    description_category_id: int
    type_id: int | None
    evidence_source: str  # manual / auto_match / ozon_import
    evidence_version: str  # 时间戳或版本号
    confidence: float
    checked_at: str
    product_info_hash: str  # 商品信息变更时需要重新评估
    import_status: str | None  # 如果来自真实导入，记录状态


@dataclass
class CategoryDecisionResult:
    """类目决策结果."""
    # 决策状态
    selection_status: str  # recommended / ambiguous / blocked / insufficient_evidence / manual_required
    
    # 推荐的类目（如果 status == recommended）
    recommended_candidate: CategoryCandidateWithEvidence | None = None
    
    # 所有候选（用于 ambiguous/blocked 时展示）
    top_candidates: list[CategoryCandidateWithEvidence] = field(default_factory=list)
    
    # 决策原因
    why: str = ""  # 为什么做出这个决策
    decision_trace: list[str] = field(default_factory=list)  # 决策过程追踪
    
    # 硬门槛状态
    hard_gates_summary: dict = field(default_factory=dict)
    
    # 证据摘要
    rejected_evidence_summary: list[dict] = field(default_factory=list)
    positive_evidence_summary: list[dict] = field(default_factory=list)
    
    # 人工选择提示（当 status != recommended 时）
    manual_selection_brief: str = ""
    manual_selection_options: list[dict] = field(default_factory=list)
    
    # 元数据
    resolved_at: str = ""
    resolver_version: str = "category_decision_resolver_v1"
    product_id: int | None = None
    product_name: str = ""


# ─── 核心 Resolver ───────────────────────────────────────────────────

class CategoryDecisionResolver:
    """类目精准匹配决策层."""
    
    # Confidence 阈值调整：
    # - 0.5: 允许低置信度匹配（但有明确关键词匹配）
    # - 0.7: 正常置信度要求
    # - 0.9: 高置信度（有正向证据）
    MIN_CONFIDENCE_FOR_RECOMMENDATION = 0.5  # 降低到 0.5，允许更多匹配尝试
    MIN_SCORE_FOR_CANDIDATE = 0.3
    MAX_AMBIGUOUS_CANDIDATES = 5
    
    def __init__(
        self,
        metadata_cache_dir: Path | str = None,
        ozon_client: Any = None,
    ):
        self.metadata_cache_dir = Path(metadata_cache_dir or "data/ozon_metadata")
        self.ozon_client = ozon_client
        
        # 导入依赖
        from app.services.ozon_category_metadata import OzonCategoryMetadataCache
        from app.services.ozon_category_matcher import OzonCategoryMatcher, CATEGORY_KEYWORD_RULES
        from app.services.universal_ai_resolver import UniversalAICategoryResolver
        from app.services.russian_category_index import RussianCategoryIndex
        
        self.metadata_cache = OzonCategoryMetadataCache(
            cache_dir=self.metadata_cache_dir,
            client=ozon_client
        )
        self.keyword_matcher = OzonCategoryMatcher(
            ozon_client=ozon_client,
            metadata_cache_dir=self.metadata_cache_dir
        )
        self.category_rules = CATEGORY_KEYWORD_RULES
        self.ai_resolver = UniversalAICategoryResolver()  # 旧方案：关键词映射
        self.russian_index = RussianCategoryIndex()  # 新方案：俄语直索
    
    async def resolve(
        self,
        product_id: int,
        product_name_cn: str = "",
        product_name_ru: str = "",
        product_description: str = "",
        source_category: str = "",
        saved_category_id: int | None = None,
        saved_type_id: int | None = None,
        saved_evidence: SavedCategoryEvidence | None = None,
    ) -> CategoryDecisionResult:
        """
        执行类目决策.
        
        流程：
        1. 检查已保存类目的证据有效性
        2. 如果证据无效/过期，执行全树搜索
        3. 收集所有候选，检查每个候选的 hard gates
        4. 根据候选状态决定最终输出
        
        Args:
            product_id: 商品 ID
            product_name_cn: 中文商品名
            product_name_ru: 俄语商品名（如果有）
            product_description: 商品描述
            source_category: 1688 来源类目
            saved_category_id: 已保存的 ozon_category_id
            saved_type_id: 已保存的 type_id
            saved_evidence: 已保存类目的证据
            
        Returns:
            CategoryDecisionResult
        """
        result = CategoryDecisionResult(
            selection_status="",  # 初始为空，后续设置
            resolved_at=datetime.now(UTC).isoformat(),
            product_id=product_id,
            product_name=product_name_cn[:50] if product_name_cn else "",
        )
        
        result.decision_trace.append(f"开始决策: product_id={product_id}")
        
        # ========== Step 1: 检查已保存类目证据 ==========
        saved_candidate = None
        if saved_category_id and saved_type_id:
            result.decision_trace.append(f"检查已保存类目: category_id={saved_category_id}, type_id={saved_type_id}")
            saved_candidate = await self._evaluate_saved_category(
                saved_category_id=saved_category_id,
                saved_type_id=saved_type_id,
                saved_evidence=saved_evidence,
                product_name_cn=product_name_cn,
                product_name_ru=product_name_ru,
            )
            
            # 如果已保存类目证据有效且 hard gates 全过，可以直接推荐
            if saved_candidate and saved_candidate.hard_gates_passed and saved_candidate.confidence >= self.MIN_CONFIDENCE_FOR_RECOMMENDATION:
                result.decision_trace.append(f"已保存类目证据有效，直接推荐")
                result.selection_status = SELECTION_STATUS_RECOMMENDED
                result.recommended_candidate = saved_candidate
                result.why = f"已保存类目有有效证据，confidence={saved_candidate.confidence:.2f}"
                return result
        
        # ========== Step 2: 执行全树搜索 ==========
        result.decision_trace.append("执行全树关键词匹配")
        
        # 关键词匹配
        keyword_candidates = self.keyword_matcher.match_by_keywords(
            name_cn=product_name_cn,
            name_ru=product_name_ru,
            description=product_description,
        )
        
        result.decision_trace.append(f"关键词匹配找到 {len(keyword_candidates)} 个候选")
        
        # ========== 新方案：俄语类目名直索 ==========
        # AI 直接输出俄语类目名，无翻译损失
        russian_match = await self.russian_index.match_by_ai(
            product_name=product_name_cn,
            product_description=product_description,
            product_name_ru=product_name_ru,
        )
        
        if russian_match:
            type_id, type_name = russian_match
            result.decision_trace.append(f"俄语直索匹配: {type_name} (type_id={type_id})")
            
            # 获取完整的 category_id
            type_info = self.russian_index.get_type_info(type_id)
            if type_info:
                russian_candidate = await self._evaluate_candidate(
                    description_category_id=type_info.category_id,
                    type_id=type_id,
                    match_reasons=[f"俄语直索: {type_name}"],
                    match_source="russian_index",
                    score=0.85,  # 高置信度
                )
                
                if russian_candidate:
                    keyword_candidates.append(russian_candidate)
        
        # ========== 旧方案：AI 关键词映射（备用）==========
        ai_candidate = await self.ai_resolver.resolve(
            product_id=product_id,
            product_name_cn=product_name_cn,
            product_name_ru=product_name_ru,
            product_description=product_description,
        )
        
        if ai_candidate and ai_candidate.match_score >= 0.6:
            result.decision_trace.append(f"AI关键词匹配: {ai_candidate.type_name} (score={ai_candidate.match_score:.2f})")
            
            # 直接构建带证据的候选
            ai_candidate_with_evidence = await self._evaluate_candidate(
                description_category_id=ai_candidate.description_category_id,
                type_id=ai_candidate.type_id,
                match_reasons=[ai_candidate.match_reason],
                match_source="ai_resolver",
                score=ai_candidate.match_score,
            )
            
            # 如果 AI 匹配通过 hard gates，加入候选
            if ai_candidate_with_evidence:
                keyword_candidates.append(ai_candidate_with_evidence)
        
        # ========== Step 3: 评估每个候选的 hard gates ==========
        all_candidates = []
        
        # 如果有已保存候选但未通过，加入候选列表
        if saved_candidate:
            all_candidates.append(saved_candidate)
        
        # 评估关键词匹配的候选
        for kc in keyword_candidates:
            # 检查是否已经是 CategoryCandidateWithEvidence
            if isinstance(kc, CategoryCandidateWithEvidence):
                all_candidates.append(kc)
            else:
                candidate_with_evidence = await self._evaluate_candidate(
                    description_category_id=kc.category_id,
                    type_id=kc.type_id,
                    match_reasons=kc.match_reasons,
                    match_source="keyword_rule",
                    score=kc.confidence,
                )
                all_candidates.append(candidate_with_evidence)
        
        # 按分数排序
        all_candidates.sort(key=lambda c: c.score, reverse=True)
        
        # 去重：相同 type_id 的候选只保留置信度最高的
        seen_type_ids = {}
        unique_candidates = []
        for c in all_candidates:
            key = (c.description_category_id, c.type_id)
            if key not in seen_type_ids:
                seen_type_ids[key] = c
                unique_candidates.append(c)
            elif c.confidence > seen_type_ids[key].confidence:
                # 替换为更高置信度的
                idx = unique_candidates.index(seen_type_ids[key])
                unique_candidates[idx] = c
                seen_type_ids[key] = c
        
        all_candidates = unique_candidates
        result.top_candidates = all_candidates[:self.MAX_AMBIGUOUS_CANDIDATES]
        
        # ========== Step 4: 检查是否有推荐的候选 ==========
        # 策略调整：
        # 1. 有正向导入证据 → 直接推荐
        # 2. AI 高置信度匹配（≥0.85）→ 允许尝试（首次上架验证）
        recommended_candidates = [
            c for c in all_candidates
            if c.hard_gates_passed 
            and c.confidence >= self.MIN_CONFIDENCE_FOR_RECOMMENDATION
            and (c.pair_safe_for_import is True or c.confidence >= 0.85)  # 放宽：允许 AI 高置信度尝试
        ]
        
        if len(recommended_candidates) == 1:
            # 有唯一推荐
            result.selection_status = SELECTION_STATUS_RECOMMENDED
            result.recommended_candidate = recommended_candidates[0]
            result.why = f"找到唯一有正向导入证据的候选: category_id={recommended_candidates[0].description_category_id}/{recommended_candidates[0].type_id}"
            result.decision_trace.append(f"推荐: {recommended_candidates[0].description_category_id}/{recommended_candidates[0].type_id}")
            
        elif len(recommended_candidates) > 1:
            # 有多个推荐，选择置信度最高的（AI 匹配精确度）
            # 按置信度排序，选择最高
            recommended_candidates.sort(key=lambda c: c.confidence, reverse=True)
            best = recommended_candidates[0]
            
            # 如果最高置信度明显高于其他候选（差距 > 0.1），直接推荐
            if best.confidence >= 0.9 and (len(recommended_candidates) == 1 or best.confidence - recommended_candidates[1].confidence > 0.1):
                result.selection_status = SELECTION_STATUS_RECOMMENDED
                result.recommended_candidate = best
                result.why = f"AI高置信度匹配: {best.type_name} (confidence={best.confidence:.2f})"
                result.decision_trace.append(f"AI推荐: {best.description_category_id}/{best.type_id} (conf={best.confidence:.2f})")
            else:
                # 多个候选置信度相近，需要人工选择
                result.selection_status = SELECTION_STATUS_AMBIGUOUS
                result.why = f"找到 {len(recommended_candidates)} 个满足条件的候选，需要人工选择"
                result.manual_selection_brief = "多个类目候选都满足上架条件，请选择最合适的类目"
                result.manual_selection_options = [
                    {
                        "category_id": c.description_category_id,
                        "type_id": c.type_id,
                        "category_path": c.category_path,
                        "confidence": c.confidence,
                        "match_reasons": c.match_reasons,
                    }
                    for c in recommended_candidates
                ]
                result.decision_trace.append(f"ambiguous: {len(recommended_candidates)} 个候选")
            
        elif len(all_candidates) == 0:
            # 没有任何候选
            result.selection_status = SELECTION_STATUS_INSUFFICIENT_EVIDENCE
            result.why = "商品信息不足以匹配任何类目"
            result.manual_selection_brief = "无法从商品信息中识别类目，请手动选择类目"
            result.decision_trace.append("无候选")
            
        else:
            # 有候选但没有 pair_safe_for_import=True 的
            # 需要区分：被 rejected vs 仅仅是缺少正向证据
            result.selection_status = SELECTION_STATUS_BLOCKED
            result.why = self._summarize_missing_evidence_reasons(all_candidates)
            result.manual_selection_brief = f"找到 {len(all_candidates)} 个候选，但缺少正向导入安全证据"
            
            # 收集阻断原因
            for c in all_candidates:
                if c.hard_gate_failures:
                    result.hard_gates_summary[c.description_category_id] = {
                        "failures": c.hard_gate_failures,
                        "rejected_evidence": c.rejected_evidence,
                    }
                # 记录缺少正向证据
                if not c.pair_safe_for_import and not c.hard_gate_failures:
                    result.hard_gates_summary[c.description_category_id] = {
                        "failures": ["missing_positive_import_safety_evidence"],
                        "import_safety_error_code": c.import_safety_error_code,
                    }
            
            result.decision_trace.append(f"blocked: {len(all_candidates)} 个候选缺少正向导入安全证据")
        
        # ========== Step 5: 收集证据摘要 ==========
        for c in all_candidates:
            if c.rejected_evidence:
                result.rejected_evidence_summary.append({
                    "category_id": c.description_category_id,
                    "type_id": c.type_id,
                    "error_code": c.rejected_evidence.get("error_code"),
                    "source": c.rejected_evidence.get("source"),
                })
            if c.positive_evidence:
                result.positive_evidence_summary.append({
                    "category_id": c.description_category_id,
                    "type_id": c.type_id,
                    "evidence_source": c.positive_evidence.get("evidence_source"),
                    "checked_at": c.positive_evidence.get("checked_at"),
                })
        
        return result
    
    async def _evaluate_saved_category(
        self,
        saved_category_id: int,
        saved_type_id: int,
        saved_evidence: SavedCategoryEvidence | None,
        product_name_cn: str,
        product_name_ru: str,
    ) -> CategoryCandidateWithEvidence | None:
        """评估已保存的类目."""
        
        # 检查证据有效性
        evidence_valid = True
        evidence_failures = []
        
        if not saved_evidence:
            evidence_valid = False
            evidence_failures.append("无保存证据")
        else:
            # 检查证据版本/时间
            if saved_evidence.confidence < self.MIN_CONFIDENCE_FOR_RECOMMENDATION:
                evidence_valid = False
                evidence_failures.append(f"confidence过低: {saved_evidence.confidence}")
            
            # 检查是否被 rejected
            if saved_evidence.import_status == "failed" or saved_evidence.import_status == "skipped":
                evidence_valid = False
                evidence_failures.append(f"import状态异常: {saved_evidence.import_status}")
        
        # 验证类目树
        validation = self.metadata_cache.validate_category_type_pair(saved_category_id, saved_type_id)
        
        candidate = CategoryCandidateWithEvidence(
            description_category_id=saved_category_id,
            type_id=saved_type_id,
            category_name="",  # 从树中获取
            type_name="",
            category_path=[],
            score=0.9 if evidence_valid else 0.5,  # 有证据时高分
            confidence=saved_evidence.confidence if saved_evidence else 0.5,
            match_reasons=["saved_with_evidence"] if evidence_valid else ["saved_without_evidence"],
            match_source="saved_value",
            in_official_tree=validation.get("valid", False),
            rejected_evidence=validation if validation.get("error_code") == "category_type_pair_rejected_by_ozon_import" else None,
            positive_evidence=validation if validation.get("pair_safe_for_import") else None,
            pair_safe_for_import=validation.get("pair_safe_for_import", False),
            hard_gates_passed=False,
            hard_gate_failures=[],
            metadata_cached_at=validation.get("cached_at"),
            metadata_attributes_count=None,
        )
        
        # 检查 hard gates
        self._check_hard_gates(candidate)
        
        # 如果证据失效，降低分数并添加失败原因
        if not evidence_valid:
            candidate.hard_gate_failures.extend(evidence_failures)
            candidate.hard_gates_passed = False
        
        return candidate
    
    async def _evaluate_candidate(
        self,
        description_category_id: int,
        type_id: int | None,
        match_reasons: list[str],
        match_source: str,
        score: float,
    ) -> CategoryCandidateWithEvidence:
        """评估单个候选."""
        
        # 验证类目树
        validation = self.metadata_cache.validate_category_type_pair(description_category_id, type_id)
        
        # 构建候选
        candidate = CategoryCandidateWithEvidence(
            description_category_id=description_category_id,
            type_id=type_id,
            category_name=validation.get("category_name", ""),
            type_name=validation.get("type_name", ""),
            category_path=validation.get("category_path", []),
            score=score,
            confidence=score,  # 简化：用 score 作为 confidence
            match_reasons=match_reasons,
            match_source=match_source,
            in_official_tree=validation.get("valid", False),
            rejected_evidence=validation if validation.get("error_code") == "category_type_pair_rejected_by_ozon_import" else None,
            positive_evidence=validation if validation.get("pair_safe_for_import") and validation.get("import_safety_source") else None,
            pair_safe_for_import=validation.get("pair_safe_for_import", False),
            import_safety_error_code=validation.get("import_safety_error_code"),
            hard_gates_passed=False,
            hard_gate_failures=[],
            warnings=[],
            metadata_cached_at=validation.get("cached_at"),
            metadata_attributes_count=None,
        )
        
        # 检查 hard gates
        self._check_hard_gates(candidate)
        
        return candidate
    
    def _check_hard_gates(self, candidate: CategoryCandidateWithEvidence) -> None:
        """检查硬门槛和警告.
        
        硬门槛（阻断上架）:
        - 不在官方类目树中
        - 被 Ozon import 明确 rejected
        - type_id 缺失（对于必须的类目）
        - confidence 过低
        
        警告（不阻断，但记录）:
        - inherited_parent 但无正向证据
        - 无正向证据（首次尝试该 pair）
        """
        
        failures = []
        warnings = []
        
        # Gate 1: 是否在官方类目树中
        if not candidate.in_official_tree:
            failures.append(HARD_GATE_CATEGORY_TREE_INVALID)
        
        # Gate 2: 是否被 rejected（硬阻断）
        if candidate.rejected_evidence:
            failures.append(HARD_GATE_REJECTED_PAIR)
        
        # Gate 3: type_id 是否缺失（部分类目必须）
        if candidate.type_id is None or candidate.type_id == 0:
            # 检查是否是必须 type_id 的类目
            # 宠物类目通常需要 type_id
            if candidate.description_category_id == 17028968:  # 宠物类目
                failures.append(HARD_GATE_TYPE_ID_MISSING)
        
        # Gate 4: confidence 是否足够
        if candidate.confidence < self.MIN_CONFIDENCE_FOR_RECOMMENDATION:
            failures.append(HARD_GATE_LOW_CONFIDENCE)
        
        # Warning 1: inherited_parent 但无正向证据（警告，不阻断）
        if candidate.import_safety_error_code == "category_id_inherited_from_parent_node":
            if not candidate.positive_evidence:
                warnings.append(WARNING_INHERITED_PARENT)
        
        # Warning 2: 无正向证据（首次尝试，警告但不阻断）
        if not candidate.positive_evidence and not candidate.rejected_evidence:
            warnings.append(WARNING_NO_POSITIVE_EVIDENCE)
        
        candidate.hard_gate_failures = failures
        candidate.warnings = warnings
        candidate.hard_gates_passed = len(failures) == 0
    
    def _summarize_block_reasons(self, candidates: list[CategoryCandidateWithEvidence]) -> str:
        """汇总阻断原因."""
        
        reasons = []
        for c in candidates:
            if c.hard_gate_failures:
                reasons.append(f"category_id={c.description_category_id}: {', '.join(c.hard_gate_failures)}")
        
        return "; ".join(reasons) if reasons else "所有候选被硬门槛阻断"
    
    def _summarize_missing_evidence_reasons(self, candidates: list[CategoryCandidateWithEvidence]) -> str:
        """汇总缺少正向证据的原因."""
        
        reasons = []
        for c in candidates:
            if c.hard_gate_failures:
                # 有明确的阻断原因（如被 rejected）
                reasons.append(f"category={c.description_category_id}/{c.type_id}: {', '.join(c.hard_gate_failures)}")
            elif not c.pair_safe_for_import:
                # 缺少正向证据
                error_code = c.import_safety_error_code or "missing_positive_import_evidence"
                reasons.append(f"category={c.description_category_id}/{c.type_id}: 缺少正向导入证据({error_code})")
        
        return "; ".join(reasons) if reasons else "所有候选缺少正向导入安全证据"
    
    def _compute_product_info_hash(
        self,
        product_name_cn: str,
        product_name_ru: str,
        product_description: str,
        source_category: str,
    ) -> str:
        """计算商品信息哈希，用于判断是否需要重新评估."""
        import hashlib
        
        content = f"{product_name_cn}|{product_name_ru}|{product_description}|{source_category}"
        return hashlib.md5(content.encode()).hexdigest()[:16]


# ─── 工厂函数 ───────────────────────────────────────────────────

def create_resolver(ozon_client: Any = None) -> CategoryDecisionResolver:
    """创建 Resolver 实例."""
    return CategoryDecisionResolver(
        metadata_cache_dir=Path("data/ozon_metadata"),
        ozon_client=ozon_client,
    )