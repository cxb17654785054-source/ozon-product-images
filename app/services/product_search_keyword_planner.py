# -*- coding: utf-8 -*-
"""Plan short search keywords for Ozon Seller market evidence.

The exporter must not search Ozon Seller with a full 1688 title. It first
reduces the Chinese product title to a user-searchable core term, maps it to
Russian candidates, then lets Topvisor volume decide priority when available.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Iterable, List


TopvisorVolumeLookup = Callable[[List[str]], Awaitable[dict[str, int]]]
AiCoreKeywordLookup = Callable[[str], Awaitable[List[str]]]


@dataclass(frozen=True)
class ProductSearchKeyword:
    core_keyword_cn: str
    query_ru: str
    source: str
    topvisor_search_volume: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "core_keyword_cn": self.core_keyword_cn,
            "query_ru": self.query_ru,
            "source": self.source,
            "topvisor_search_volume": self.topvisor_search_volume,
        }


_CJK_RE = re.compile(r"[\u3400-\u9fff]")
_NOISE_WORDS = (
    "跨境",
    "1688",
    "阿里巴巴",
    "源头工厂",
    "厂家",
    "批发",
    "供应",
    "外贸",
    "亚马逊",
    "速卖通",
    "爆款",
    "热卖",
    "新款",
    "自动",
    "智能",
    "自嗨",
    "解闷",
    "通用",
)

_CN_TO_RU: dict[str, list[str]] = {
    "狗水壶": ["поилка для собак", "бутылка поилка для собак"],
    "宠物饮水器": ["поилка для животных", "поилка для собак"],
    "猫玩具": ["игрушка для кошек", "интерактивная игрушка для кошек"],
    "逗猫玩具": ["игрушка для кошек", "интерактивная игрушка для кошек"],
    "宠物玩具": ["игрушка для животных", "игрушка для собак", "игрушка для кошек"],
    "宠物梳": ["щетка для животных", "расческа для животных"],
    "猫梳": ["щетка для кошек", "расческа для кошек"],
    "漏食玩具": ["игрушка кормушка для кошек", "игрушка с кормом для кошек"],
    "宠物喂食器": ["кормушка для животных", "миска для животных"],
    "猫窝": ["лежанка для кошек", "домик для кошек"],
    "宠物窝": ["лежанка для животных", "лежанка для кошек"],
}


def _has_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text or ""))


def _clean_text(text: str) -> str:
    value = str(text or "").strip()
    for word in _NOISE_WORDS:
        value = value.replace(word, " ")
    return re.sub(r"\s+", " ", value).strip()


def _dedupe(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        value = str(item or "").strip()
        key = value.lower()
        if value and key not in seen:
            seen.add(key)
            result.append(value)
    return result


def extract_core_keywords_cn(title_cn: str) -> list[str]:
    """Extract short Chinese category keywords from a noisy 1688 title."""
    text = _clean_text(title_cn)
    if not text:
        return []

    candidates: list[str] = []
    if any(word in text for word in ("水壶", "水杯", "饮水器", "饮水")):
        candidates.append("狗水壶" if "狗" in text else "宠物饮水器")
    if any(word in text for word in ("逗猫", "猫玩具", "跑跑车", "猫咪玩具")):
        candidates.extend(["猫玩具", "逗猫玩具"])
    elif "宠物玩具" in text:
        candidates.append("宠物玩具")
    if any(word in text for word in ("梳", "美容", "祛毛", "除毛")):
        candidates.append("猫梳" if "猫" in text else "宠物梳")
    if any(word in text for word in ("漏食", "喂食", "慢食", "益智")):
        candidates.append("漏食玩具" if "玩具" in text else "宠物喂食器")
    if any(word in text for word in ("猫窝", "宠物窝", "狗窝", "睡垫")):
        candidates.append("猫窝" if "猫" in text else "宠物窝")

    if candidates:
        return _dedupe(candidates)

    cjk_parts = re.findall(r"[\u3400-\u9fff]{2,8}", text)
    return _dedupe(part for part in cjk_parts if len(part) <= 8)[:3]


def _looks_like_short_ru_keyword(value: str) -> bool:
    text = str(value or "").strip()
    if not text or _has_cjk(text):
        return False
    words = [word for word in re.split(r"\s+", text) if word]
    return 1 <= len(words) <= 5 and len(text) <= 60


def _ru_candidates_for_core(core_keyword_cn: str) -> list[str]:
    return _CN_TO_RU.get(core_keyword_cn, [])


def russian_keyword_candidates_for_title(title_cn: str) -> list[str]:
    """Return deterministic Russian search candidates derived from a Chinese title."""
    return _dedupe(
        query_ru
        for core_keyword_cn in extract_core_keywords_cn(title_cn)
        for query_ru in _ru_candidates_for_core(core_keyword_cn)
    )


async def _configured_topvisor_lookup(keywords: list[str]) -> dict[str, int]:
    from app.config import settings
    from app.services.topvisor_client import TopvisorClient

    user_id = os.environ.get("TOPVISOR_USER_ID") or settings.topvisor_user_id
    api_key = os.environ.get("TOPVISOR_API_KEY") or settings.topvisor_api_key
    project_id = int(os.environ.get("TOPVISOR_PROJECT_ID") or settings.topvisor_project_id or 0)
    if not (user_id and api_key and project_id):
        return {}

    client = TopvisorClient(user_id=user_id, api_key=api_key, project_id=project_id)
    items = await client.get_search_volume(keywords)
    return {item.word: int(item.search_volume or 0) for item in items}


async def default_ai_core_keyword_lookup(title_cn: str) -> list[str]:
    """Ask MiniMax for Chinese core keywords when configured; return [] on any failure."""
    from app.config import settings
    from app.services.minimax_client import minimax_client

    if not settings.minimax_api_key:
        return []
    prompt = (
        "你是 Ozon 跨境选品关键词清洗器。"
        "从 1688 中文商品标题中提取 1-3 个中文搜索核心词。"
        "只保留用户会搜索的品类词或品类+功能词，禁止营销词、跨境词、厂家词。"
        "每个词不超过 6 个汉字。只返回 JSON 数组字符串。\n"
        f"标题：{title_cn}"
    )
    try:
        raw = await minimax_client.chat_completion(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=120,
        )
    except Exception:
        return []

    match = re.search(r"\[[\s\S]*\]", raw or "")
    if not match:
        return []
    try:
        import json

        values = json.loads(match.group(0))
    except Exception:
        return []
    return [
        value.strip()
        for value in values
        if isinstance(value, str) and 2 <= len(value.strip()) <= 8 and _has_cjk(value)
    ][:3]


async def plan_product_search_keywords(
    product: Any,
    *,
    topvisor_volume_lookup: TopvisorVolumeLookup | None = None,
    ai_core_keyword_lookup: AiCoreKeywordLookup | None = default_ai_core_keyword_lookup,
) -> list[ProductSearchKeyword]:
    title_cn = str(getattr(product, "name", "") or "")
    ai_cores = await ai_core_keyword_lookup(title_cn) if ai_core_keyword_lookup and _has_cjk(title_cn) else []
    core_keywords = _dedupe(ai_cores + extract_core_keywords_cn(title_cn))

    raw_candidates: list[ProductSearchKeyword] = []
    for core in core_keywords:
        for query_ru in _ru_candidates_for_core(core):
            raw_candidates.append(ProductSearchKeyword(core, query_ru, "cn_core_keyword"))

    existing_keyword = str(getattr(product, "keyword_ru", "") or "").strip()
    if _looks_like_short_ru_keyword(existing_keyword):
        raw_candidates.append(ProductSearchKeyword("", existing_keyword, "existing_short_keyword_ru"))

    raw_candidates = _dedupe_keyword_candidates(raw_candidates)
    if not raw_candidates:
        return []

    lookup = topvisor_volume_lookup or _configured_topvisor_lookup
    volumes = await lookup([candidate.query_ru for candidate in raw_candidates])
    ranked = [
        ProductSearchKeyword(
            core_keyword_cn=candidate.core_keyword_cn,
            query_ru=candidate.query_ru,
            source="topvisor_positive" if volumes.get(candidate.query_ru, 0) > 0 else candidate.source,
            topvisor_search_volume=int(volumes.get(candidate.query_ru, 0) or 0),
        )
        for candidate in raw_candidates
    ]
    return sorted(
        ranked,
        key=lambda item: (
            item.topvisor_search_volume <= 0,
            -item.topvisor_search_volume,
            0 if item.core_keyword_cn else 1,
            len(item.query_ru),
        ),
    )


def _dedupe_keyword_candidates(candidates: Iterable[ProductSearchKeyword]) -> list[ProductSearchKeyword]:
    seen: set[str] = set()
    result: list[ProductSearchKeyword] = []
    for candidate in candidates:
        key = candidate.query_ru.lower().strip()
        if key and key not in seen:
            seen.add(key)
            result.append(candidate)
    return result
