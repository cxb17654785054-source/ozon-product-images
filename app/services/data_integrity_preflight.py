# -*- coding: utf-8 -*-
"""Data Integrity Preflight - 商品卡数据完整性预检模块.

基于 Ozon 推流算法，在上架前检查商品卡数据完整度，确保达到推流所需的数据标准。

检查分级：
- Tier 1 CRITICAL: 阻断上架，必须修复
- Tier 2 HIGH: 影响推流权重，强烈建议修复
- Tier 3 MEDIUM: 提升转化率，建议修复
- Tier 4 RECOMMENDED: 优化体验，可选

推流权重影响因素：
1. 必填属性 100% 填充 - 搜索可见性基础门槛
2. 可选属性 10+ 项 - 推荐流量权重
3. 俄文标题 60-100 字符 + 核心关键词前 60 字符
4. 描述 500+ 字符 + 关键词自然嵌入
5. 图片 5+ 张 + 主图合规
6. 专业属性组 100% 完整（颜色、尺寸、材质等）

输出：
- passed: Tier 1 全过才为 True
- completeness_score: 0-100 完整度评分
- traffic_weight_score: 推流权重预估
- auto_fix_available: 可自动修复项
- manual_fix_required: 需人工处理
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("services.data_integrity_preflight")


# ─── 检查级别常量 ───────────────────────────────────────────────────

TIER_CRITICAL = "CRITICAL"  # 阻断上架
TIER_HIGH = "HIGH"          # 影响推流权重
TIER_MEDIUM = "MEDIUM"      # 提升转化率
TIER_RECOMMENDED = "RECOMMENDED"  # 优化体验


# ─── 推流权重分值 ───────────────────────────────────────────────────

TRAFFIC_WEIGHT_SCORES = {
    # Tier 1 CRITICAL - 必须通过
    "category_id": 15,      # 类目与商品类型匹配
    "type_id": 5,           # 类型ID
    "required_attrs": 20,   # 必填属性完整度
    "main_image": 8,        # 主图存在
    "price": 5,             # 价格
    "weight": 5,            # 重量
    "dimensions": 5,        # 尺寸
    
    # Tier 2 HIGH - 影响推流权重
    "optional_attrs": 15,   # 可选属性精细度
    "title_ru": 12,         # 俄文标题
    "description_ru": 12,   # 俄文描述
    "image_count": 8,       # 图片数量
    
    # Tier 3 MEDIUM - 提升转化率
    "professional_attrs": 10,  # 专业属性组
    "selling_points": 5,       # 卖点
    "keyword_plan": 5,         # 关键词计划
    
    # Tier 4 RECOMMENDED
    "supply_info": 3,          # 供应商信息
    "logistics": 2,            # 物流方案
}


# ─── 检查项数据结构 ───────────────────────────────────────────────────

@dataclass
class IntegrityCheckItem:
    """单个检查项."""
    name: str                    # 检查项名称
    field: str                   # 字段名
    tier: str                    # 检查级别
    passed: bool                 # 是否通过
    current_value: Any           # 当前值
    target_value: Any            # 目标值
    fix_suggestion: str          # 修复建议
    auto_fix_available: bool     # 是否可自动修复
    weight: int                  # 推流权重分值


@dataclass
class DataIntegrityPreflightResult:
    """数据完整性预检结果."""
    passed: bool                                 # Tier 1 全过才为 True
    product_id: int                              # 商品ID
    checked_at: str                              # 检查时间
    
    # 各级别检查项
    tier1_critical: list[IntegrityCheckItem] = field(default_factory=list)
    tier2_high: list[IntegrityCheckItem] = field(default_factory=list)
    tier3_medium: list[IntegrityCheckItem] = field(default_factory=list)
    tier4_recommended: list[IntegrityCheckItem] = field(default_factory=list)
    
    # 评分
    completeness_score: int = 0                  # 0-100 完整度评分
    traffic_weight_score: int = 0                # 推流权重预估
    max_traffic_weight_score: int = 100          # 最大推流权重
    
    # 修复建议
    auto_fix_available: list[dict] = field(default_factory=list)  # 可自动修复项
    manual_fix_required: list[dict] = field(default_factory=list)  # 需人工处理
    
    # 元数据
    version: str = "data_integrity_preflight_v1"
    
    def to_dict(self) -> dict:
        """转换为字典."""
        return {
            "passed": self.passed,
            "product_id": self.product_id,
            "checked_at": self.checked_at,
            "tier1_critical": [
                {
                    "name": item.name,
                    "field": item.field,
                    "tier": item.tier,
                    "passed": item.passed,
                    "current_value": str(item.current_value)[:100] if item.current_value else None,
                    "target_value": str(item.target_value)[:100] if item.target_value else None,
                    "fix_suggestion": item.fix_suggestion,
                    "auto_fix_available": item.auto_fix_available,
                    "weight": item.weight,
                }
                for item in self.tier1_critical
            ],
            "tier2_high": [
                {
                    "name": item.name,
                    "field": item.field,
                    "tier": item.tier,
                    "passed": item.passed,
                    "current_value": str(item.current_value)[:100] if item.current_value else None,
                    "target_value": str(item.target_value)[:100] if item.target_value else None,
                    "fix_suggestion": item.fix_suggestion,
                    "auto_fix_available": item.auto_fix_available,
                    "weight": item.weight,
                }
                for item in self.tier2_high
            ],
            "tier3_medium": [
                {
                    "name": item.name,
                    "field": item.field,
                    "tier": item.tier,
                    "passed": item.passed,
                    "fix_suggestion": item.fix_suggestion,
                    "weight": item.weight,
                }
                for item in self.tier3_medium
            ],
            "tier4_recommended": [
                {
                    "name": item.name,
                    "field": item.field,
                    "tier": item.tier,
                    "passed": item.passed,
                    "fix_suggestion": item.fix_suggestion,
                    "weight": item.weight,
                }
                for item in self.tier4_recommended
            ],
            "completeness_score": self.completeness_score,
            "traffic_weight_score": self.traffic_weight_score,
            "max_traffic_weight_score": self.max_traffic_weight_score,
            "auto_fix_available": self.auto_fix_available,
            "manual_fix_required": self.manual_fix_required,
            "version": self.version,
        }


# ─── 核心检查函数 ───────────────────────────────────────────────────

def run_data_integrity_preflight_check(
    product_id: int,
    product_data: dict,
    ozon_attributes: dict | None = None,
    category_metadata: dict | None = None,
) -> DataIntegrityPreflightResult:
    """
    执行数据完整性预检.
    
    Args:
        product_id: 商品ID
        product_data: 商品数据字典
        ozon_attributes: Ozon属性数据（可选）
        category_metadata: 类目元数据（可选）
    
    Returns:
        DataIntegrityPreflightResult
    """
    result = DataIntegrityPreflightResult(
        passed=True,  # 初始为 True，Tier 1 失败时改为 False
        product_id=product_id,
        checked_at=datetime.now(UTC).isoformat(),
    )
    
    total_weight = 0
    earned_weight = 0
    
    # ========== Tier 1: CRITICAL（阻断上架）==========
    
    # 1. 类目ID检查
    category_id = product_data.get("ozon_category_id")
    category_check = IntegrityCheckItem(
        name="类目ID",
        field="ozon_category_id",
        tier=TIER_CRITICAL,
        passed=bool(category_id),
        current_value=category_id,
        target_value="非空整数",
        fix_suggestion="调用类目决策层 category_decision_resolver 进行类目匹配",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["category_id"],
    )
    result.tier1_critical.append(category_check)
    if not category_check.passed:
        result.passed = False
        result.manual_fix_required.append({
            "field": "ozon_category_id",
            "reason": "类目ID缺失",
            "suggestion": "调用类目决策层进行类目匹配",
            "auto_fix": True,
        })
    else:
        earned_weight += category_check.weight
    total_weight += category_check.weight
    
    # 2. 类型ID检查
    attrs = ozon_attributes or {}
    type_id = attrs.get("_type_id") or attrs.get("type_id")
    type_check = IntegrityCheckItem(
        name="类型ID",
        field="type_id",
        tier=TIER_CRITICAL,
        passed=bool(type_id),
        current_value=type_id,
        target_value="非空整数",
        fix_suggestion="调用类目决策层获取 type_id",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["type_id"],
    )
    result.tier1_critical.append(type_check)
    if not type_check.passed:
        result.passed = False
        result.manual_fix_required.append({
            "field": "type_id",
            "reason": "类型ID缺失",
            "suggestion": "调用类目决策层获取 type_id",
            "auto_fix": True,
        })
    else:
        earned_weight += type_check.weight
    total_weight += type_check.weight
    
    # 3. 必填属性检查（简化版：检查 ozon_attributes 是否有内容）
    required_attrs_filled = bool(attrs and len(attrs) > 2)  # 至少有 type_id 和其他属性
    required_check = IntegrityCheckItem(
        name="必填属性完整度",
        field="ozon_attributes",
        tier=TIER_CRITICAL,
        passed=required_attrs_filled,
        current_value=f"{len(attrs)} 项属性" if attrs else "无",
        target_value="100% 填充",
        fix_suggestion="调用属性填充服务 attribute_recommender 填充必填属性",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["required_attrs"],
    )
    result.tier1_critical.append(required_check)
    if not required_check.passed:
        result.passed = False
        result.auto_fix_available.append({
            "field": "ozon_attributes",
            "reason": "必填属性不完整",
            "suggestion": "调用属性填充服务",
        })
    else:
        earned_weight += required_check.weight
    total_weight += required_check.weight
    
    # 4. 主图检查
    main_image = product_data.get("main_image")
    main_image_check = IntegrityCheckItem(
        name="主图存在",
        field="main_image",
        tier=TIER_CRITICAL,
        passed=bool(main_image),
        current_value=main_image[:50] if main_image else "无",
        target_value="有效的图片URL",
        fix_suggestion="从 1688 采集主图或生成主图",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["main_image"],
    )
    result.tier1_critical.append(main_image_check)
    if not main_image_check.passed:
        result.passed = False
        result.auto_fix_available.append({
            "field": "main_image",
            "reason": "主图缺失",
            "suggestion": "从 1688 采集主图",
        })
    else:
        earned_weight += main_image_check.weight
    total_weight += main_image_check.weight
    
    # 5. 价格检查
    price = product_data.get("sell_price_rub") or product_data.get("price") or 0
    price_check = IntegrityCheckItem(
        name="价格",
        field="sell_price_rub",
        tier=TIER_CRITICAL,
        passed=float(price) > 0,
        current_value=price,
        target_value="> 0",
        fix_suggestion="调用价格计算服务设置合理售价",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["price"],
    )
    result.tier1_critical.append(price_check)
    if not price_check.passed:
        result.passed = False
        result.auto_fix_available.append({
            "field": "sell_price_rub",
            "reason": "价格缺失或为0",
            "suggestion": "调用价格计算服务",
        })
    else:
        earned_weight += price_check.weight
    total_weight += price_check.weight
    
    # 6. 重量检查
    weight = product_data.get("weight_g") or product_data.get("weight") or 0
    weight_check = IntegrityCheckItem(
        name="重量",
        field="weight_g",
        tier=TIER_CRITICAL,
        passed=float(weight) > 0,
        current_value=weight,
        target_value="> 0",
        fix_suggestion="从 1688 详情页提取重量或 OCR 分析详情图",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["weight"],
    )
    result.tier1_critical.append(weight_check)
    if not weight_check.passed:
        result.passed = False
        result.auto_fix_available.append({
            "field": "weight_g",
            "reason": "重量缺失",
            "suggestion": "OCR 分析详情图提取重量",
        })
    else:
        earned_weight += weight_check.weight
    total_weight += weight_check.weight
    
    # 7. 尺寸检查（至少一项 > 0）
    length = product_data.get("length_cm") or product_data.get("length") or 0
    width = product_data.get("width_cm") or product_data.get("width") or 0
    height = product_data.get("height_cm") or product_data.get("height") or 0
    dimensions_passed = float(length) > 0 or float(width) > 0 or float(height) > 0
    dimensions_check = IntegrityCheckItem(
        name="尺寸",
        field="length_cm/width_cm/height_cm",
        tier=TIER_CRITICAL,
        passed=dimensions_passed,
        current_value=f"{length}x{width}x{height}",
        target_value="至少一项 > 0",
        fix_suggestion="从 1688 详情页提取尺寸或 OCR 分析详情图",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["dimensions"],
    )
    result.tier1_critical.append(dimensions_check)
    if not dimensions_check.passed:
        result.passed = False
        result.auto_fix_available.append({
            "field": "dimensions",
            "reason": "尺寸缺失",
            "suggestion": "OCR 分析详情图提取尺寸",
        })
    else:
        earned_weight += dimensions_check.weight
    total_weight += dimensions_check.weight
    
    # ========== Tier 2: HIGH（影响推流权重）==========
    
    # 8. 可选属性数量检查
    optional_count = len(attrs) - 2 if attrs else 0  # 减去 type_id 和 category_decision
    optional_check = IntegrityCheckItem(
        name="可选属性精细度",
        field="ozon_attributes",
        tier=TIER_HIGH,
        passed=optional_count >= 10,
        current_value=f"{optional_count} 项",
        target_value="≥ 10 项",
        fix_suggestion="调用属性填充服务填充更多可选属性",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["optional_attrs"],
    )
    result.tier2_high.append(optional_check)
    if optional_check.passed:
        earned_weight += optional_check.weight
    elif optional_count >= 5:
        earned_weight += int(TRAFFIC_WEIGHT_SCORES["optional_attrs"] * 0.5)  # 部分分数
    total_weight += optional_check.weight
    
    # 9. 俄语标题检查
    title_ru = product_data.get("title_ru_seo") or product_data.get("keyword_ru") or ""
    title_length = len(title_ru)
    title_passed = 60 <= title_length <= 200 and _has_cyrillic(title_ru)
    title_check = IntegrityCheckItem(
        name="俄语标题",
        field="title_ru_seo",
        tier=TIER_HIGH,
        passed=title_passed,
        current_value=f"{title_length} 字符",
        target_value="60-100 字符，含俄语",
        fix_suggestion="调用内容生成模块生成俄语标题",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["title_ru"],
    )
    result.tier2_high.append(title_check)
    if title_check.passed:
        earned_weight += title_check.weight
    elif title_length > 20:
        earned_weight += int(TRAFFIC_WEIGHT_SCORES["title_ru"] * 0.3)  # 有标题但长度不够
    total_weight += title_check.weight
    
    # 10. 俄语描述检查
    description = product_data.get("rich_description") or product_data.get("description") or ""
    desc_length = len(description)
    desc_passed = desc_length >= 500 and _has_cyrillic(description)
    desc_check = IntegrityCheckItem(
        name="俄语描述",
        field="rich_description",
        tier=TIER_HIGH,
        passed=desc_passed,
        current_value=f"{desc_length} 字符",
        target_value="≥ 500 字符，含俄语",
        fix_suggestion="调用内容生成模块生成俄语描述",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["description_ru"],
    )
    result.tier2_high.append(desc_check)
    if desc_check.passed:
        earned_weight += desc_check.weight
    elif desc_length > 100:
        earned_weight += int(TRAFFIC_WEIGHT_SCORES["description_ru"] * 0.3)  # 有描述但长度不够
    total_weight += desc_check.weight
    
    # 11. 图片数量检查
    images_str = product_data.get("images") or ""
    try:
        images = json.loads(images_str) if images_str else []
    except:
        images = []
    if not isinstance(images, list):
        images = []
    image_count = len(images)
    image_count_passed = image_count >= 5 and bool(main_image)
    image_count_check = IntegrityCheckItem(
        name="图片数量",
        field="images",
        tier=TIER_HIGH,
        passed=image_count_passed,
        current_value=f"{image_count} 张",
        target_value="≥ 5 张",
        fix_suggestion="从 1688 采集更多图片或生成详情图",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["image_count"],
    )
    result.tier2_high.append(image_count_check)
    if image_count_check.passed:
        earned_weight += image_count_check.weight
    elif image_count >= 3:
        earned_weight += int(TRAFFIC_WEIGHT_SCORES["image_count"] * 0.5)  # 部分分数
    total_weight += image_count_check.weight
    
    # ========== Tier 3: MEDIUM（提升转化率）==========
    
    # 12. 专业属性组检查（简化版）
    professional_attrs = ["color", "material", "size", "brand"]  # 示例属性组
    professional_filled = sum(1 for key in professional_attrs if attrs.get(key)) if attrs else 0
    professional_passed = professional_filled >= 3
    professional_check = IntegrityCheckItem(
        name="专业属性组",
        field="ozon_attributes",
        tier=TIER_MEDIUM,
        passed=professional_passed,
        current_value=f"{professional_filled}/4",
        target_value="颜色、材质、尺寸、品牌至少 3 项",
        fix_suggestion="填充专业属性组",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["professional_attrs"],
    )
    result.tier3_medium.append(professional_check)
    if professional_check.passed:
        earned_weight += professional_check.weight
    total_weight += professional_check.weight
    
    # 13. 关键词计划检查
    keyword = attrs.get("_primary_keyword") or attrs.get("primary_keyword") or ""
    keyword_passed = bool(keyword) and len(keyword) > 5
    keyword_check = IntegrityCheckItem(
        name="关键词计划",
        field="primary_keyword",
        tier=TIER_MEDIUM,
        passed=keyword_passed,
        current_value=keyword or "无",
        target_value="有搜索量验证的关键词",
        fix_suggestion="调用关键词研究模块 keyword_researcher",
        auto_fix_available=True,
        weight=TRAFFIC_WEIGHT_SCORES["keyword_plan"],
    )
    result.tier3_medium.append(keyword_check)
    if keyword_check.passed:
        earned_weight += keyword_check.weight
    total_weight += keyword_check.weight
    
    # ========== Tier 4: RECOMMENDED（优化体验）==========
    
    # 14. 供应商信息检查
    supplier = product_data.get("supplier") or ""
    url_1688 = product_data.get("url_1688") or ""
    supply_passed = bool(supplier) and bool(url_1688)
    supply_check = IntegrityCheckItem(
        name="供应商信息",
        field="supplier/url_1688",
        tier=TIER_RECOMMENDED,
        passed=supply_passed,
        current_value=f"供应商: {supplier[:20] if supplier else '无'}, URL: {url_1688[:30] if url_1688 else '无'}",
        target_value="完整",
        fix_suggestion="确保采集时保存供应商信息",
        auto_fix_available=False,
        weight=TRAFFIC_WEIGHT_SCORES["supply_info"],
    )
    result.tier4_recommended.append(supply_check)
    if supply_check.passed:
        earned_weight += supply_check.weight
    total_weight += supply_check.weight
    
    # 15. 物流方案检查
    logistics = product_data.get("logistics_type") or ""
    logistics_passed = bool(logistics)
    logistics_check = IntegrityCheckItem(
        name="物流方案",
        field="logistics_type",
        tier=TIER_RECOMMENDED,
        passed=logistics_passed,
        current_value=logistics or "无",
        target_value="已配置",
        fix_suggestion="配置物流方案",
        auto_fix_available=False,
        weight=TRAFFIC_WEIGHT_SCORES["logistics"],
    )
    result.tier4_recommended.append(logistics_check)
    if logistics_check.passed:
        earned_weight += logistics_check.weight
    total_weight += logistics_check.weight
    
    # ========== 计算评分 ==========
    
    result.traffic_weight_score = earned_weight
    result.max_traffic_weight_score = total_weight
    result.completeness_score = int(earned_weight / total_weight * 100) if total_weight > 0 else 0
    
    return result


# ─── 辅助函数 ───────────────────────────────────────────────────

def _has_cyrillic(text: str) -> bool:
    """检查是否包含西里尔字符（俄语）."""
    if not text:
        return False
    # 西里尔字母范围
    return bool(any('\u0400' <= c <= '\u04FF' or '\u0500' <= c <= '\u052F' for c in text))


def get_missing_fields_summary(result: DataIntegrityPreflightResult) -> dict:
    """获取缺失字段摘要."""
    missing = {
        "critical": [],
        "high": [],
        "medium": [],
        "recommended": [],
    }
    
    for item in result.tier1_critical:
        if not item.passed:
            missing["critical"].append({
                "field": item.field,
                "suggestion": item.fix_suggestion,
            })
    
    for item in result.tier2_high:
        if not item.passed:
            missing["high"].append({
                "field": item.field,
                "suggestion": item.fix_suggestion,
            })
    
    for item in result.tier3_medium:
        if not item.passed:
            missing["medium"].append({
                "field": item.field,
                "suggestion": item.fix_suggestion,
            })
    
    for item in result.tier4_recommended:
        if not item.passed:
            missing["recommended"].append({
                "field": item.field,
                "suggestion": item.fix_suggestion,
            })
    
    return missing


def format_integrity_report(result: DataIntegrityPreflightResult) -> str:
    """格式化完整性报告为可读文本."""
    lines = []
    lines.append(f"商品卡数据完整性预检报告")
    lines.append(f"商品ID: {result.product_id}")
    lines.append(f"检查时间: {result.checked_at}")
    lines.append(f"")
    
    status = "✅ 通过" if result.passed else "❌ 未通过"
    lines.append(f"状态: {status}")
    lines.append(f"完整度评分: {result.completeness_score}%")
    lines.append(f"推流权重评分: {result.traffic_weight_score}/{result.max_traffic_weight_score}")
    lines.append(f"")
    
    if result.tier1_critical:
        lines.append(f"=== Tier 1 CRITICAL（阻断上架）===")
        for item in result.tier1_critical:
            status_icon = "✅" if item.passed else "❌"
            lines.append(f"{status_icon} {item.name}: {item.fix_suggestion}")
        lines.append(f"")
    
    if result.tier2_high:
        lines.append(f"=== Tier 2 HIGH（影响推流权重）===")
        for item in result.tier2_high:
            status_icon = "✅" if item.passed else "⚠️"
            lines.append(f"{status_icon} {item.name}: {item.fix_suggestion}")
        lines.append(f"")
    
    if result.tier3_medium:
        lines.append(f"=== Tier 3 MEDIUM（建议修复）===")
        for item in result.tier3_medium:
            status_icon = "✅" if item.passed else "💡"
            lines.append(f"{status_icon} {item.name}: {item.fix_suggestion}")
        lines.append(f"")
    
    if result.auto_fix_available:
        lines.append(f"=== 可自动修复项 ===")
        for fix in result.auto_fix_available:
            lines.append(f"- {fix['field']}: {fix['suggestion']}")
        lines.append(f"")
    
    if result.manual_fix_required:
        lines.append(f"=== 需人工处理 ===")
        for fix in result.manual_fix_required:
            lines.append(f"- {fix['field']}: {fix['reason']}")
        lines.append(f"")
    
    return "\n".join(lines)