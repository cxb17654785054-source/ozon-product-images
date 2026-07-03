# -*- coding: utf-8 -*-
"""Keyword Enhanced Content Generator - 关键词增强内容生成模块.

基于 Ozon 推流算法，生成高质量俄语内容，确保关键词埋入推流敏感位置。

核心功能：
1. 集成关键词研究 (keyword_researcher.py)
2. 筛选高价值关键词（搜索量 > 1000，竞争度 < 2000）
3. 生成俄语标题（核心词在前 60 字符）
4. 生成俄语描述（关键词自然嵌入 1-2 次）
5. 内容质量检查

埋词规则：
- 标题结构: [核心产品类型] + [关键属性] + [使用场景]
- 标题长度: 60-100 字符
- 核心关键词出现在前 60 字符
- 描述中每个核心词出现 1-2 次
- 无中文残留，无违禁词

推流影响：
- 标题关键词覆盖 → 搜索排名
- 描述关键词密度 → 搜索可见性
- 属性关键词映射 → 推荐流量
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger("services.keyword_enhanced_content_generator")


# ─── 埋词规则常量 ───────────────────────────────────────────────────

TITLE_MIN_LENGTH = 60
TITLE_MAX_LENGTH = 100
TITLE_KEYWORD_POSITION = 60  # 核心关键词必须在前60字符

DESCRIPTION_MIN_LENGTH = 500
DESCRIPTION_MAX_LENGTH = 2000
KEYWORD_DENSITY_MAX = 3  # 每个关键词最多出现次数

# 关键词筛选阈值
MIN_SEARCH_VOLUME = 1000    # 最小搜索量
MAX_COMPETITION = 2000      # 最大竞争度
MIN_OPPORTUNITY_SCORE = 60  # 最小机会评分


# ─── CJK 和违禁词检测 ───────────────────────────────────────────────────

CJK_RE = re.compile(r"[一-鿿㐀-䶿豈-﫿]")

PROHIBITED_TERMS = [
    # 中文违禁词
    "限时", "特价", "促销", "爆款", "秒杀", "包邮",
    "返现", "抽奖", "优惠", "赠品", "买一送一",
    # 俄语违禁词
    "скидка", "акция", "распродажа", "хит", "bestseller",
    # 联系方式
    "微信", "QQ", "电话", "联系", "客服",
]


# ─── 数据结构 ───────────────────────────────────────────────────

@dataclass
class KeywordData:
    """关键词数据."""
    keyword: str               # 俄语关键词
    search_volume: int = 0     # 搜索量
    competition: int = 0       # 竞争度
    opportunity_score: float = 0.0  # 机会评分 0-100
    source: str = ""           # 来源: ozon_api / wordstat / yandex


@dataclass
class GeneratedContent:
    """生成的内容."""
    title_ru: str                      # 俄语标题
    description_ru: str                # 俄语描述
    keywords_embedded: list[str]       # 已嵌入的关键词
    
    # 质量检查
    title_length: int = 0
    description_length: int = 0
    keyword_in_first_60: bool = False  # 核心关键词是否在前60字符
    has_cjk: bool = False              # 是否包含中文
    has_prohibited: bool = False       # 是否包含违禁词
    
    # 评分
    quality_score: float = 0.0         # 内容质量评分 0-100
    
    # 元数据
    generated_at: str = ""
    version: str = "keyword_enhanced_content_v1"
    
    def to_dict(self) -> dict:
        return {
            "title_ru": self.title_ru,
            "description_ru": self.description_ru[:200] + "..." if len(self.description_ru) > 200 else self.description_ru,
            "keywords_embedded": self.keywords_embedded,
            "title_length": self.title_length,
            "description_length": self.description_length,
            "keyword_in_first_60": self.keyword_in_first_60,
            "has_cjk": self.has_cjk,
            "has_prohibited": self.has_prohibited,
            "quality_score": self.quality_score,
            "generated_at": self.generated_at,
            "version": self.version,
        }


@dataclass
class ContentGenerationResult:
    """内容生成结果."""
    success: bool
    content: GeneratedContent | None = None
    keywords_used: list[KeywordData] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    
    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "content": self.content.to_dict() if self.content else None,
            "keywords_used": [
                {
                    "keyword": kw.keyword,
                    "search_volume": kw.search_volume,
                    "opportunity_score": kw.opportunity_score,
                }
                for kw in self.keywords_used
            ],
            "warnings": self.warnings,
            "errors": self.errors,
        }


# ─── 核心生成函数 ───────────────────────────────────────────────────

async def generate_keyword_enhanced_content(
    product_name_cn: str,
    product_name_ru: str = "",
    product_description: str = "",
    category_name: str = "",
    spec_attrs: dict | None = None,
    competitor_titles: list[str] | None = None,
    max_keywords: int = 5,
) -> ContentGenerationResult:
    """
    生成关键词增强的俄语内容.
    
    Args:
        product_name_cn: 中文商品名
        product_name_ru: 俄语商品名（如有）
        product_description: 商品描述
        category_name: 类目名
        spec_attrs: 规格属性
        competitor_titles: 竞品标题列表
        max_keywords: 最多使用的关键词数量
    
    Returns:
        ContentGenerationResult
    """
    result = ContentGenerationResult(success=False)
    
    try:
        # Step 1: 关键词研究
        keywords = await _research_keywords(
            product_name_cn=product_name_cn,
            product_name_ru=product_name_ru,
            category_name=category_name,
            competitor_titles=competitor_titles,
        )
        
        if not keywords:
            result.warnings.append("未找到高价值关键词，使用基础内容生成")
            keywords = _generate_fallback_keywords(product_name_ru, category_name)
        
        # Step 2: 筛选 Top N 关键词
        top_keywords = _select_top_keywords(keywords, max_keywords)
        result.keywords_used = top_keywords
        
        # Step 3: 生成标题
        title_ru = _generate_title(
            product_name_cn=product_name_cn,
            product_name_ru=product_name_ru,
            category_name=category_name,
            keywords=top_keywords,
            spec_attrs=spec_attrs,
        )
        
        # Step 4: 生成描述
        description_ru = _generate_description(
            product_name_cn=product_name_cn,
            product_name_ru=product_name_ru,
            product_description=product_description,
            keywords=top_keywords,
            spec_attrs=spec_attrs,
        )
        
        # Step 5: 内容质量检查
        content = GeneratedContent(
            title_ru=title_ru,
            description_ru=description_ru,
            keywords_embedded=[kw.keyword for kw in top_keywords],
            title_length=len(title_ru),
            description_length=len(description_ru),
            generated_at=datetime.now(UTC).isoformat(),
        )
        
        # 检查核心关键词位置
        if top_keywords:
            primary_keyword = top_keywords[0].keyword.lower()
            first_60 = title_ru[:TITLE_KEYWORD_POSITION].lower()
            content.keyword_in_first_60 = primary_keyword in first_60
            if not content.keyword_in_first_60:
                result.warnings.append(f"核心关键词 '{top_keywords[0].keyword}' 未出现在标题前60字符")
        
        # 检查中文
        content.has_cjk = bool(CJK_RE.search(title_ru) or CJK_RE.search(description_ru))
        if content.has_cjk:
            result.warnings.append("内容中检测到中文残留")
        
        # 检查违禁词
        content.has_prohibited = _has_prohibited_terms(title_ru) or _has_prohibited_terms(description_ru)
        if content.has_prohibited:
            result.errors.append("内容中包含违禁词")
        
        # 计算质量评分
        content.quality_score = _calculate_content_quality_score(content)
        
        result.content = content
        result.success = not content.has_prohibited
        
    except Exception as e:
        result.errors.append(f"内容生成失败: {str(e)}")
        logger.error(f"关键词增强内容生成失败: {e}")
    
    return result


async def _research_keywords(
    product_name_cn: str,
    product_name_ru: str = "",
    category_name: str = "",
    competitor_titles: list[str] | None = None,
) -> list[KeywordData]:
    """研究关键词."""
    keywords: list[KeywordData] = []
    
    try:
        # 尝试调用关键词研究服务
        from app.services.keyword_researcher import KeywordResearcher
        
        researcher = KeywordResearcher()
        research_result = await researcher.research(
            product_name=product_name_cn,
            category=category_name,
            competitor_titles=competitor_titles or [],
        )
        
        # 转换结果
        for kw_data in research_result.keywords[:10]:
            keywords.append(KeywordData(
                keyword=kw_data.keyword,
                search_volume=kw_data.search_volume,
                competition=kw_data.competition_count,
                opportunity_score=kw_data.opportunity_score,
                source=kw_data.source,
            ))
        
        logger.info(f"关键词研究完成: 找到 {len(keywords)} 个关键词")
        
    except ImportError:
        logger.warning("KeywordResearcher 未安装，使用降级方案")
    except Exception as e:
        logger.warning(f"关键词研究失败: {e}")
    
    return keywords


def _generate_fallback_keywords(
    product_name_ru: str,
    category_name: str,
) -> list[KeywordData]:
    """生成降级关键词（当关键词研究失败时）."""
    keywords = []
    
    # 从俄语商品名提取
    if product_name_ru:
        # 简单分词
        words = product_name_ru.split()[:3]
        for word in words:
            if len(word) >= 4:
                keywords.append(KeywordData(
                    keyword=word,
                    search_volume=0,
                    competition=0,
                    opportunity_score=50,
                    source="fallback",
                ))
    
    # 从类目名提取
    if category_name:
        keywords.append(KeywordData(
            keyword=category_name,
            search_volume=0,
            competition=0,
            opportunity_score=40,
            source="fallback",
        ))
    
    return keywords


def _select_top_keywords(
    keywords: list[KeywordData],
    max_count: int,
) -> list[KeywordData]:
    """筛选 Top N 关键词."""
    # 按机会评分排序
    sorted_keywords = sorted(
        keywords,
        key=lambda k: k.opportunity_score,
        reverse=True,
    )
    
    # 筛选符合阈值的关键词
    qualified = [
        kw for kw in sorted_keywords
        if kw.search_volume >= MIN_SEARCH_VOLUME
        and kw.competition <= MAX_COMPETITION
        and kw.opportunity_score >= MIN_OPPORTUNITY_SCORE
    ]
    
    # 如果没有符合的，使用前 N 个
    if not qualified:
        qualified = sorted_keywords[:max_count]
    
    return qualified[:max_count]


def _generate_title(
    product_name_cn: str,
    product_name_ru: str,
    category_name: str,
    keywords: list[KeywordData],
    spec_attrs: dict | None = None,
) -> str:
    """生成俄语标题."""
    parts = []
    
    # 1. 核心产品类型（首位）
    if keywords:
        parts.append(keywords[0].keyword)
    elif category_name:
        parts.append(category_name)
    
    # 2. 关键属性
    if spec_attrs:
        # 提取重要属性
        important_attrs = ["颜色", "尺寸", "材质", "тип", "цвет", "размер", "материал"]
        for attr_key in important_attrs:
            value = spec_attrs.get(attr_key)
            if value and isinstance(value, str) and len(value) < 30:
                parts.append(value)
    
    # 3. 使用场景/特点
    if keywords and len(keywords) > 1:
        parts.append(keywords[1].keyword)
    
    # 4. 补充信息
    if product_name_ru and len(parts) < 4:
        # 从俄语名提取补充词
        words = product_name_ru.split()
        for word in words:
            if word not in " ".join(parts) and len(word) >= 3:
                parts.append(word)
                if len(parts) >= 5:
                    break
    
    # 组合标题
    title = " ".join(parts)
    
    # 确保长度在范围内
    if len(title) < TITLE_MIN_LENGTH:
        # 补充通用描述
        title += " для дома и повседневного использования"
    elif len(title) > TITLE_MAX_LENGTH:
        title = title[:TITLE_MAX_LENGTH].rsplit(" ", 1)[0]
    
    return title


def _generate_description(
    product_name_cn: str,
    product_name_ru: str,
    product_description: str,
    keywords: list[KeywordData],
    spec_attrs: dict | None = None,
) -> str:
    """生成俄语描述."""
    paragraphs = []
    
    # 1. 开头段落（包含核心关键词）
    if keywords:
        primary_kw = keywords[0].keyword
        intro = f"{primary_kw.capitalize()} — это качественный товар для повседневного использования. "
        paragraphs.append(intro)
    
    # 2. 产品特点段落
    if spec_attrs:
        features = []
        for key, value in spec_attrs.items():
            if isinstance(value, str) and len(value) < 50 and not key.startswith("_"):
                features.append(f"{key}: {value}")
        
        if features:
            paragraphs.append("Характеристики товара: " + ", ".join(features[:5]) + ".")
    
    # 3. 详细描述段落
    if product_description:
        # 清理描述
        clean_desc = _clean_description(product_description)
        if clean_desc:
            paragraphs.append(clean_desc[:300])
    
    # 4. 关键词嵌入段落
    if keywords and len(keywords) > 1:
        kw_sentence = " ".join([kw.keyword for kw in keywords[1:3]])
        paragraphs.append(f"Подходит для: {kw_sentence}.")
    
    # 5. 结尾段落
    paragraphs.append("Товар сертифицирован и соответствует стандартам качества. Гарантия качества от производителя.")
    
    # 组合描述
    description = " ".join(paragraphs)
    
    # 确保长度
    if len(description) < DESCRIPTION_MIN_LENGTH:
        # 补充通用内容
        description += (
            " Данный товар изготовлен из качественных материалов. "
            "Простота в использовании и долговечность гарантируют долгий срок службы. "
            "Отличный выбор для дома и в подарок."
        )
    elif len(description) > DESCRIPTION_MAX_LENGTH:
        description = description[:DESCRIPTION_MAX_LENGTH]
    
    return description


def _clean_description(text: str) -> str:
    """清理描述文本."""
    if not text:
        return ""
    
    # 移除中文
    text = CJK_RE.sub("", text)
    
    # 移除违禁词
    for term in PROHIBITED_TERMS:
        text = text.replace(term, "")
    
    # 清理多余空白
    text = re.sub(r"\s+", " ", text).strip()
    
    return text


def _has_prohibited_terms(text: str) -> bool:
    """检查是否包含违禁词."""
    text_lower = text.lower()
    for term in PROHIBITED_TERMS:
        if term.lower() in text_lower:
            return True
    return False


def _calculate_content_quality_score(content: GeneratedContent) -> float:
    """计算内容质量评分."""
    score = 0.0
    
    # 标题长度检查（30分）
    if TITLE_MIN_LENGTH <= content.title_length <= TITLE_MAX_LENGTH:
        score += 30
    elif content.title_length >= 40:
        score += 15
    
    # 描述长度检查（25分）
    if content.description_length >= DESCRIPTION_MIN_LENGTH:
        score += 25
    elif content.description_length >= 300:
        score += 12
    
    # 关键词位置检查（20分）
    if content.keyword_in_first_60:
        score += 20
    
    # 无中文残留（15分）
    if not content.has_cjk:
        score += 15
    
    # 无违禁词（10分）
    if not content.has_prohibited:
        score += 10
    
    return min(100, score)


# ─── 同步包装函数 ───────────────────────────────────────────────────

def generate_keyword_enhanced_content_sync(
    product_name_cn: str,
    product_name_ru: str = "",
    product_description: str = "",
    category_name: str = "",
    spec_attrs: dict | None = None,
    competitor_titles: list[str] | None = None,
    max_keywords: int = 5,
) -> ContentGenerationResult:
    """
    同步版本的内容生成函数.
    
    用于不便于异步调用的场景。
    """
    import asyncio
    
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    return loop.run_until_complete(
        generate_keyword_enhanced_content(
            product_name_cn=product_name_cn,
            product_name_ru=product_name_ru,
            product_description=product_description,
            category_name=category_name,
            spec_attrs=spec_attrs,
            competitor_titles=competitor_titles,
            max_keywords=max_keywords,
        )
    )


# ─── 工具函数 ───────────────────────────────────────────────────

def extract_keywords_from_title(title_ru: str) -> list[str]:
    """从俄语标题提取关键词."""
    if not title_ru:
        return []
    
    # 俄语分词（简单空格分词）
    words = title_ru.split()
    
    # 过滤短词和停用词
    stop_words = {"и", "в", "на", "с", "для", "от", "по", "к", "а", "но", "или"}
    keywords = [
        word.strip(".,!?;:")
        for word in words
        if len(word) >= 3 and word.lower() not in stop_words
    ]
    
    return list(set(keywords))[:10]


def validate_keyword_embedding(
    content: str,
    keywords: list[str],
    min_density: float = 0.5,
    max_density: float = 3.0,
) -> dict:
    """
    验证关键词嵌入情况.
    
    Returns:
        dict with:
            - keyword_counts: 每个关键词出现次数
            - density_ok: 密度是否合适
            - missing_keywords: 未嵌入的关键词
            - overused_keywords: 过度使用的关键词
    """
    if not content or not keywords:
        return {
            "keyword_counts": {},
            "density_ok": True,
            "missing_keywords": keywords,
            "overused_keywords": [],
        }
    
    content_lower = content.lower()
    keyword_counts = {}
    
    for keyword in keywords:
        count = content_lower.count(keyword.lower())
        keyword_counts[keyword] = count
    
    # 检查缺失的关键词
    missing = [kw for kw, count in keyword_counts.items() if count == 0]
    
    # 检查过度使用的关键词
    overused = [kw for kw, count in keyword_counts.items() if count > max_density]
    
    # 计算密度
    total_words = len(content.split())
    total_keyword_occurrences = sum(keyword_counts.values())
    density = (total_keyword_occurrences / total_words * 100) if total_words > 0 else 0
    
    density_ok = min_density <= density <= max_density * len(keywords)
    
    return {
        "keyword_counts": keyword_counts,
        "density_ok": density_ok,
        "density_percent": round(density, 2),
        "missing_keywords": missing,
        "overused_keywords": overused,
    }