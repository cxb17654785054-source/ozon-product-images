# -*- coding: utf-8 -*-
"""
1688闂傚倸鍊搁崐鎼佸磹閻戣姤鍊块柨鏇氶檷娴滃綊鏌涢幇鐢靛帒婵炲樊浜堕弫鍥煟閹般劍娅嗛柣蹇撳暣濮婃椽骞愭惔銏㈩槬闂佺锕ラ幃鍌炲箖閸ф鏁嬮柍褜鍓熷璇测槈閵忕姷鍔撮梺鍛婂姉閸嬫捇鎮鹃悜鑺モ拺閻犲洠鈧磭浠╅梺绋匡龚瀹曢潧危閹版澘绠虫俊銈勭娴滃ジ姊洪崨濠佺繁闁搞劍濞婇弫宥夋偄閸忓皷鎷?API
闂傚倸鍊搁崐宄懊归崶顒婄稏濠㈣泛顑囬々鎻捗归悩宸剰缁炬儳娼￠弻锛勪沪鐠囨彃濮庨梺鍝勵儎閼冲爼骞夐幖浣瑰亱闁割偅绻勯悷銊х磽娴ｅ搫鐝￠柛銉ｅ妿閸橆亝绻濋姀锝嗙【闁绘妫欐穱濠囧礂閼测晝顔曢梺鍓插亖閸ㄥ綊銆傞懖鈺冪＜缂備焦顭囧ú瀵糕偓娈垮枛閻栧ジ鐛€ｎ喗鍋愭繛鍫濈仢閺呫儱鈹戦敍鍕杭闁稿鍊濆畷鎴﹀礋椤撶姷鐓嬮梺鑽ゅ枑婢瑰棝寮抽敃鍌涚厵闁诡垳澧楅ˉ澶愬箚閻斿吋鈷戦柟绋垮绾剧敻鏌涚€ｎ偅宕岄柡灞界Ч閺屻劎鈧綆鍓欓埛宀勬⒑鐠団€虫灍闁挎洏鍨介獮鍐ㄢ枎閹存柨浜炬繛鎴炵懐閻掕姤銇勯敂璇插箹闁宠鍨块幃娆撴嚑椤掆偓椤も偓闂備焦鎮堕崝灞筋焽閳ユ剚鍤曢悹鍥皺閺嗗棝鏌涢弴銊ヤ簽闁稿﹦鍋涢—鍐Χ閸℃鐟愬┑鐐存綑濞差厼鐣烽幋鐐电懝闁逞屽墮椤繘鎮滃Ο璇差潯闂佺懓鍢查懟顖炲储閳╁啰绡€闁冲皝鍋撻柛鏇炵仛閻ｅ爼姊烘导娆戝埌闁诲繑姘ㄧ划顓㈡偄閻撳海鍔﹀銈嗗笒鐎氼剟寮告担琛″亾楠炲灝鍔氭繛璇х到閳讳粙顢旈崼鐔哄幍濡炪倖鐗曞Λ妤呭箠鎼淬劌鐒垫い鎺嶇缁楁氨绱掔紒妯兼创妤犵偞顭囬埀顒勬涧婢瑰﹪寮抽敍鍕＝濞达絽澹婇崕鎰版煕閵娿儲鍋ユ鐐插暙鐓ゆい蹇撳珋閳哄懏鐓冮弶鐐村閸忓矂鏌ㄥ☉娆戠煉婵﹥妞藉Λ鍐ㄢ槈鏉堚晛褰嬬紓鍌欑瀵泛顪冮挊澶屾殾闁硅揪绠戠粻濠氭倵濞戞顏堫敁閹惧墎纾藉ù锝呭閸庢挻绻涙径瀣缂佸倹甯掗～婵嬫嚋閻㈤潧骞楅梻浣虹帛閸旀洟顢氶銏犵厽闁靛牆顦伴悡鏇㈡煛閸屾艾鐨￠棅顒夊墴閺屾盯鍩為幆褌澹曞┑锛勫亼閸婃牠宕归悡搴樻灃闁哄洢鍨圭粈澶屸偓骞垮劚濞层劎澹曢悡搴涒偓鎺戭潩椤掑﹤濮涢梺浼欑秬妞存悂濡甸崟顖ｆ晝闁挎繂娲ㄩ悾濂告⒑闁偛鑻晶浼存煛娴ｈ鍊愰柍銉畵瀹曠厧鈹戦崘鈺冧簴闂備胶绮…鍥╁垝椤栫偛纾婚柍鈺佸暟缁犻箖鏌涢埄鍐剧劷闁瑰啿鎳橀弻锝夋晲閸粌鎯堥梺?
"""
import json
import asyncio
import httpx
import logging
import re
import html
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Optional, List, Dict
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, desc, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, async_session
from app.config import settings
from app.models.collected_product import CollectedProduct
from app.services.ali1688_detail_api import Ali1688DetailApiConfig, Ali1688DetailApiError, fetch_1688_detail
from app.services.collection_image_evidence import (
    apply_manual_selection_to_manifest,
    build_image_evidence_manifest,
    build_manual_image_asset_manifest,
    detail_items_for_manual_selection,
    merge_manual_asset_manifest,
    run_image_evidence_vision_analysis,
)
from app.services.collector_review_view_model import build_collector_review_view_model_v1
from app.utils import safe_json_loads, extract_price_cny, clean_sku_name, PipelineStatus, Verdict

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/collection", tags=["collection"])


@router.get("/collector-review/view-model/preview")
async def get_collector_review_view_model_preview() -> dict:
    """Return a pure in-memory read-only collector review preview contract."""
    return build_collector_review_view_model_v1(
        product_id="preview",
        raw_collection={
            "title": "Preview collector item",
            "price_cny": 0,
            "image_count": 0,
        },
        normalized_facts={},
        source_evidence=[],
        blockers=[
            {
                "code": "preview_only",
                "message": "Read-only preview data; no collector execution is allowed.",
                "next_action": "open_collector_review",
            }
        ],
    )


def _utcnow_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def normalize_1688_url(url: str) -> str:
    """Normalize 1688 offer URLs so plugin replays update the same product."""
    if not url:
        return ""
    match = re.search(r"/offer/(\d+)\.html", url)
    if match:
        return f"https://detail.1688.com/offer/{match.group(1)}.html"
    return url.split("#", 1)[0].split("?", 1)[0]


def extract_1688_offer_id(url: str) -> str:
    match = re.search(r"/offer/(\d+)\.html", url or "")
    return match.group(1) if match else ""



# Pydantic models

class StoreProductRequest(BaseModel):
    """Store collected product payload."""
    name: str = Field(..., min_length=1, max_length=500)
    category: str = Field("", max_length=200)
    keyword_ru: str = Field("", max_length=500)
    price_cny: float = Field(0, ge=0)
    price_range_min: float = Field(0, ge=0)
    price_range_max: float = Field(0, ge=0)
    weight_g: float = Field(0, ge=0)
    length_cm: float = Field(0, ge=0)
    width_cm: float = Field(0, ge=0)
    height_cm: float = Field(0, ge=0)
    sell_price_rub: float = Field(0, ge=0)
    supplier: str = Field("", max_length=200)
    url_1688: str = Field("", max_length=1000)
    logistics_type: str = Field("express_small", max_length=50)
    fulfillment: str = Field("rfbs", max_length=50)
    shipping_fee: float = Field(-1)
    is_free_shipping: bool = False
    main_image: str = Field("", max_length=1000)
    images: List[str] = Field(default_factory=list)
    min_order: int = Field(0, ge=0)
    description: str = Field("", max_length=10000)
    sales_count: int = Field(0, ge=0)
    sku_options: List[str] = Field(default_factory=list)
    sku_prices: List[float] = Field(default_factory=list)
    sku_weights: List[float] = Field(default_factory=list)
    sku_images: List[str] = Field(default_factory=list)
    sku_yinliu_flags: List[bool] = Field(default_factory=list)
    sku_selected_index: Optional[int] = None
    main_sku_name: str = Field("", max_length=500)
    main_sku_price: float = Field(0, ge=0)
    needs_manual_selection: bool = Field(False, description="Manual SKU selection required")
    review_count: int = Field(0, ge=0)
    page_html: str = Field("", max_length=50000, description="1688 page HTML snippet")
    all_images: str = Field("[]", max_length=100000, description="All product image URLs JSON array")
    api_data: str = Field("", max_length=500000, description="1688 API/context data")

    @field_validator("all_images", mode="before")
    @classmethod
    def serialize_all_images(cls, value: Any) -> str:
        """Accept role-aware image object arrays from the browser extension."""
        if value is None:
            return "[]"
        if isinstance(value, (list, dict)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)

    @field_validator("api_data", mode="before")
    @classmethod
    def serialize_api_data(cls, value: Any) -> str:
        """Accept structured 1688 API snapshots, including imageCaptureSummary."""
        if value is None:
            return ""
        if isinstance(value, (list, dict)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)

    @field_validator("api_data")
    @classmethod
    def validate_api_data_json(cls, value: str) -> str:
        """Fail loudly when the extension sends truncated or otherwise invalid JSON evidence."""
        if not value:
            return ""
        try:
            json.loads(value)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ValueError("api_data must be valid JSON; compact fields before serialization") from exc
        return value


class UpdateProductRequest(BaseModel):
    """Update collected product fields."""
    keyword_ru: Optional[str] = None
    sell_price_rub: Optional[float] = None
    logistics_type: Optional[str] = None
    fulfillment: Optional[str] = None
    sku_selected_index: Optional[int] = None
    ozon_category_id: Optional[int] = None
    length_cm: Optional[float] = None
    width_cm: Optional[float] = None
    height_cm: Optional[float] = None
    weight_g: Optional[float] = None


class ImageEvidenceRequest(BaseModel):
    download: bool = True
    max_ai_images: int = Field(8, ge=0, le=20)
    run_ai: bool = False


class ManualImageAssetItem(BaseModel):
    url: str = Field(..., min_length=1, max_length=2000)
    role: str = Field("unknown", max_length=30)
    source: str = Field("manual_selection", max_length=300)
    order: int = Field(0, ge=0)
    width: int = Field(0, ge=0)
    height: int = Field(0, ge=0)
    use_for_ai: bool = False
    use_for_translation: bool = True


class ManualImageAssetsRequest(BaseModel):
    assets: list[ManualImageAssetItem] = Field(default_factory=list, max_length=200)


class ImportProductRequest(BaseModel):
    """Manually import product data."""
    name: str = Field(..., min_length=1, max_length=500)
    category: str = Field("", max_length=200)
    price_cny: float = Field(0, ge=0)
    weight_g: float = Field(0, ge=0)
    supplier: str = Field("", max_length=200)
    url_1688: str = Field("", max_length=1000)
    main_image: str = Field("", max_length=1000)
    images: List[str] = Field(default_factory=list)
    description: str = Field("", max_length=10000)
    sales_count: int = Field(0, ge=0)
    sku_options: List[str] = Field(default_factory=list)
    sku_prices: List[float] = Field(default_factory=list)


class ProductResponse(BaseModel):
    """Collected product response."""
    id: int
    name: str
    category: str
    keyword_ru: str
    price_cny: float
    weight_g: float
    sell_price_rub: float
    supplier: str
    url_1688: str
    main_image: str
    min_order: int
    sales_count: int
    pipeline_status: str
    verdict: str
    collected_at: str

# 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾鐎涙鐭掔紒鐘崇墪椤繐煤椤忓嫮顦ㄩ梺鍦帛鐢帗娼忛崨瀛樷拺?Helper Functions 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾鐎涙鐭掔紒鐘崇墪椤繐煤椤忓嫮顦ㄩ梺鍦帛鐢帗娼忛崨瀛樷拺?

def _product_to_dict(p: CollectedProduct, include_detail: bool = False) -> dict:
    """Convert CollectedProduct to dict for API response."""
    base = {
        "id": p.id,
        "name": p.name,
        "category": p.category,
        "keyword_ru": p.keyword_ru,
        "price_cny": p.price_cny,
        "price_range_min": p.price_range_min,
        "price_range_max": p.price_range_max,
        "weight_g": p.weight_g,
        "length_cm": p.length_cm,
        "width_cm": p.width_cm,
        "height_cm": p.height_cm,
        "sell_price_rub": p.sell_price_rub,
        "supplier": p.supplier,
        "url_1688": p.url_1688,
        "main_image": p.main_image,
        "images": safe_json_loads(p.images, []),
        "min_order": p.min_order,
        "sales_count": p.sales_count,
        "sku_options": safe_json_loads(p.sku_options, []),
        "sku_prices": safe_json_loads(p.sku_prices, []),
        "sku_weights": safe_json_loads(p.sku_weights, []),
        "sku_images": safe_json_loads(p.sku_images, []),
        "sku_yinliu_flags": safe_json_loads(p.sku_yinliu_flags, []),
        "sku_selected_index": p.sku_selected_index,
        "main_sku_name": p.main_sku_name or "",
        "main_sku_price": p.main_sku_price or 0,
        "needs_manual_selection": p.needs_manual_selection or False,
        "review_count": p.review_count,
        "pipeline_status": p.pipeline_status,
        "verdict": p.verdict,
        "pipeline_result": safe_json_loads(p.pipeline_result, {}),
        "collected_at": p.collected_at.strftime("%Y-%m-%d %H:%M:%S") if p.collected_at else "",
        "updated_at": p.updated_at.strftime("%Y-%m-%d %H:%M:%S") if p.updated_at else "",
        # Russian content fields
        "title_ru_seo": p.title_ru_seo or "",
        "rich_description": p.rich_description or "",
        "topic_tags": safe_json_loads(p.topic_tags, []),
        "ozon_category_id": p.ozon_category_id,
        "ozon_attributes": safe_json_loads(p.ozon_attributes, {}),
    }
    if include_detail:
        base["description"] = p.description or ""
    else:
        base["description"] = p.description[:200] if p.description else ""
    return base


def _positive_float(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def _has_meaningful_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        stripped = value.strip()
        return bool(stripped) and stripped != "[]"
    return True


def _all_images_quality(value: Any) -> dict[str, int]:
    """Score collected image metadata so newer role-aware captures can replace legacy lists."""
    quality = {
        "items": 0,
        "role_items": 0,
        "detail_images": 0,
        "selling_point_images": 0,
        "legacy_items": 0,
    }
    if not _has_meaningful_value(value):
        return quality

    try:
        data = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError, json.JSONDecodeError):
        quality["legacy_items"] = 1
        return quality

    if not isinstance(data, list):
        quality["legacy_items"] = 1
        return quality

    for item in data:
        quality["items"] += 1
        if not isinstance(item, dict):
            quality["legacy_items"] += 1
            continue
        role = item.get("source_role")
        if role:
            quality["role_items"] += 1
        if role == "detail_image":
            quality["detail_images"] += 1
        elif role == "selling_point_image":
            quality["selling_point_images"] += 1
    return quality


def _normalize_collected_image_url(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    url = html.unescape(value).strip().replace("\\/", "/")
    if not url or url.startswith(("data:", "blob:")):
        return ""
    if url.startswith("//"):
        url = "https:" + url
    if not url.startswith(("http://", "https://")):
        return ""

    url = re.sub(
        r"(\.(?:jpg|jpeg|png|gif|webp))_(?:b|sum)\.(?:jpg|jpeg|png|gif|webp)([?#].*)?$",
        r"\1\2",
        url,
        flags=re.IGNORECASE,
    )
    size_match = re.match(
        r"^(.+?\.(?:jpg|jpeg|png|gif|bmp|heic|webp))_[^/?#]+(?:\.(?:jpg|jpeg|png|gif|webp))?([?#].*)?$",
        url,
        flags=re.IGNORECASE,
    )
    if size_match:
        url = size_match.group(1) + (size_match.group(2) or "")

    lower = url.lower()
    if "dmtracking.1688.com" in lower:
        return ""
    if "/cms/upload/" in lower:
        return ""
    if re.search(r"[-_]tps-\d+-\d+\.", lower):
        return ""
    if re.search(r"-\d+-tps-\d+-\d+\.", lower):
        return ""
    if re.search(r"/tfs/.*-\d{1,3}-\d{1,3}\.", lower):
        return ""
    if "-0-tbvideo" in lower or re.search(r"\.svg(?:[?#]|$)", lower):
        return ""
    return url


def _sanitize_all_images_payload(value: Any) -> str:
    try:
        data = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError, json.JSONDecodeError):
        return value if isinstance(value, str) else "[]"

    if not isinstance(data, list):
        return json.dumps(data, ensure_ascii=False)

    sanitized: list[Any] = []
    seen: set[str] = set()
    for item in data:
        if isinstance(item, dict):
            normalized = _normalize_collected_image_url(item.get("url") or item.get("src"))
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            cleaned = dict(item)
            cleaned["url"] = normalized
            cleaned.pop("src", None)
            sanitized.append(cleaned)
            continue

        normalized = _normalize_collected_image_url(item)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        sanitized.append(normalized)

    return json.dumps(sanitized, ensure_ascii=False)


def _should_apply_all_images_replay(current: Any, incoming: Any) -> bool:
    """Allow role-aware image captures to refresh legacy cached plugin payloads."""
    incoming_quality = _all_images_quality(incoming)
    current_quality = _all_images_quality(current)

    if incoming_quality["items"] <= 0:
        return current_quality["items"] <= 0 and _has_meaningful_value(incoming)

    if current_quality["items"] <= 0:
        return True

    incoming_role_signal = incoming_quality["role_items"] > 0
    current_role_signal = current_quality["role_items"] > 0
    if incoming_role_signal and not current_role_signal:
        return True

    incoming_detail_signal = incoming_quality["detail_images"] + incoming_quality["selling_point_images"]
    current_detail_signal = current_quality["detail_images"] + current_quality["selling_point_images"]
    if incoming_detail_signal > current_detail_signal:
        return True

    if not incoming_role_signal and current_role_signal:
        return False

    return _has_meaningful_value(incoming)


def _should_apply_replay_field(product: CollectedProduct, field: str, incoming: Any) -> bool:
    """Prevent browser-extension replays from erasing stronger facts with defaults."""
    current = getattr(product, field, None)

    if field in {"length_cm", "width_cm", "height_cm", "price_cny", "price_range_min", "price_range_max"}:
        incoming_number = _positive_float(incoming)
        if incoming_number <= 0 and _positive_float(current) > 0:
            return False

    if field == "weight_g":
        incoming_weight = _positive_float(incoming)
        current_weight = _positive_float(current)
        if incoming_weight <= 0 and current_weight > 0:
            return False
        if incoming_weight == 500 and current_weight > 0 and current_weight != 500:
            return False

    if field == "min_order":
        incoming_min_order = int(_positive_float(incoming))
        current_min_order = int(_positive_float(current))
        if incoming_min_order <= 0 and current_min_order > 0:
            return False

    if field in {"supplier", "main_image", "description", "page_html", "api_data"}:
        if not _has_meaningful_value(incoming) and _has_meaningful_value(current):
            return False

    if field == "all_images":
        return _should_apply_all_images_replay(current, incoming)

    if field in {"images", "sku_options", "sku_prices", "sku_weights", "sku_images", "sku_yinliu_flags"}:
        if not _has_meaningful_value(incoming) and _has_meaningful_value(current):
            return False

    return True


def _flatten_fact_text(value: Any, *, max_items: int = 300) -> str:
    """Flatten explicit page/API facts into searchable text without executing data."""
    parts: list[str] = []

    def walk(item: Any, depth: int = 0) -> None:
        if len(parts) >= max_items or depth > 8:
            return
        if isinstance(item, dict):
            if "key" in item and "value" in item and item.get("key") and item.get("value"):
                parts.append(f"{item.get('key')}: {item.get('value')}")
            for key, val in item.items():
                if isinstance(val, (dict, list)):
                    parts.append(str(key))
                    walk(val, depth + 1)
                elif val not in (None, ""):
                    parts.append(f"{key}: {val}")
            return
        if isinstance(item, list):
            for val in item:
                walk(val, depth + 1)
            return
        if item not in (None, ""):
            parts.append(str(item))

    walk(value)
    return "\n".join(parts)[:60000]


def _api_data_to_fact_text(api_data: str) -> str:
    if not api_data:
        return ""
    try:
        return _flatten_fact_text(json.loads(api_data))
    except (TypeError, ValueError, json.JSONDecodeError):
        return str(api_data)[:60000]


def _extract_product_pack_unit_weight(api_data: str) -> float:
    if not api_data:
        return 0
    try:
        payload = json.loads(api_data)
    except (TypeError, ValueError, json.JSONDecodeError):
        return 0

    def walk(item: Any, depth: int = 0) -> float:
        if depth > 8:
            return 0
        if isinstance(item, dict):
            product_pack = item.get("productPackInfo")
            if isinstance(product_pack, dict):
                fields = product_pack.get("fields")
                if isinstance(fields, dict) and fields.get("unitWeight") not in (None, ""):
                    try:
                        unit_weight_kg = float(fields["unitWeight"])
                    except (TypeError, ValueError):
                        return 0
                    if 0 < unit_weight_kg <= 50:
                        return round(unit_weight_kg * 1000, 2)
            for value in item.values():
                found = walk(value, depth + 1)
                if found:
                    return found
        if isinstance(item, list):
            for value in item:
                found = walk(value, depth + 1)
                if found:
                    return found
        return 0

    return walk(payload)


RISKY_WEIGHT_CONTEXT_PATTERN = re.compile(
    r"(productPackInfo|unitWeight|包装信息|商品件重尺|箱装|箱规|装箱|总量|总重|箱重|整箱|体积重)",
    re.IGNORECASE,
)


def _has_risky_weight_context(text: str) -> bool:
    return bool(RISKY_WEIGHT_CONTEXT_PATTERN.search(text or ""))


def _weight_value_appears_in_risky_context(text: str, grams: float) -> bool:
    if not text or grams <= 0:
        return False
    candidates = {str(int(round(grams))), f"{float(grams):.1f}", f"{float(grams):.2f}"}
    kg_value = grams / 1000
    candidates.update({f"{kg_value:g}", f"{kg_value:.1f}", f"{kg_value:.2f}", f"{kg_value:.3f}"})
    for match in re.finditer(r"\d+(?:\.\d+)?", text):
        if match.group(0) not in candidates:
            continue
        context = text[max(0, match.start() - 100): match.end() + 100]
        if RISKY_WEIGHT_CONTEXT_PATTERN.search(context):
            return True
    return False


def _append_collection_safety_note(api_data: str, note: str) -> str:
    try:
        payload = json.loads(api_data) if api_data else {}
    except (TypeError, ValueError, json.JSONDecodeError):
        payload = {"rawApiData": str(api_data)[:60000]} if api_data else {}
    if not isinstance(payload, dict):
        payload = {"rawApiData": payload}
    notes = payload.get("collectionSafetyNotes")
    if not isinstance(notes, list):
        notes = [] if notes in (None, "") else [str(notes)]
    if note not in notes:
        notes.append(note)
    payload["collectionSafetyNotes"] = notes
    return json.dumps(payload, ensure_ascii=False)


def _sanitize_request_weight_facts(req_weight_g: float, req_sku_weights: list, fact_text: str) -> tuple[float, list, list[str]]:
    notes: list[str] = []
    clean_weight = _positive_float(req_weight_g)
    clean_sku_weights = list(req_sku_weights or [])
    trusted_weight = _extract_trusted_product_weight(fact_text)

    if clean_weight > 0 and trusted_weight <= 0 and _weight_value_appears_in_risky_context(fact_text, clean_weight):
        clean_weight = 0
        notes.append("rejected_risky_packaging_or_piece_weight_as_product_weight")

    if clean_sku_weights and _has_risky_weight_context(fact_text):
        filtered = [
            value for value in clean_sku_weights
            if not _weight_value_appears_in_risky_context(fact_text, _positive_float(value))
        ]
        if len(filtered) != len(clean_sku_weights):
            clean_sku_weights = filtered
            notes.append("rejected_risky_packaging_or_piece_weight_as_sku_weight")

    return clean_weight, clean_sku_weights, notes


def _visible_text_from_html(raw_html: str) -> str:
    """Extract visible-ish text so DOM attributes/styles are not treated as product facts."""
    if not raw_html:
        return ""
    text = re.sub(r"<(script|style|svg|canvas)\b[^>]*>.*?</\1>", " ", raw_html, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)
    return text[:60000]


def _to_cm(value: float, unit: str) -> float:
    unit = (unit or "cm").lower()
    if unit in {"mm", "\u6beb\u7c73"}:
        return round(value / 10, 2)
    if unit in {"m", "\u7c73"}:
        return round(value * 100, 2)
    return round(value, 2)


def _to_grams(value: float, unit: str) -> float:
    unit = (unit or "g").lower()
    if unit in {"kg", "\u5343\u514b", "\u516c\u65a4"}:
        return round(value * 1000, 2)
    return round(value, 2)


def _extract_dimension_triplet(text: str) -> dict[str, float]:
    pattern = re.compile(
        r"(?:(?:\u5c3a\u5bf8|\u5305\u88c5\u5c3a\u5bf8|\u4ea7\u54c1\u5c3a\u5bf8|\u89c4\u683c\u5c3a\u5bf8)"
        r"\s*[:\uFF1A=]?\s*)?"
        r"(?P<a>\d+(?:\.\d+)?)\s*(?:x|X|\*|\u00d7|\u4e58)\s*"
        r"(?P<b>\d+(?:\.\d+)?)\s*(?:x|X|\*|\u00d7|\u4e58)\s*"
        r"(?P<c>\d+(?:\.\d+)?)\s*(?P<unit>mm|cm|\u5398\u7c73|\u6beb\u7c73|m|\u7c73)?"
    )
    for match in pattern.finditer(text or ""):
        nums = [float(match.group("a")), float(match.group("b")), float(match.group("c"))]
        if all(0 < n <= 10000 for n in nums):
            unit = match.group("unit") or ("mm" if max(nums) > 80 else "cm")
            return {
                "length_cm": _to_cm(nums[0], unit),
                "width_cm": _to_cm(nums[1], unit),
                "height_cm": _to_cm(nums[2], unit),
            }
    return {}


def _extract_1688_size_weight_table_dimensions(text: str) -> dict[str, float]:
    header = re.search(
        r"(?:\u957f|\u957f\u5ea6)\s*\(?cm\)?\s*"
        r"(?:\u5bbd|\u5bbd\u5ea6)\s*\(?cm\)?\s*"
        r"(?:\u9ad8|\u9ad8\u5ea6)\s*\(?cm\)?",
        text or "",
        re.IGNORECASE,
    )
    if not header:
        return {}

    tail = re.sub(r"\s+", "", (text or "")[header.end(): header.end() + 2000])
    match = re.search(
        r"(?P<length>\d{1,3}\.\d{2})(?P<width>\d{1,3}\.\d{2})(?P<height>\d{1,3}\.\d{2})",
        tail,
    )
    if not match:
        numbers = re.findall(r"\d+(?:\.\d+)?", tail)
        if len(numbers) < 3:
            compact = re.search(r"[^\d.](?P<length>\d{2})(?P<width>\d)(?P<height>\d)(?P<volume>\d{2,5})(?P<weight>\d{2,5})", tail)
            if not compact:
                return {}
            values = [
                float(compact.group("length")),
                float(compact.group("width")),
                float(compact.group("height")),
            ]
        else:
            values = [float(value) for value in numbers[:3]]
    else:
        values = [float(match.group("length")), float(match.group("width")), float(match.group("height"))]

    if not all(0 < value <= 300 for value in values):
        return {}
    return {
        "length_cm": round(values[0], 2),
        "width_cm": round(values[1], 2),
        "height_cm": round(values[2], 2),
    }


def _normalize_regex_token(token: str) -> str:
    return token.encode("utf-8").decode("unicode_escape") if "\\u" in token else token


def _extract_labeled_number(text: str, labels: list[str], units: str, *, kind: str) -> float:
    normalized_labels = [_normalize_regex_token(label) for label in labels]
    normalized_units = [_normalize_regex_token(unit) for unit in units.split("|") if unit]
    label_pattern = "|".join(re.escape(label) for label in normalized_labels)
    unit_pattern = "|".join(re.escape(unit) for unit in normalized_units)
    pattern = re.compile(
        rf"(?:{label_pattern})\s*(?:\(\s*({unit_pattern})\s*\))?\s*[:\uFF1A=]?\s*(\d+(?:\.\d+)?)\s*({unit_pattern})?",
        re.IGNORECASE,
    )
    match = pattern.search(text or "")
    if not match:
        return 0
    value = float(match.group(2))
    unit = match.group(3) or match.group(1) or ("g" if kind == "weight" else "cm")
    return _to_grams(value, unit) if kind == "weight" else _to_cm(value, unit)


def _extract_trusted_product_weight(text: str) -> float:
    """Extract product-level weight and reject packaging/box/total-weight context."""
    if not text:
        return 0

    strong = _extract_labeled_number(
        text,
        ["netWeight", "grossWeight", "pieceWeight", "\u4ea7\u54c1\u51c0\u91cd", "\u5355\u54c1\u51c0\u91cd",
         "\u51c0\u91cd", "\u5355\u54c1\u6bdb\u91cd", "\u6bdb\u91cd", "\u5355\u91cd", "\u4ef6\u91cd"],
        "g|kg|\\u514b|\\u5343\\u514b|\\u516c\\u65a4",
        kind="weight",
    )
    if strong > 0:
        return strong

    pattern = re.compile(
        r"(?:weight|\u4ea7\u54c1\u91cd\u91cf|\u91cd\u91cf)\s*"
        r"(?:\(\s*(g|kg|\u514b|\u5343\u514b|\u516c\u65a4)\s*\))?\s*"
        r"[:\uFF1A=]?\s*(\d+(?:\.\d+)?)\s*(g|kg|\u514b|\u5343\u514b|\u516c\u65a4)?",
        re.IGNORECASE,
    )
    for match in pattern.finditer(text):
        context = text[max(0, match.start() - 80): match.end() + 80]
        if RISKY_WEIGHT_CONTEXT_PATTERN.search(context):
            continue
        value = float(match.group(2))
        unit = match.group(3) or match.group(1) or "g"
        grams = _to_grams(value, unit)
        if _weight_value_appears_in_risky_context(text, grams):
            continue
        if 5 <= grams <= 50000:
            return grams
    return 0


def enrich_product_from_facts(
    req_weight_g: float,
    req_length_cm: float,
    req_width_cm: float,
    req_height_cm: float,
    req_sku_weights: list,
    api_data: str,
    page_html: str,
) -> dict:
    """Fill missing logistics facts from explicit 1688 page/API data."""
    fact_text = "\n".join(part for part in [_api_data_to_fact_text(api_data), _visible_text_from_html(page_html)] if part)
    safe_weight_g, safe_sku_weights, _notes = _sanitize_request_weight_facts(req_weight_g, req_sku_weights, fact_text)
    result = {
        "weight_g": safe_weight_g,
        "length_cm": _positive_float(req_length_cm),
        "width_cm": _positive_float(req_width_cm),
        "height_cm": _positive_float(req_height_cm),
        "sku_weights": safe_sku_weights,
    }
    if not fact_text:
        return result

    dims = _extract_dimension_triplet(fact_text) or _extract_1688_size_weight_table_dimensions(fact_text)
    for key in ("length_cm", "width_cm", "height_cm"):
        if result[key] <= 0 and dims.get(key):
            result[key] = dims[key]

    if result["length_cm"] <= 0:
        result["length_cm"] = _extract_labeled_number(
            fact_text, ["length", "depth", "\u957f", "\u957f\u5ea6"],
            "mm|cm|\\u5398\\u7c73|\\u6beb\\u7c73|m|\\u7c73", kind="dimension"
        )
    if result["width_cm"] <= 0:
        result["width_cm"] = _extract_labeled_number(
            fact_text, ["width", "\u5bbd", "\u5bbd\u5ea6"],
            "mm|cm|\\u5398\\u7c73|\\u6beb\\u7c73|m|\\u7c73", kind="dimension"
        )
    if result["height_cm"] <= 0:
        result["height_cm"] = _extract_labeled_number(
            fact_text, ["height", "\u9ad8", "\u9ad8\u5ea6"],
            "mm|cm|\\u5398\\u7c73|\\u6beb\\u7c73|m|\\u7c73", kind="dimension"
        )

    parsed_weight = _extract_trusted_product_weight(fact_text)
    if parsed_weight > 0 and (result["weight_g"] <= 0 or result["weight_g"] == 500):
        result["weight_g"] = parsed_weight
    if parsed_weight > 0 and not result["sku_weights"]:
        result["sku_weights"] = [parsed_weight]

    if not result["sku_weights"]:
        matches = re.findall(
            r"(?:sku|spec|option|\\u89c4\\u683c|\\u989c\\u8272|\\u5c3a\\u7801|\\u578b\\u53f7)[^\n]{0,60}?(\d+(?:\.\d+)?)\s*(g|kg)",
            fact_text,
            re.I,
        )
        result["sku_weights"] = [
            grams for grams in (_to_grams(float(value), unit) for value, unit in matches[:100]) if 0 < grams <= 50000
        ]

    return result


# 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾鐎涙鐭掔紒鐘崇墪椤繐煤椤忓嫮顦ㄩ梺鍦帛鐢帗娼忛崨瀛樷拺?API 缂傚倸鍊搁崐鎼佸磹閻戣姤鍊块柨鏇楀亾閾荤偤鐓崶銊р槈闁搞劌鍊块弻鐔煎箚閻楀牜妫勭紒?闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾鐎涙鐭掔紒鐘崇墪椤繐煤椤忓嫮顦ㄩ梺鍦帛鐢帗娼忛崨瀛樷拺?

@router.post("/store")
async def store_product(req: StoreProductRequest, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    """Store product data collected by the 1688 browser extension."""
    try:
        logger.info(
            "[STORE] received product: %s, api_data_len=%s, sku_options=%s, sku_prices=%s",
            req.name[:50],
            len(req.api_data),
            len(req.sku_options),
            len(req.sku_prices),
        )

        sku_options = req.sku_options
        sku_prices = req.sku_prices or []

        if (not sku_options or len(sku_options) == 0) and req.api_data and len(req.api_data) > 10:
            try:
                ctx = json.loads(req.api_data)
                if "skuInfoMap" in ctx:
                    logger.info("[STORE] extracting %s SKU entries from api_data", len(ctx["skuInfoMap"]))
                    sku_options = []
                    sku_prices = []
                    for key, value in ctx["skuInfoMap"].items():
                        name = clean_sku_name(key)
                        price = extract_price_cny(value)
                        if name and price > 0:
                            sku_options.append(name)
                            sku_prices.append(price)
            except Exception as exc:
                logger.warning("[STORE] api_data parse failed: %s", exc)

        valid_prices = [price for price in sku_prices if price is not None and price > 0]
        if len(valid_prices) == 0 and sku_options and len(sku_options) > 0:
            sku_prices = [req.price_cny] * len(sku_options)
            logger.info("[STORE] filled %s SKU prices from main price", len(sku_options))
        elif len(valid_prices) < len(sku_options or []):
            for index in range(len(sku_options)):
                if index >= len(sku_prices) or sku_prices[index] is None or sku_prices[index] == 0:
                    if index < len(sku_prices):
                        sku_prices[index] = req.price_cny
                    else:
                        sku_prices.append(req.price_cny)
            logger.info("[STORE] completed %s missing SKU prices", len(sku_options) - len(valid_prices))

        request_fact_text = "\n".join(
            part for part in [_api_data_to_fact_text(req.api_data), _visible_text_from_html(req.page_html)] if part
        )
        safe_req_weight_g, safe_req_sku_weights, safety_notes = _sanitize_request_weight_facts(
            req.weight_g,
            req.sku_weights,
            request_fact_text,
        )
        safe_api_data = req.api_data
        for safety_note in safety_notes:
            safe_api_data = _append_collection_safety_note(safe_api_data, safety_note)

        enriched = enrich_product_from_facts(
            req_weight_g=safe_req_weight_g,
            req_length_cm=req.length_cm,
            req_width_cm=req.width_cm,
            req_height_cm=req.height_cm,
            req_sku_weights=safe_req_sku_weights,
            api_data=safe_api_data,
            page_html=req.page_html,
        )
        if enriched["weight_g"] != req.weight_g or enriched["length_cm"] != req.length_cm:
            logger.info(
                "[STORE] enriched facts: weight %s -> %s, dimensions %sx%sx%s -> %sx%sx%s",
                req.weight_g,
                enriched["weight_g"],
                req.length_cm,
                req.width_cm,
                req.height_cm,
                enriched["length_cm"],
                enriched["width_cm"],
                enriched["height_cm"],
            )

        normalized_url_1688 = normalize_1688_url(req.url_1688)

        product_fields = {
            "name": req.name,
            "category": req.category,
            "keyword_ru": req.keyword_ru,
            "price_cny": req.price_cny,
            "price_range_min": req.price_range_min,
            "price_range_max": req.price_range_max,
            "weight_g": enriched["weight_g"],
            "length_cm": enriched["length_cm"],
            "width_cm": enriched["width_cm"],
            "height_cm": enriched["height_cm"],
            "sell_price_rub": req.sell_price_rub,
            "supplier": req.supplier,
            "url_1688": normalized_url_1688,
            "logistics_type": req.logistics_type,
            "fulfillment": req.fulfillment,
            "shipping_fee": req.shipping_fee,
            "is_free_shipping": req.is_free_shipping,
            "main_image": req.main_image,
            "images": json.dumps(req.images, ensure_ascii=False),
            "min_order": req.min_order,
            "description": req.description,
            "sales_count": req.sales_count,
            "sku_options": json.dumps(sku_options, ensure_ascii=False),
            "sku_prices": json.dumps(sku_prices),
            "sku_weights": json.dumps(enriched["sku_weights"]) if enriched["sku_weights"] else "[]",
            "review_count": req.review_count,
            "sku_images": json.dumps(req.sku_images, ensure_ascii=False),
            "sku_yinliu_flags": json.dumps(req.sku_yinliu_flags),
            "sku_selected_index": req.sku_selected_index,
            "main_sku_name": req.main_sku_name,
            "main_sku_price": req.main_sku_price,
            "needs_manual_selection": req.needs_manual_selection,
            "page_html": req.page_html,
            "all_images": _sanitize_all_images_payload(req.all_images),
            "api_data": safe_api_data,
            "pipeline_status": PipelineStatus.PENDING,
            "verdict": Verdict.UNKNOWN,
        }

        existing_product = None
        if normalized_url_1688:
            offer_id = extract_1688_offer_id(normalized_url_1688)
            if offer_id:
                result = await db.execute(
                    select(CollectedProduct).where(CollectedProduct.url_1688.like(f"%/offer/{offer_id}.html%"))
                )
            else:
                result = await db.execute(select(CollectedProduct).where(CollectedProduct.url_1688 == normalized_url_1688))
            existing_product = result.scalars().first()

        idempotent_replay = existing_product is not None
        if existing_product:
            product = existing_product
            for field, value in product_fields.items():
                if _should_apply_replay_field(product, field, value):
                    setattr(product, field, value)
            product.updated_at = _utcnow_naive()
        else:
            product = CollectedProduct(**product_fields)
            db.add(product)
        await db.commit()
        await db.refresh(product)

        return {
            "success": True,
            "message": "Product collected. Run the pipeline manually.",
            "product_id": product.id,
            "product_name": product.name,
            "offer_id": extract_1688_offer_id(product.url_1688 or ""),
            "canonical_url": product.url_1688,
            "idempotent_replay": idempotent_replay,
            "collected_at": product.collected_at.isoformat() if product.collected_at else None,
            "updated_at": product.updated_at.isoformat() if product.updated_at else None,
            "visible_in_frontend": True,
        }
    except Exception as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Store failed: {exc}")


@router.get("/1688-detail/{offer_or_id}")
async def get_1688_detail_from_api(offer_or_id: str):
    """Fetch 1688 product details through a configured server-side API provider."""
    config = Ali1688DetailApiConfig(
        provider=settings.ali_detail_provider,
        app_key=settings.ali_app_key,
        app_secret=settings.ali_app_secret,
        country=settings.ali_detail_country,
        detail_api_key=settings.ali_detail_api_key,
        detail_base_url=settings.ali_detail_base_url,
        timeout_seconds=settings.ali_detail_timeout_seconds,
    )
    try:
        return await fetch_1688_detail(offer_or_id, config=config)
    except Ali1688DetailApiError as exc:
        message = str(exc)
        status_code = 503 if "disabled" in message or "missing_" in message else 502
        raise HTTPException(status_code=status_code, detail=message) from exc


@router.get("/products")
async def list_products(
    db: AsyncSession = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: Optional[str] = Query(None, pattern=f"^({'|'.join(PipelineStatus.ALL)})$"),
):
    """Docstring."""
    try:
        latest_activity = func.coalesce(CollectedProduct.updated_at, CollectedProduct.collected_at)
        query = select(CollectedProduct).order_by(desc(latest_activity), desc(CollectedProduct.id))

        if status:
            query = query.where(CollectedProduct.pipeline_status == status)

        query = query.offset(offset).limit(limit)
        result = await db.execute(query)
        products = result.scalars().all()

        return {
            "success": True,
            "total": len(products),
            "products": [_product_to_dict(p) for p in products],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")


@router.get("/products/{product_id}")
async def get_product(product_id: int, db: AsyncSession = Depends(get_db)):
    """Docstring."""
    try:
        result = await db.execute(
            select(CollectedProduct).where(CollectedProduct.id == product_id)
        )
        p = result.scalar_one_or_none()
        if not p:
            raise HTTPException(status_code=404, detail="Product not found")

        return {
            "success": True,
            "product": _product_to_dict(p, include_detail=True),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")


@router.get("/products/{product_id}/image-evidence")
async def get_product_image_evidence(
    product_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Load an existing image evidence manifest without rebuilding or running AI."""
    try:
        result = await db.execute(
            select(CollectedProduct).where(CollectedProduct.id == product_id)
        )
        product = result.scalar_one_or_none()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")

        manifest_path = Path("data") / "collection_images" / str(product_id) / "manifest.json"
        if not manifest_path.exists():
            return {
                "success": True,
                "product_id": product_id,
                "manifest_path": str(manifest_path),
                "counts": {"total": 0, "main": 0, "gallery": 0, "sku": 0, "detail": 0, "unknown": 0},
                "selected_ai_images": [],
                "manual_detail_candidates": [],
                "blocker": "",
                "run_ai": False,
                "vision": None,
                "message": "existing image evidence manifest not found",
            }

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manual_asset_path = Path("data") / "collection_images" / str(product_id) / "manual" / "asset_manifest.json"
        if manual_asset_path.exists():
            manual_asset_manifest = json.loads(manual_asset_path.read_text(encoding="utf-8"))
            manifest = merge_manual_asset_manifest(manifest, manual_asset_manifest)
        selection_path = Path("data") / "collection_images" / str(product_id) / "manual_selection.json"
        if selection_path.exists():
            selection = json.loads(selection_path.read_text(encoding="utf-8"))
            manifest = apply_manual_selection_to_manifest(manifest, selection.get("selected_urls") or [])
        return {
            "success": True,
            "product_id": product_id,
            "manifest_path": manifest.get("manifest_path") or str(manifest_path),
            "counts": manifest.get("counts") or {},
            "selected_ai_images": manifest.get("selected_ai_images") or [],
            "manual_detail_candidates": manifest.get("manual_detail_candidates")
            or detail_items_for_manual_selection(manifest),
            "manual_selection_applied": bool(manifest.get("manual_selection_applied")),
            "manual_selection_count": int(manifest.get("manual_selection_count") or 0),
            "blocker": manifest.get("blocker") or "",
            "run_ai": False,
            "vision": manifest.get("vision"),
            "message": "existing image evidence manifest loaded",
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")


@router.post("/products/{product_id}/image-evidence")
async def build_product_image_evidence(
    product_id: int,
    req: ImageEvidenceRequest,
    db: AsyncSession = Depends(get_db),
):
    """Build local image evidence manifest for one collected product."""
    try:
        result = await db.execute(
            select(CollectedProduct).where(CollectedProduct.id == product_id)
        )
        product = result.scalar_one_or_none()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")

        manifest = await asyncio.to_thread(
            build_image_evidence_manifest,
            product,
            Path("data") / "collection_images",
            download=req.download,
            max_ai_images=req.max_ai_images,
        )
        manual_asset_path = Path("data") / "collection_images" / str(product_id) / "manual" / "asset_manifest.json"
        if manual_asset_path.exists():
            manual_asset_manifest = json.loads(manual_asset_path.read_text(encoding="utf-8"))
            manifest = merge_manual_asset_manifest(manifest, manual_asset_manifest)
        selection_path = Path("data") / "collection_images" / str(product_id) / "manual_selection.json"
        if selection_path.exists():
            selection = json.loads(selection_path.read_text(encoding="utf-8"))
            manifest = apply_manual_selection_to_manifest(manifest, selection.get("selected_urls") or [])
        vision_report = None
        if req.run_ai and not manifest["blocker"]:
            vision_report = await asyncio.to_thread(
                run_image_evidence_vision_analysis,
                product=product,
                manifest=manifest,
                run_validation=False,
            )
        return {
            "success": True,
            "product_id": product_id,
            "manifest_path": manifest["manifest_path"],
            "counts": manifest["counts"],
            "selected_ai_images": manifest["selected_ai_images"],
            "manual_detail_candidates": manifest.get("manual_detail_candidates") or [],
            "manual_selection_applied": bool(manifest.get("manual_selection_applied")),
            "manual_selection_count": int(manifest.get("manual_selection_count") or 0),
            "blocker": manifest["blocker"],
            "run_ai": bool(req.run_ai and not manifest["blocker"]),
            "vision": vision_report,
            "message": "image evidence manifest built; AI analysis is manual-gated",
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")


@router.get("/products/{product_id}/manual-image-selection")
async def get_manual_image_selection(product_id: int):
    """Read manual image selection (Product 38 local v1, no DB)."""
    selection_path = Path("data") / "collection_images" / str(product_id) / "manual_selection.json"
    if not selection_path.exists():
        return {
            "success": True,
            "product_id": product_id,
            "selection_path": str(selection_path),
            "selected_urls": [],
            "selected_count": 0,
            "updated_at": None,
            "message": "no manual selection saved yet",
        }
    try:
        data = json.loads(selection_path.read_text(encoding="utf-8"))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"manual_selection.json parse failed: {e}")
    selected_urls = data.get("selected_urls") or []
    return {
        "success": True,
        "product_id": product_id,
        "selection_path": str(selection_path),
        "selected_urls": selected_urls,
        "selected_count": len(selected_urls),
        "updated_at": data.get("updated_at"),
        "message": "manual selection loaded",
    }


class ManualImageSelectionRequest(BaseModel):
    """Manual image selection payload (local-only, no Ozon write)."""
    selected_urls: List[str] = Field(default_factory=list, max_length=200)

    @field_validator("selected_urls")
    @classmethod
    def _strip_and_dedupe(cls, urls: List[str]) -> List[str]:
        seen: set[str] = set()
        out: List[str] = []
        for url in urls:
            url = (url or "").strip()
            if not url or url in seen:
                continue
            if len(url) > 2000:
                raise ValueError("url too long")
            seen.add(url)
            out.append(url)
        return out


@router.put("/products/{product_id}/manual-image-selection")
async def save_manual_image_selection(
    product_id: int,
    req: ManualImageSelectionRequest,
):
    """Save manual image selection to local manual_selection.json (does NOT touch manifest.json)."""
    base_dir = Path("data") / "collection_images" / str(product_id)
    base_dir.mkdir(parents=True, exist_ok=True)
    selection_path = base_dir / "manual_selection.json"
    payload = {
        "product_id": product_id,
        "selected_urls": req.selected_urls,
        "updated_at": datetime.now(UTC).replace(tzinfo=None).isoformat() + "Z",
    }
    selection_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "success": True,
        "product_id": product_id,
        "selection_path": str(selection_path),
        "selected_urls": payload["selected_urls"],
        "selected_count": len(payload["selected_urls"]),
        "updated_at": payload["updated_at"],
        "message": "manual selection saved (local only, manifest.json untouched)",
    }


@router.post("/products/{product_id}/image-assets")
async def save_product_image_assets(
    product_id: int,
    req: ManualImageAssetsRequest,
    db: AsyncSession = Depends(get_db),
):
    """Download user-selected 1688 image assets into backend storage."""
    try:
        result = await db.execute(
            select(CollectedProduct).where(CollectedProduct.id == product_id)
        )
        product = result.scalar_one_or_none()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")

        manifest = await asyncio.to_thread(
            build_manual_image_asset_manifest,
            product=product,
            base_dir=Path("data") / "collection_images",
            selected_assets=[item.model_dump() for item in req.assets],
        )
        return {
            "success": True,
            "product_id": product_id,
            "manifest_path": manifest["manifest_path"],
            "counts": manifest["counts"],
            "downloaded": manifest["downloaded"],
            "failed": manifest["failed"],
            "failure_details": manifest.get("failure_details", []),
            "selected_ai_images": manifest["selected_ai_images"],
            "message": "manual image assets saved",
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")


@router.delete("/products/{product_id}")
async def delete_product(product_id: int, db: AsyncSession = Depends(get_db)):
    """Docstring."""
    try:
        result = await db.execute(
            select(CollectedProduct).where(CollectedProduct.id == product_id)
        )
        p = result.scalar_one_or_none()
        if not p:
            raise HTTPException(status_code=404, detail="Product not found")

        await db.delete(p)
        await db.commit()
        return {"success": True, "message": "Product deleted"}
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")


@router.get("/image-proxy")
async def proxy_image(url: str = Query(..., description="闂傚倸鍊搁崐鐑芥倿閿曞倸绠栭柛顐ｆ礀绾惧潡寮堕崼娑樺婵炲懐濞€閺屻倝骞侀幒鎴濆濠电偛鎳愭繛鈧柡宀嬬節瀹曞ジ顢曢敐鍥уL")):
    """
    闂傚倸鍊搁崐鐑芥倿閿曞倸绠栭柛顐ｆ礀绾惧潡寮堕崼娑樺婵炲懐濞€閺屻倝骞侀幒鎴濆濠电偛鎳愭繛鈧柡灞糕偓鎰佸悑闁告劑鍔岄‖瀣渻閵堝倹娅囬柛蹇旓耿瀵濡搁妷銏℃杸闂佺硶鍓濋敋妞わ腹鏅犲?- 闂傚倸鍊峰ù鍥х暦閻㈢绐楅柟鎵閸嬶繝寮堕崼姘珔缂佽翰鍊曢湁闁绘ê妯婇崕蹇曠磼?688闂傚倸鍊搁崐鎼佸磹閹间礁纾归柟闂寸閻ゎ喚鈧娲栧ú锝夋倿婵犲啰绠鹃柛鈩冾殘鐠愨晠鏌涘┑鍡楊伌闁告艾顑呴…璺ㄦ崉娓氼垰鍓抽梺鍛婄懃鐎氼厽绌辨繝鍥ч煫鍥ㄦ礀閸╁矂姊洪崫銉ユ珡闁搞劌鐖煎顐㈩吋婢跺﹤鍞ㄥ?

    婵犵數濮烽弫鎼佸磻閻樿绠垫い蹇撴缁€濠囨煃瑜滈崜姘辨崲濞戞瑥绶為悗锝庡亞椤︿即鎮楀▓鍨珮闁稿锕ユ穱濠囨嚋闂堟稓绐炴繝鐢靛Т閸犳艾螞閻斿吋鈷掑ù锝堟閸氬綊鏌涢悩鍐插缂佹梻鍠栧畷鍗炩枎閹邦剙骞戦梻? /api/collection/image-proxy?url=https://cbu01.alicdn.com/...
    """
    import base64
    from fastapi import Response

    # 濠电姷鏁告慨鐑姐€傞挊澹╋綁宕ㄩ弶鎴狅紱闂侀€炲苯澧撮柡灞剧〒閳ь剨缍嗛崑鍛暦瀹€鍕厸鐎光偓鐎ｎ剛锛熸繛瀵稿婵″洭骞忛悩璇茬闁圭儤鍩堝銉モ攽閻樻鏆柍褜鍓欓崯璺ㄧ棯瑜旈弻鐔碱敊閻撳簶鍋撻幖浣瑰仼闁绘垼妫勫敮闂佸啿鎼崐鐟扳枍閸℃稒鈷戦柛蹇涙？閼割亪鏌涙惔銏㈡创闁轰礁鍟村畷鎺戔槈閹烘挸顏洪梻鍌欑閹诧繝宕濋幋锕€绀夌€广儱顦壕濠氭煏婢跺棙娅嗛柣鎾存礋閺屻劌鈹戦崱鈺傂ч梺杞版祰娴滎剛妲愰幒妤€纾兼慨妯荤樂瑜庨〃銉╂倷瀹割喖鍓伴梺瀹狀潐閸ㄥ灝鐣烽崼鏇炵厸濠电姴鍟伴弻鍫ユ⒒?
    if "alicdn.com" not in url and "1688.com" not in url:
        # 闂傚倸鍊搁崐鎼佸磹閹间礁纾归柟闂寸劍閸嬪鐓崶銊р槈缁炬儳顭烽弻鏇㈠醇濠靛洤鏅甸梺缁樻閵嗏偓闁稿鎹囬弫鎰償閳╁啰浜堕梻浣虹帛閹告悂宕愰崸妤€绠栨慨妞诲亾闁诡喗鐟ч幑鍕姜閻楀牏娼栭梻鍌氬€搁崐鎼佸箠韫囨稒鏅濋柕蹇嬪€曢拑鐔哥箾閹存瑥鐏╅崬顖炴⒑闂堟侗妲堕柛搴櫍楠炴劙宕橀埡鍐槇闂佸啿鐨濋崑鎾绘煕閺囥劌骞栭柍宄扮焸濮婄儤娼幍顕呮М缂備礁顦伴幐鎶藉箖閹€鏀介悗锝庝簽閸旓箑顪冮妶鍡楀潑闁稿鎹囬幃锟犲Χ婢跺鍘遍悷婊冮叄閵嗗啴宕ㄩ婊€绗夐梺瑙勫劶婵倝鎮¤箛鎿冪唵閻犺櫣鍎らˉ鐐寸箾閸涱厽鍣虹紒缁樼洴瀹曘劑顢曢姀顫礄闂備浇顕栭崰妤呫€冮崼銉ョ疅闁圭虎鍠栫粈瀣亜閺冨倵鎷℃俊顐ゅ枛濮?
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url=url)

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            # 濠电姷鏁告慨鐑藉极閹间礁纾块柟瀵稿Х缁€濠囨煃瑜滈崜姘跺Φ閸曨垰鍗抽柛鈩冾殔椤忣亪鏌?Referer 婵犵數濮烽弫鍛婃叏娴兼潙鍨傞柣鎾崇岸閺嬫牗绻涢幋娆忕労闁轰礁顑嗛妵鍕箻鐠虹洅銏ゆ煕閵婏妇绠栭柕鍥у楠炲洭宕滄担鑽锋垶绻涚€涙ê娈犻柛濠冪箞瀵鈽夐姀鐘栥劍銇勯弮鍌氬付妞ゎ偒浜滈湁婵犲﹤瀚ú瀛樻叏婵犲啯銇濋柟顔界矒閸╋繝宕掑☉姘稻濠碉紕鍋戦崐鎴﹀礉瀹€鍕櫇妞ゅ繐鐗忓畵?
            headers = {
                "Referer": "https://detail.1688.com/",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            }
            resp = await client.get(url, headers=headers, follow_redirects=True)

            if resp.status_code != 200:
                raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")

            content_type = resp.headers.get("content-type", "image/jpeg")

            return Response(
                content=resp.content,
                media_type=content_type,
                headers={
                    "Cache-Control": "public, max-age=86400",  # 缂傚倸鍊搁崐鎼佸磹閹间礁纾归柟闂寸绾惧湱鎲搁悧鍫濈瑨缂佺姳鍗抽弻鐔兼⒒鐎电濡介梺?婵?
                    "Access-Control-Allow-Origin": "*"
                }
            )
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Request timeout")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")


@router.patch("/products/{product_id}")
async def update_product(product_id: int, req: UpdateProductRequest, db: AsyncSession = Depends(get_db)):
    """Update collected product fields."""
    try:
        result = await db.execute(
            select(CollectedProduct).where(CollectedProduct.id == product_id)
        )
        p = result.scalar_one_or_none()
        if not p:
            raise HTTPException(status_code=404, detail="Product not found")

        if req.keyword_ru is not None:
            p.keyword_ru = req.keyword_ru
        if req.sell_price_rub is not None:
            p.sell_price_rub = req.sell_price_rub
        if req.logistics_type is not None:
            p.logistics_type = req.logistics_type
        if req.fulfillment is not None:
            p.fulfillment = req.fulfillment
        if req.sku_selected_index is not None:
            p.sku_selected_index = req.sku_selected_index
        if req.ozon_category_id is not None:
            p.ozon_category_id = req.ozon_category_id
        if req.length_cm is not None:
            p.length_cm = req.length_cm
        if req.width_cm is not None:
            p.width_cm = req.width_cm
        if req.height_cm is not None:
            p.height_cm = req.height_cm
        if req.weight_g is not None:
            p.weight_g = req.weight_g

        await db.commit()
        await db.refresh(p)
        return {"success": True, "message": "Product updated", "product": _product_to_dict(p)}
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")


@router.post("/products/{product_id}/select-sku")
async def select_sku(product_id: int, body: dict, db: AsyncSession = Depends(get_db)):
    """Docstring."""
    try:
        sku_index = body.get("sku_index")
        if sku_index is not None and not isinstance(sku_index, int):
            raise HTTPException(status_code=400, detail="Bad request")

        result = await db.execute(
            select(CollectedProduct).where(CollectedProduct.id == product_id)
        )
        p = result.scalar_one_or_none()
        if not p:
            raise HTTPException(status_code=404, detail="Product not found")

        p.sku_selected_index = sku_index
        await db.commit()
        await db.refresh(p)

        sku_prices = safe_json_loads(p.sku_prices, [])
        sku_options = safe_json_loads(p.sku_options, [])

        return {
            "success": True,
            "sku_index": sku_index,
            "selected_price": sku_prices[sku_index] if sku_index is not None and sku_index < len(sku_prices) else p.price_cny,
            "selected_option": sku_options[sku_index] if sku_index is not None and sku_index < len(sku_options) else None,
        }
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")


@router.post("/products/{product_id}/refresh-sku-prices")
async def refresh_sku_prices(product_id: int, db: AsyncSession = Depends(get_db)):
    """Refresh SKU prices from the original 1688 product page."""
    try:
        result = await db.execute(
            select(CollectedProduct).where(CollectedProduct.id == product_id)
        )
        p = result.scalar_one_or_none()
        if not p:
            raise HTTPException(status_code=404, detail="Product not found")

        url = p.url_1688
        if not url or "1688.com" not in url:
            raise HTTPException(status_code=400, detail="Bad request")

        old_options = safe_json_loads(p.sku_options, [])
        old_prices = safe_json_loads(p.sku_prices, [])
        old_price_cny = p.price_cny

        # 闂傚倸鍊搁崐鐑芥嚄閸洏鈧焦绻濋崶褎妲梺鍝勭▉閸樿偐绮婚悧鍫熷弿婵犻潧妫滈～锕€霉?688婵犵數濮烽。顔炬閺囥垹纾婚柟杈剧畱绾捐淇婇妶鍛櫣闁哄绶氶幃褰掑炊瑜庨埢鏇㈡煟?
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)

        if resp.status_code != 200:
            raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")

        html = resp.text

        from app.services.ai_comprehensive import comprehensive_analysis

        ai_result = await comprehensive_analysis(
            html_snippet=html[:50000],
            image_urls=safe_json_loads(p.images, []),
            page_url=url
        )

        new_options = []
        new_prices = []
        new_price_cny = old_price_cny

        if ai_result and "error" not in ai_result:
            sku_list = ai_result.get("sku_list", [])
            valid = [s for s in sku_list if not s.get("filter_out") and not s.get("sold_out")]
            if valid:
                new_options = [s["name"] for s in valid]
                new_prices = [s.get("price_cny", 0) for s in valid]
            pr = ai_result.get("price_info", {})
            if pr.get("min_price_cny"):
                new_price_cny = pr.get("min_price_cny", old_price_cny)

        if not new_options:
            from app.services.ai_page_analyzer import analyze_page_html
            ai_page = await analyze_page_html(html[:30000], url)
            if ai_page and "error" not in ai_page:
                valid = [s for s in ai_page.get("sku_list", []) if not s.get("filter_out")]
                if valid:
                    new_options = [s["name"] for s in valid]
                    new_prices = [s.get("price", 0) for s in valid]
                    pr = ai_page.get("price_range", {})
                    if pr.get("min"):
                        new_price_cny = pr.get("min", old_price_cny)

        if not new_options:
            return {
                "success": True,
                "message": "OK",
                "product_id": p.id,
                "price_changed": False,
            }

        history_entry = {
            "timestamp": _utcnow_naive().isoformat(),
            "old_sku_prices": old_prices,
            "old_price_cny": old_price_cny,
            "new_sku_prices": new_prices,
            "new_price_cny": new_price_cny,
        }
        existing_history = safe_json_loads(p.price_history, [])
        existing_history.append(history_entry)
        p.price_history = json.dumps(existing_history[-20:], ensure_ascii=False)

        p.sku_options = json.dumps(new_options, ensure_ascii=False)
        p.sku_prices = json.dumps(new_prices)
        p.price_cny = new_price_cny
        p.price_range_min = min(new_prices) if new_prices else 0
        p.price_range_max = max(new_prices) if new_prices else 0
        p.updated_at = _utcnow_naive()

        await db.commit()
        await db.refresh(p)

        return {
            "success": True,
            "message": "OK",
            "product_id": p.id,
            "old_sku_prices": old_prices,
            "old_price_cny": old_price_cny,
            "new_sku_prices": new_prices,
            "new_price_cny": new_price_cny,
            "price_changed": old_prices != new_prices or old_price_cny != new_price_cny,
        }

    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")


# 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾鐎涙鐭掔紒鐘崇墪椤繐煤椤忓嫮顦ㄩ梺鍦帛鐢帗娼忛崨瀛樷拺?闂傚倸鍊搁崐椋庣矆娓氣偓楠炲鏁撻悩鍐叉疄闂佺粯鍔﹂崜锕€鈻撻懞銉﹀弿婵犻潧妫滈～锕€霉濠婂啰绉洪柡宀€鍠撶槐鎺楀閻樺磭浜堕梻浣规偠閸婃洟鏁冮妷鈺佄﹂柛鏇ㄥ枤閻も偓闂佸湱鍋撻崜姘婵傚憡鍋犳慨妯哄船閺嬪酣鏌嶇憴鍕伌闁诡喗鐟╅幃浠嬫偨閻㈠灚顫岄梻鍌欒兌缁垳鏁鍡欎笉闁规崘宕靛畵渚€鏌熼柇锕€骞栫紒鍓佸仧閳ь剙鍘滈崑鎾绘煃瑜滈崜娆掔亱?闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾鐎涙鐭掔紒鐘崇墪椤繐煤椤忓嫮顦ㄩ梺鍦帛鐢帗娼忛崨瀛樷拺?

async def auto_run_pipeline(product_id: int):
    """Run the selection pipeline after collection."""
    try:
        from app.routers.selection import ManualCollectRequest, RunPipelineRequest, run_manual_pipeline

        async with async_session() as db:
            result = await db.execute(
                select(CollectedProduct).where(CollectedProduct.id == product_id)
            )
            dbp = result.scalar_one_or_none()
            if not dbp:
                logger.warning("[auto-pipeline] product %s not found", product_id)
                return

            dbp.pipeline_status = PipelineStatus.RUNNING
            await db.commit()

            sku_data = safe_json_loads(dbp.sku_options, [])
            sku_prices = safe_json_loads(dbp.sku_prices, [])
            selected_idx = dbp.sku_selected_index
            selected_price = sku_prices[selected_idx] if selected_idx is not None and selected_idx >= 0 and selected_idx < len(sku_prices) else dbp.price_cny

            product_req = ManualCollectRequest(
                id=dbp.id, name=dbp.name, category=dbp.category or '',
                keyword_ru=dbp.keyword_ru or '',
                price_cny=selected_price or dbp.price_cny,
                price_range={"min": dbp.price_range_min or 0, "max": dbp.price_range_max or 0},
                weight_g=dbp.weight_g or 0,
                sell_price_rub=dbp.sell_price_rub or 0,
                supplier=dbp.supplier or '',
                url_1688=dbp.url_1688 or '',
                main_image=dbp.main_image or '',
                images=safe_json_loads(dbp.images, []),
                sku_options=sku_data,
                sku_prices=sku_prices,
                sku_selected_index=selected_idx,
                description=(dbp.description or '')[:5000],
                sales_count=dbp.sales_count or 0,
            )


            try:
                raw = None
                if dbp.api_data and len(dbp.api_data) > 50:
                    try:
                        ctx = json.loads(dbp.api_data)
                        idata = ctx.get('initData', ctx) if isinstance(ctx, dict) else {}
                        gdata = idata.get('globalData', {}) if isinstance(idata, dict) else {}
                        sku_model = gdata.get('skuModel', {}) if isinstance(gdata, dict) else {}
                        sku_info_map = sku_model.get('skuInfoMap', {})

                        if sku_info_map and len(sku_info_map) > 0:
                            from app.services.playwright_extractor import RawProductData
                            raw = RawProductData()

                            raw.title_cn = (gdata.get('title') or
                                idata.get('title') or dbp.name or '')
                            if not raw.title_cn:
                                raw.title_cn = gdata.get('seoTitle', '')

                            raw.offer_id = str(idata.get('offerId', ''))
                            if not raw.offer_id:
                                m = re.search(r'offer/(\d+)', dbp.url_1688 or '')
                                if m: raw.offer_id = m.group(1)

                            keys = list(sku_info_map.keys())
                            if keys:
                                first_key = keys[0]
                                raw.main_sku_name = first_key.replace(';', ' / ')
                                first_detail = sku_info_map[first_key]
                                raw.price_cny = extract_price_cny(first_detail)
                                raw.sku_image = first_detail.get('img', '') or first_detail.get('image', '')

                            store = idata.get('storeInfo', idata.get('shopInfo', {}))
                            raw.supplier = store.get('name', store.get('companyName', '')) if isinstance(store, dict) else ''

                            ppi = idata.get('productDetailModule', {}).get('productPageInfo', {}) if isinstance(idata, dict) else {}
                            # 1688 productPageInfo.unitWeight can be packaging/box weight, not single-product weight.
                            if raw.weight_g == 500:  # 婵犵數濮甸鏍窗濡ゅ啯鏆滄俊銈呭暟閻瑩鏌熼悜妯镐粶闁逞屽墾缁犳挸鐣锋總绋课ㄦい鏃囧Г濞呭秴鈹戦悩鍨毄濠殿喚鏁婚幊婵嬪礈瑜嶉ˉ姘舵煕閿旇骞樻俊顐灡閵囧嫰骞橀崡鐐靛姶濠碘槅鍋呴崹鍦閹烘鐒垫い鎺嶇缁剁偤鏌熼柇锕€骞栭柍褜鍓欓悥濂告偂椤愶箑鐐婇柕濠忚吂閹疯崵绱撴担鍝勑ｇ€光偓閹间礁钃?pieceWeightScale
                                pws = ppi.get('pieceWeightScale', {}).get('pieceWeightScaleInfo', [])
                                if pws and pws[0].get('weight'):
                                    try:
                                        raw.weight_g = int(float(pws[0]['weight']))
                                    except (ValueError, TypeError):
                                        pass

                            # 婵犵數濮烽弫鎼佸磻閻樿绠垫い蹇撴缁躲倕螖閿濆懎鏆欑紒鐘卞嵆閺岀喓鎲撮崟顐㈩潊闂?
                            pack = ppi.get('packInfo', {}) if isinstance(ppi, dict) else {}
                            raw.length_mm = int(pack.get('length', 0) or 0)
                            raw.width_mm = int(pack.get('width', 0) or 0)
                            raw.height_mm = int(pack.get('height', 0) or 0)

                            # 闂傚倸鍊搁崐鐑芥倿閿曞倸绠栭柛顐ｆ礀绾惧潡寮堕崼娑樺婵炲懐濞€閺屻倝骞侀幒鎴濆濠?
                            images = gdata.get('images', []) if isinstance(gdata, dict) else []
                            raw.images = [img if isinstance(img, str) else (img.get('url', img.get('src', '')) if isinstance(img, dict) else '')
                                        for img in (images or [])[:10] if img]
                            if not raw.images:
                                raw.images = [dbp.main_image] if dbp.main_image else []

                            # 闂傚倸鍊峰ù鍥敋瑜忛幑銏ゅ箳濡も偓绾惧鏌ｉ弮鍌氬付缁炬儳顭烽弻锝夊箛椤掍焦鍎撻梺?
                            raw.sku_props = sku_model.get('skuProps', [])
                            raw.attributes_cn = {}
                            attrs = gdata.get('attributes', gdata.get('attrs', {})) if isinstance(gdata, dict) else {}
                            if isinstance(attrs, dict):
                                for k, v in attrs.items():
                                    if isinstance(v, dict):
                                        raw.attributes_cn[k] = str(v.get('value', v.get('name', '')))
                                    elif isinstance(v, str):
                                        raw.attributes_cn[k] = v

                            logger.info(
                                "[v2] parsed api_data: title=%s, sku=%s, price=%s", raw.title_cn[:40], raw.main_sku_name, raw.price_cny
                            )
                    except Exception as api_e:
                        logger.warning("[v2] api_data parse failed: %s", api_e)
                # 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?婵犵數濮烽弫鍛婃叏閻戝鈧倹绂掔€ｎ亞鍔﹀銈嗗坊閸嬫捇鏌涢悢閿嬪仴闁糕斁鍋撳銈嗗坊閸嬫挾绱撳鍜冭含妤?api_data 闂傚倸鍊峰ù鍥х暦閻㈢绐楅柟鎵閸嬶繝寮堕崼姘珔缂佽翰鍊曡灃闁挎繂鎳庨弳鐐烘煕婵犲嫭鏆柡灞诲€濋獮渚€骞掗幋婵嗩潛缂傚倷绀佹晶搴ㄥ磻閵堝拋鍤曢柛顐ｆ礀闁卞洦銇勯幇鍨窔闁告垳绮欓幃璺侯潩椤撶姷鐤勫┑顔硷攻濡炰粙鐛幇顓熷劅闁挎繂鍊归～宥夋⒒娴ｇ鎮戞俊鐐叉健瀹曞綊宕奸弴鐐电暰闂佸憡鍔﹂崰鏍矆閸垺鍠愰幖杈剧岛閸?Playwright闂傚倸鍊搁崐鐑芥倿閿旈敮鍋撶粭娑樻噽閻瑩鏌熸潏楣冩闁稿顑夐弻娑樷槈閸楃偟浠銈庡亝濞茬喖寮婚悢灏佹灁闁割煈鍠楅悘宥夋⒑缁嬫鍎愰柣妤冨█瀵?sec闂傚倸鍊搁崐鐑芥嚄閸洖绠犻柟鎹愵嚙閸氬綊鏌″搴′簼濠殿垰銈搁弻銊モ攽閸℃ê顦╁銈庡亝濞叉鎹㈠┑瀣棃婵炴垶鐟ョ粣娑橆渻閵堝倹娅囬柛蹇旓耿瀵鈽夊Ο閿嬵潔闂佸憡顨堥崑娑綖椤愩倗纾藉ù锝呭閸庡繘鏌ㄩ弴銊ら偗鐎殿喛顕ч埥澶婎潨閸℃ê鍏婃俊鐐€栫敮鎺斺偓姘卞厴閸┾偓妞ゆ帊绶″▓鏇㈡煏閸パ冾伃闁轰礁鍊婚幏鐘诲箵閹哄棙瀚梻?闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?
                if not raw and dbp.url_1688 and "1688.com" in dbp.url_1688:
                    try:
                        from app.services.playwright_extractor import PlaywrightExtractor
                        extractor = PlaywrightExtractor(headless=True)
                        raw = await extractor.extract(dbp.url_1688)
                        logger.info("legacy log")
                        try:
                            await extractor.close()
                        except Exception:
                            pass
                    except Exception as pw_e:
                        logger.warning("legacy log")

                # 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?婵犵數濮烽弫鍛婃叏閻戝鈧倹绂掔€ｎ亞鍔﹀銈嗗坊閸嬫捇鏌涢悢閿嬪仴闁糕斁鍋撳銈嗗坊閸嬫挾绱撳鍜冭含妤犵偛鍟灒閻犲洩灏欑粣鐐烘⒑瑜版帒浜伴柛鎾寸懇閹?raw data闂傚倸鍊搁崐鐑芥倿閿旈敮鍋撶粭娑樻噽閻瑩鏌熸潏楣冩闁稿孩鏌ㄩ埞鎴﹀磼濠婂海鍔哥紓浣哄缁蹭粙鈥旈崘顏佸亾閿濆簼绨奸柟鐧哥悼閻?Layer 1-4 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?
                if raw and raw.main_sku_name:
                    # 闂傚倸鍊搁崐椋庣矆娓氣偓楠炴牠顢曢埛姘そ婵¤埖寰勭€ｎ亙妲愰梻渚€娼ц墝闁哄懏鐩幏鎴︽偄鐏忎焦鏂€闂佺粯锚瀵爼骞栭幇鐗堢厸闁告洍鏅涢崝锕傛煛鐏炵喎妫涢悿鈧┑顔筋焽閸樠冣枔閹扮増鈷戦悶娑掆偓鍏呭闂備線娼ц墝闁哄懏绮撳畷鎰板垂椤愩倗顔曢梺鐟邦嚟閸嬬喖骞婇幇顓犵闁割偆鍠愮粈鍐煏?
                    if raw.title_cn and raw.title_cn != dbp.name:
                        dbp.name = raw.title_cn
                    if raw.price_cny > 0:
                        dbp.price_cny = raw.price_cny
                    if raw.weight_g > 0:
                        dbp.weight_g = raw.weight_g
                    if raw.length_mm > 0 and raw.width_mm > 0 and raw.height_mm > 0:
                        dbp.length_cm = raw.length_mm / 10.0
                        dbp.width_cm = raw.width_mm / 10.0
                        dbp.height_cm = raw.height_mm / 10.0
                    if raw.supplier and raw.supplier != dbp.supplier:
                        dbp.supplier = raw.supplier
                    if raw.images:
                        dbp.images = json.dumps(raw.images, ensure_ascii=False)
                        if raw.images[0]:
                            dbp.main_image = raw.images[0]
                    if raw.main_sku_name:
                        dbp.sku_options = json.dumps([raw.main_sku_name], ensure_ascii=False)
                        dbp.sku_prices = json.dumps([raw.price_cny])
                        dbp.sku_yinliu_flags = "[]"
                    if raw.sku_image:
                        sku_images = json.loads(dbp.sku_images) if dbp.sku_images else []
                        if raw.sku_image not in sku_images:
                            sku_images.insert(0, raw.sku_image)
                        dbp.sku_images = json.dumps(sku_images[:10], ensure_ascii=False)

                    await db.commit()
                    logger.warning("Skipped corrupted legacy log line")

                    # 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?Layer 2: Topvisor 闂傚倸鍊搁崐鐑芥嚄閸洍鈧箓宕奸姀鈥冲簥闂佺懓顕崑鐔虹不閹€鏀介柣妯哄级閹兼劙鏌＄€ｂ晝鍔嶉柕鍥у楠炴鎹勯惄鎺炵秮閹顫濋鐔烘闂侀€炲苯澧紒鐘茬Ч瀹曟洟宕￠悘缁樻そ婵℃悂鍩℃担瑙勑氶梻浣瑰缁嬫垹鈧凹鍠氭竟?闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?
                    kw_report = None
                    try:
                        from app.services.topvisor_client import TopvisorClient
                        topvisor = TopvisorClient(api_key=settings.topvisor_api_key)
                        seed_ru = await topvisor.translate_cn_to_ru(raw.title_cn)
                        kw_report = await topvisor.research([seed_ru])
                        logger.info(f"[v2] Topvisor: {len(kw_report.high_volume)} HV, "
                                   f"{len(kw_report.long_tail)} LT, {len(kw_report.related)} related")
                    except Exception as e:
                        logger.warning(f"[v2] Topvisor failed: {e}")
                        from app.services.topvisor_client import KeywordReport
                        kw_report = KeywordReport(seed_keywords_ru=[raw.title_cn])

                    # 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?Layer 3: AI 闂傚倸鍊搁崐椋庣矆娓氣偓楠炲鏁撻悩鑼槷闂佸搫娲㈤崹鍦不閻樿绠归柟纰卞幘閸樻盯鏌℃担闈╄含闁哄瞼鍠栭獮宥夘敊绾拌鲸姣夐梻浣侯焾椤戝啴宕濋幋锕€钃熼柨婵嗩槸缁秹鏌涚仦璇测偓妤呭礉閹间焦鈷?闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?
                    from app.services.content_orchestrator import ContentOrchestrator
                    orch = ContentOrchestrator()
                    content_pkg = await orch.generate_all(raw, kw_report)
                    logger.info(
                        "[v2] AI content generated: title_len=%s, tags=%s",
                        len(content_pkg.get("title_ru_seo", "")), len(content_pkg.get("topic_tags", []))
                    )
                    # 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?Layer 4: 闂傚倸鍊峰ù鍥х暦閸偅鍙忛柣銏㈩焾缁€澶愭煙鏉堝墽鐣辩紒鈧径鎰厵閺夊牆澧介悾閬嶆⒒閸屻倕鐏﹂柡灞熷棛鐤€闁规儳鍟挎潏鍛存⒑缁嬫鍎愰柟鎼佺畺閸┾偓妞ゆ帊鑳堕埣銈夋煕婵犲啫鐏寸€规洘鍔欐俊鑸靛緞婵犲憛鏇㈡⒑?闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?
                    from app.services.quality_auditor import QualityAuditor
                    auditor = QualityAuditor()
                    content_pkg = auditor.precheck(content_pkg, raw.images)
                    logger.info("legacy log")
                    if content_pkg.get('_quality_issues'):
                        for issue in content_pkg['_quality_issues']:
                            logger.warning("legacy log")

                    # 闂傚倸鍊搁崐椋庣矆娓氣偓楠炲鏁撻悩鑼槷闂佸搫绋侀崢浠嬪磻閿熺姵鐓忓璺烘濞呭懘鏌?DB
                    dbp.title_ru_seo = content_pkg.get('title_ru_seo', '')
                    dbp.topic_tags = json.dumps(content_pkg.get('topic_tags', []), ensure_ascii=False)
                    dbp.rich_description = content_pkg.get('rich_description', '')
                    dbp.ozon_category_id = content_pkg.get('ozon_category_id')
                    dbp.ozon_attributes = json.dumps(content_pkg.get('ozon_attributes', {}))
                    dbp.content_rating_predicted = content_pkg.get('content_rating_predicted', 0)
                    await db.commit()
                    logger.warning("Skipped corrupted legacy log line")
                else:
                    logger.warning("Skipped corrupted legacy log line")

            except Exception as e:
                logger.info("legacy log")
                # 婵犵數濮烽弫鎼佸磻閻愬搫鍨傞柛顐ｆ礀缁犱即鏌涘┑鍕姢闁活厽鎹囬弻锝夋偄缁嬭法褰堥梺缁樻⒒閸樠囩嵁閵忊€茬箚妞ゆ牗绻傛禍褰掓煟閿濆嫮鐭欐慨濠呮缁辨帒螣閾忛€涙樊婵犵數鍋涢惇浼村礉鎼达絽鍨濋柛顐ゅ枎缁剁偟鈧厜鍋撻柍褜鍓涙竟鏇㈡寠婢规繂缍婇弫鎰板川椤栨凹鏆梻浣侯攰濞呮洟宕濆▎蹇ｅ殨妞ゆ劧绲婚崑鍛存煕閹般劍娅囬柛妯哄船閳规垿鍩ラ崱妤冧化闂佸憡顭嗛崶褍鍤戦梺鐟邦嚟閸嬬喓寮ч埀顒勬⒑闁偛鑻晶顖滅磼濡ゅ啫鏋涢柛鈹惧亾濡炪倖甯掔€氼剟鎷戦悢鍏肩厱婵炴垶鐟︾紞鎴︽煕濞嗗骏韬柣鎿冨亰瀹曞爼濡搁敂缁㈡К缂?

            cdp_used = False  # flag to prevent AI from overwriting CDP data
            # 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?CDP Chrome 闂傚倸鍊搁崐鎼佸磹閻戣姤鍊块柨鏇氶檷娴滃綊鏌涢幇鐢靛帒婵炲樊浜堕弫鍥煟閹般劍娅嗛柣蹇撳暣濮婃椽骞愭惔銏㈩槬闂佺锕ょ紞濠傤嚕閺屻儺鏁嗛柛鏇ㄥ墰閸樺崬顪冮妶鍡楀Ё缂佹彃娼￠幆灞界暆閸曨剛鍘遍梺缁橆焽椤掓煡鎳撻崸妤佺厸閻忕偛澧介‖鑲╃磼閻樺磭娲存鐐搭焽閹瑰嫮鎮伴垾鍐茬稇濠电姴鐥夐弶搴撳亾濡や焦鍙忛柡澶嬪殮濞差亶鏁囬柣鎴濇濞堛劑姊哄Ч鍥х伄妞ゎ厼鐗撻幃鐐哄垂椤愮姳绨婚梺鐟版惈缁夊墎鎷归悧鍫㈢闁割偆鍣ュ▓鏇㈡煙娓氬灝濡奸摶鏍煃瑜滈崜鐔煎箖瑜戠粻娑㈠即閻樼數鍔跺┑鐘灱閸╂牠宕濋弽顓熷亗闁绘绮悡娆愩亜閺嵮勵棞闁哥噥鍨花娲⒑閼姐倕鏋戠紒顔肩Т椤灝螣婵傝姤妞介、姗€濮€閻樼數鏆伴梻浣规偠閸庢椽宕滃璺虹；闁告洦鍋掑〒濠氭倵閿濆簼绨绘い鎺嬪灪缁绘繈濮€閿涘嫬鈪归梺瀹狀潐閸ㄥ潡骞冨▎鎴斿亾濞戞顏嗗枈瀹ュ鍊垫繛鍫濈仢閺嬫盯鏌ｉ弽褋鍋㈡鐐插暣閺佸秹宕熼妸銉ゅ闂佹寧绻傛鎼佸几濞戙垺鐓涢悗锝傛櫇缁愭棃鏌″畝瀣埌閾绘牠鏌嶈閸撶喖骞冭瀹曞崬鈻庨幋鐘靛姼闂備焦瀵уú鏍磹瑜版帗鍋?闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?
            if dbp.url_1688 and "1688.com" in dbp.url_1688:
                cdp_result = await _cdp_extract_skus(dbp.url_1688)
                if cdp_result and cdp_result.get("sku_options"):
                    cdp_used = True
                    logger.info("legacy log")
                    dbp.sku_options = json.dumps(cdp_result["sku_options"], ensure_ascii=False)
                    dbp.sku_prices = json.dumps(cdp_result["sku_prices"])
                    dbp.sku_yinliu_flags = "[]"  # 闂傚倸鍊搁崐鎼佸磹閻戣姤鍊块柨鏇氶檷娴滃綊鏌涢幇鍏哥敖闁活厽鎹囬弻娑㈩敃閿濆棛顦ㄩ梺绋款儛娴滎亪寮诲☉銏犵労闁告劗鍋撻褰掓⒑閹肩偛鈧牕煤閻旂厧钃熼柨鐔哄Т閻愬﹪鏌嶆潪鎵妽闁诲繋绶氬娲濞戞艾鈷婄紓浣哄У閹瑰洤顕ｆ繝姘伋闁归绀侀幃鎴︽⒑閸涘﹣绶遍柛鐘冲哺閸╃偛鈽夊鍡樺瘜闂侀潧鐗嗗Λ娆撴偂閵夛妇绠剧€瑰壊鍠栧顔锯偓娈垮櫘閸嬪嫰顢樻總绋跨倞闁挎棁妫勬刊浼存⒒娴ｈ棄袚闁挎碍銇勯敂璺ㄧ煓鐎殿喗鎮傞崺鈧い鎺戝€荤壕浠嬫煕鐏炲墽鎳呴柛鏂跨У娣囧﹪顢曢姀銏㈩啋閻庤娲栫紞濠傜暦婵傜鍗抽柣鎰劋閿涙姊绘担鍝ョШ婵☆偉娉曠划鍫熸媴閼叉繃绋戦～婊堝焵椤掑嫬钃熼柣鏃堫棑閺嗗鏌熷▓鍨灓闁告梹鎮傚娲川婵犲倻鍔伴梺绋款儐閹稿墽妲?
                    if cdp_result.get("weight_g"):
                        dbp.weight_g = cdp_result["weight_g"]
                    sku_data = cdp_result["sku_options"]
                    sku_prices = cdp_result["sku_prices"]
                    await db.commit()
                    logger.info("legacy log")


                        # 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?婵?api_data 闂傚倸鍊搁崐椋庣矆娴ｉ潻鑰块弶鍫氭櫅閸ㄦ繃銇勯弽顐粶缂佲偓婢舵劖鐓涢柛銈呯埣椤ｏ箑效濡ゅ懏鈷戦柟鑲╁仜閻掓椽鏌℃担鐑樼┛闂傚倸鍊搁崐鐑芥倿閿旈敮鍋撶粭娑樻噽閻瑩鏌熺€涙绠ラ柣鎺嶇矙閺屾稖顦查柛搴⑩偓顥疶_DATA / initData / context闂?闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?
            if not cdp_used and dbp.api_data and len(dbp.api_data) > 50:
                try:
                    import json as _j
                    ctx = _j.loads(dbp.api_data)
                    sku_pairs = []  # [(name, price)]

                    def _find_sku_map(obj, depth=0):
                        if depth > 6 or not isinstance(obj, dict):
                            return None
                        # Direct skuMap or skuInfoMap hit
                        if 'skuProps' in obj:
                            if 'skuMap' in obj:
                                return (obj['skuMap'], obj['skuProps'])
                            if 'skuInfoMap' in obj:
                                return (obj['skuInfoMap'], obj['skuProps'])
                        for v in obj.values():
                            r = _find_sku_map(v, depth+1)
                            if r:
                                return r
                        return None

                    # Try to find skuMap + skuProps
                    sku_data = _find_sku_map(ctx)
                    if sku_data:
                        sku_map = sku_data[0]
                        sku_props = sku_data[1]
                        names_seen = set()

                        for spec_path, info in sku_map.items():
                            # Decode spec IDs to names
                            parts = spec_path.split(';')
                            decoded = []
                            for p in parts:
                                found = p  # fallback: use raw ID
                                for prop in sku_props:
                                    for val in prop.get('value', []):
                                        if str(val.get('id', '')) == p or str(val.get('name', '')) == p:
                                            found = val.get('name', found)
                                            break
                                if found and found not in decoded:
                                    decoded.append(found)

                            name = ' - '.join(decoded) if decoded else spec_path
                            price = float(info.get('discountPrice') or info.get('salePrice') or info.get('price', 0))
                            stock = int(info.get('canBookCount', 0))

                            if name and price > 0 and name not in names_seen:
                                names_seen.add(name)
                                sku_pairs.append((name, price))

                    # Fallback: walk into initData wrapper and try skuInfoMap
                    if not sku_pairs:
                        _idata = ctx.get('initData', ctx) if isinstance(ctx, dict) else {}
                        _gdata = _idata.get('globalData', {}) if isinstance(_idata, dict) else {}
                        sm = _gdata.get('skuModel', {}) if isinstance(_gdata, dict) else {}
                        if 'skuInfoMap' in sm:
                            for k, v in sm['skuInfoMap'].items():
                                n = k.split('>')[0].strip()
                                # 婵犵數濮烽弫鎼佸磻閻愬樊鐒芥繛鍡樻尭鐟欙箓鎮楅敐搴℃灍闁哄拋浜缁樻媴閸涘﹤鏆堥柦鍐憾閺岋綁鍩℃繝鍌滀哗闂?discountPrice闂傚倸鍊搁崐鐑芥倿閿旈敮鍋撶粭娑樻噽閻瑩鏌熸潏楣冩闁搞倖鍔栭妵鍕冀椤愵澀绮堕梺娲诲幗椤ㄥ﹪寮婚悢纰辨晬闁糕€崇箰娴滈箖姊?price
                                p = float(v.get('discountPrice') or v.get('salePrice') or v.get('price', 0))
                                if n and p > 0 and n not in [x[0] for x in sku_pairs]:
                                    sku_pairs.append((n, p))

                    # Fallback: 闂傚倸鍊搁崐鐑芥嚄閸洖纾块柣銏㈩焾閻ょ偓绻涢幋娆忕仾闁稿鍊濋弻鏇熺箾瑜嶇€氼厼鈻撴导瀛樼厽閹兼番鍨婚埊鏇㈡煥濮橆厹浜滈柡鍥舵線閹查箖鏌″畝瀣埌閾伙綁鎮归崶顏勭毢缂佷胶鍏橀幃妤€鈻撻崹顔界亶婵犵數鍋涢敃顏勵嚕?skuInfoMap闂傚倸鍊搁崐鐑芥倿閿旈敮鍋撶粭娑樻噽閻瑩鏌熸潏楣冩闁稿顑夐弻娑樷槈閸楃偟浠╅梺?HTML 闂傚倸鍊搁崐椋庣矆娴ｉ潻鑰块弶鍫氭櫅閸ㄦ繃銇勯弽顐粶缂佲偓婢舵劖鐓涢柛銈呯埣椤ｏ箑效濡ゅ懏鈷戦柟鑲╁仜閸旀挳鏌涢幘鏉戝摵鐎? 婵犵數濮烽弫鎼佸磻閻愬樊鐒芥繛鍡樻尭鐟欙箓鎮楅敐搴℃灍闁哄拋浜缁樻媴閸涘﹤鏆堥柦鍐含缁辨帞鈧綆鍋呭畷宀勬煙椤栨浜炬俊鐐€曠换鎰归崒姣硷綁鎮℃惔妯绘杸闂佺粯鍔曢悺銊ョ暦閸曨垱鐓曢柍鍝勫€绘晶鐢告煏?
                    if 'skuInfoMap' in ctx:
                        logger.info(f'[CTX] Found skuInfoMap with {len(ctx["skuInfoMap"])} items')
                        for k, v in ctx['skuInfoMap'].items():
                            n = k.split('>')[0].strip() if '>' in k else k
                            # price 闂傚倸鍊搁崐椋庣矆娓氣偓楠炲鏁撻悩鍐蹭画濡炪倖鐗滈崑娑㈠垂閸岀偞鐓熼柕蹇嬪焺閻掑墽绱掗埀顒勫磼濞戞瑥寮垮┑锛勫仩椤曆勭妤ｅ啯鍊垫繛鍫濈仢閺嬫瑩鏌涘Δ浣糕枙闁靛棔绀侀埥澶婎潨閸℃ê鍏婇梺鍝勵槸閻楀嫰宕濆澶婄獥闁哄洨濮风壕浠嬫煕鐏炲墽鎳呴柛鏂跨У閵囧嫰濡搁敃鈧慨澶岀磼鏉堛劍灏い顐ｇ箖濞煎繘濡搁妷锔界槖闂傚倷鑳剁涵鍫曞礈濠靛牏鐭欓柟瀵稿Х娑撳秹鏌ㄥ┑鍡╂Ч闁绘挻绋撻埀顒€绠嶉崕閬嶅疮椤愶絼绻嗛柤鎭掑劤缁犻箖鏌涢锝囩畼闁糕晪缍侀弻?
                            price_val = v.get('discountPrice') or v.get('salePrice') or v.get('price', 0)
                            try:
                                p = float(str(price_val).replace('"', '').strip())
                            except (ValueError, TypeError):
                                p = 0
                            if n and p > 0 and n not in [x[0] for x in sku_pairs]:
                                sku_pairs.append((n, p))
                        if sku_pairs:
                            logger.info(f'[CTX] skuInfoMap extracted {len(sku_pairs)} SKUs')

                    # 婵犵數濮烽弫鍛婃叏閻戝鈧倹绂掔€ｎ亞鍔﹀銈嗗坊閸嬫捇鏌涢悢閿嬪仴闁糕斁鍋撳銈嗗坊閸嬫挾绱撳鍜冭含妤?skuInfoMap 濠电姷鏁告慨鐑藉极閹间礁纾绘繛鎴炵懃缁剁偤鏌涢妷顔煎缂佲偓閸喓绡€闂傚牊绋掗敍鏃堟煠閺夎法浠㈤柕鍡樺笒椤繈鏁愰崨顒€顥氶梺璇插椤旀牠宕抽鈧畷鎴炵節閸パ呯暫閻熸粍鏌ㄩ悾鐑芥偂鎼存ɑ鏂€闂佸壊鍋呯粙鎴炵娴煎瓨鈷掗柛灞剧懅閸斿秹鎮楃粭娑樻噽閻瑩鏌熸潏楣冩闁搞倖鍔栭妵鍕冀椤愵澀娌梺绋块缁夊綊寮诲☉銏犵婵°倐鍋撻悗姘煎墴閹灚瀵肩€涙ǚ鎷洪梺鍛婄箓鐎氼厼顔忓┑瀣厱閻庯綆鍋嗛埥澶嬨亜閺囨ê鍔︽鐐搭焽閹肩偓鎷呴崫銉ㄩ梺璇″枓閺呮盯鎮鹃悜钘夌倞鐟滄粌顭囬悜鑺モ拻濞达絽鎲￠幆鍫ユ煟椤掆偓閵堢鐣烽悧鍫熷劅闁靛鍎抽崢娲⒑閸濆嫬鏆欓柣妤€妫濆畷锟犳惞椤愮姳绨婚棅顐㈡处閹稿藟閻樼偨浜滈柨鏃囶潐濞呭﹪鏌熼绛嬫疁闁诡喚鍏橀幃褔宕煎┑鍥ㄧ暭闂佽崵鍠愮划宥咁熆濮椻偓瀹曨垶顢曢敂鑺ユ珖闂侀潧绻堥崐銈夊极閸岀偞鐓曟繛鎴濆船閻忔瑩鏌＄€ｎ偆澧紒缁樼箞閹粙妫冨ù韬插灪缁绘稓鎷犺閻ｈ鲸銇勯埡浣靛仮濠碘剝鎮傞崺锟犲磼濠婂啫绠?_find_sku_map 婵犵數濮烽弫鎼佸磻閻愬搫鍨傞柛顐ｆ礀缁犲綊鏌嶉崫鍕櫣闁稿被鍔岄埞鎴﹀磼濞戞瑧绉抽梺鎼炲労閸撴瑩鎮″☉銏＄厱婵炴垵宕弸娑樏归悩顐ｆ珚婵﹨娅ｉ崠鏍即閻曚焦缍夐梻浣告啞閿氬褏鏅崚?

                    if sku_pairs:
                        names = [s[0] for s in sku_pairs]
                        prices = [s[1] for s in sku_pairs]
                        logger.info(f'[CTX] extracted {len(sku_pairs)} SKUs from api_data')
                        dbp.sku_options = _j.dumps(names, ensure_ascii=False)
                        dbp.sku_prices = _j.dumps(prices)
                        dbp.sku_yinliu_flags = "[]"  # 闂傚倸鍊搁崐鎼佸磹閻戣姤鍊块柨鏇氶檷娴滃綊鏌涢幇鍏哥敖闁活厽鎹囬弻娑㈩敃閿濆棛顦ㄩ梺绋款儛娴滎亪寮诲☉銏犵労闁告劗鍋撻褰掓⒑閹肩偛鈧牕煤閻旂厧钃熼柨鐔哄Т閻愬﹪鏌嶆潪鎵妽闁诲繋绶氬娲濞戞艾鈷婄紓浣哄У閹瑰洤顕ｆ繝姘伋闁归绀侀幃鎴︽⒑閸涘﹣绶遍柛鐘冲哺閸╃偛鈽夊鍡樺瘜闂侀潧鐗嗗Λ娆撴偂閵夛妇绠剧€瑰壊鍠栧顔锯偓娈垮櫘閸嬪嫰顢樻總绋跨倞闁挎棁妫勬刊浼存⒒娴ｈ棄袚闁挎碍銇勯敂璺ㄧ煓鐎殿喗鎮傞崺鈧い鎺戝€荤壕浠嬫煕鐏炲墽鎳呴柛鏂跨У娣囧﹪顢曢姀銏㈩啋閻庤娲栫紞濠傜暦婵傜鍗抽柣鎰劋閿涙姊绘担鍝ョШ婵☆偉娉曠划鍫熸媴閼叉繃绋戦～婊堝焵椤掑嫬钃熼柣鏃堫棑閺嗗鏌熷▓鍨灓闁告梹鎮傚娲川婵犲倻鍔伴梺绋款儐閹稿墽妲? # 闂傚倸鍊搁崐鎼佸磹閻戣姤鍊块柨鏇氶檷娴滃綊鏌涢幇鍏哥敖闁活厽鎹囬弻娑㈩敃閿濆棛顦ㄩ梺绋款儛娴滎亪寮诲☉銏犵労闁告劗鍋撻褰掓⒑閹肩偛鈧牕煤閻旂厧钃熼柨鐔哄Т閻愬﹪鏌嶆潪鎵妽闁诲繋绶氬娲濞戞艾鈷婄紓浣哄У閹瑰洤顕ｆ繝姘伋闁归绀侀幃鎴︽⒑閸涘﹣绶遍柛鐘冲哺閸╃偛鈽夊鍡樺瘜?
                        sku_data = names
                        await db.commit()
                        logger.info(f'[CTX] DB updated: {len(sku_pairs)} SKUs')
                except Exception as e:
                    logger.warning(f'[CTX] parse failed: {e}')

            # 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?AI FULL ANALYSIS: HTML + images (highest priority) 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾? 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?AI FULL ANALYSIS: HTML + images (highest priority) 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?
            if dbp.page_html or (dbp.all_images and dbp.all_images != "[]"):
                try:
                    from app.services.ai_comprehensive import comprehensive_analysis, merge_comprehensive_result
                    import json as _json
                    img_list = _json.loads(dbp.all_images) if dbp.all_images and dbp.all_images != "[]" else []
                    if img_list or (dbp.page_html and len(dbp.page_html) > 100):
                        ai_full = await comprehensive_analysis(
                            html_snippet=dbp.page_html or "",
                            image_urls=img_list,
                            page_url=dbp.url_1688 or ""
                        )
                        if ai_full and "error" not in ai_full and ai_full.get("sku_list"):
                            logger.info(f"[AI-FULL] product {product_id}: {len(ai_full.get('sku_list', []))} SKUs")
                            merged = merge_comprehensive_result(
                                {"sku_options": sku_data, "sku_prices": sku_prices,
                                 "weight_g": dbp.weight_g or 0, "name": dbp.name, "category": dbp.category or ""},
                                ai_full
                            )
                            if merged.get("sku_options"):
                                sku_data = merged["sku_options"]
                                sku_prices = merged.get("sku_prices", sku_prices)
                                dbp.sku_options = json.dumps(sku_data, ensure_ascii=False)
                                dbp.sku_prices = json.dumps(sku_prices)
                                dbp.sku_yinliu_flags = "[]"  # 闂傚倸鍊搁崐鎼佸磹閻戣姤鍊块柨鏇氶檷娴滃綊鏌涢幇鍏哥敖闁活厽鎹囬弻娑㈩敃閿濆棛顦ㄩ梺绋款儛娴滎亪寮诲☉銏犵労闁告劗鍋撻褰掓⒑閹肩偛鈧牕煤閻旂厧钃熼柨鐔哄Т閻愬﹪鏌嶆潪鎵妽闁诲繋绶氬娲濞戞艾鈷婄紓浣哄У閹瑰洤顕ｆ繝姘伋闁归绀侀幃鎴︽⒑閸涘﹣绶遍柛鐘冲哺閸╃偛鈽夊鍡樺瘜闂侀潧鐗嗗Λ娆撴偂閵夛妇绠剧€瑰壊鍠栧顔锯偓娈垮櫘閸嬪嫰顢樻總绋跨倞闁挎棁妫勬刊浼存⒒娴ｈ棄袚闁挎碍銇勯敂璺ㄧ煓鐎殿喗鎮傞崺鈧い鎺戝€荤壕浠嬫煕鐏炲墽鎳呴柛鏂跨У娣囧﹪顢曢姀銏㈩啋閻庤娲栫紞濠傜暦婵傜鍗抽柣鎰劋閿涙姊绘担鍝ョШ婵☆偉娉曠划鍫熸媴閼叉繃绋戦～婊堝焵椤掑嫬钃熼柣鏃堫棑閺嗗鏌熷▓鍨灓闁告梹鎮傚娲川婵犲倻鍔伴梺绋款儐閹稿墽妲?
                                if merged.get("weight_g"):
                                    dbp.weight_g = merged["weight_g"]
                                await db.commit()
                                logger.info(f"[AI-FULL] updated: {len(sku_data)} SKUs, weight={dbp.weight_g}g")
                except Exception as e:
                    logger.warning(f"[AI-FULL] failed: {e}")

            # 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?AI PAGE ANALYSIS 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?
            if dbp.page_html and len(dbp.page_html) > 100:
                try:
                    from app.services.ai_page_analyzer import analyze_page_html, merge_ai_result
                    ai_page_result = await analyze_page_html(
                        html_snippet=dbp.page_html,
                        page_url=dbp.url_1688 or ""
                    )
                    if ai_page_result and "error" not in ai_page_result and ai_page_result.get("sku_list"):
                        logger.info("legacy log")
                        merged = merge_ai_result(
                            {"sku_options": sku_data, "sku_prices": sku_prices, "weight_g": dbp.weight_g or 0, "name": dbp.name, "category": dbp.category or ""},
                            ai_page_result
                        )
                        if merged.get("sku_options"):
                            sku_data = merged["sku_options"]
                            sku_prices = merged.get("sku_prices", sku_prices)
                            dbp.sku_options = json.dumps(sku_data, ensure_ascii=False)
                            dbp.sku_prices = json.dumps(sku_prices)
                            dbp.sku_yinliu_flags = "[]"  # 闂傚倸鍊搁崐鎼佸磹閻戣姤鍊块柨鏇氶檷娴滃綊鏌涢幇鍏哥敖闁活厽鎹囬弻娑㈩敃閿濆棛顦ㄩ梺绋款儛娴滎亪寮诲☉銏犵労闁告劗鍋撻褰掓⒑閹肩偛鈧牕煤閻旂厧钃熼柨鐔哄Т閻愬﹪鏌嶆潪鎵妽闁诲繋绶氬娲濞戞艾鈷婄紓浣哄У閹瑰洤顕ｆ繝姘伋闁归绀侀幃鎴︽⒑閸涘﹣绶遍柛鐘冲哺閸╃偛鈽夊鍡樺瘜闂侀潧鐗嗗Λ娆撴偂閵夛妇绠剧€瑰壊鍠栧顔锯偓娈垮櫘閸嬪嫰顢樻總绋跨倞闁挎棁妫勬刊浼存⒒娴ｈ棄袚闁挎碍銇勯敂璺ㄧ煓鐎殿喗鎮傞崺鈧い鎺戝€荤壕浠嬫煕鐏炲墽鎳呴柛鏂跨У娣囧﹪顢曢姀銏㈩啋閻庤娲栫紞濠傜暦婵傜鍗抽柣鎰劋閿涙姊绘担鍝ョШ婵☆偉娉曠划鍫熸媴閼叉繃绋戦～婊堝焵椤掑嫬钃熼柣鏃堫棑閺嗗鏌熷▓鍨灓闁告梹鎮傚娲川婵犲倻鍔伴梺绋款儐閹稿墽妲?
                            if merged.get("weight_g"):
                                dbp.weight_g = merged["weight_g"]
                            await db.commit()
                            logger.info("legacy log")
                except Exception as e:
                    logger.warning("legacy log")

            # 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?AI 闂傚倸鍊搁崐椋庣矆娓氣偓楠炴顭ㄩ崼婵堢崶闁硅偐琛ラ崹鎯р槈濡粍妫冨畷銊╊敇閻欌偓閸熷洭鏌ｉ悢鍝ョ煁闁哄被鍔戦幃鎯х暋闁附鍍甸柣鐘叉惈閹碱偊鎳撻崹顔规斀闁宠棄妫楅悘鐘绘煟閵娧冨幋鐎规洘鍨块獮妯尖偓闈涘濞村嫰鏌ｆ惔顖滅У闁稿鎳庨埢宥夊冀瑜夐弨鑺ャ亜閺冣偓閺嬬粯绗熷☉銏＄厱婵せ鍋撶紒鐘崇墵閵嗕線寮崼婵嗙獩婵犵數濮寸€氼噣顢欓弴銏♀拺闁告稑锕﹂幊鍐┿亜閿旇寮柛鈹惧亾濡炪倖甯婇梽宥夊焵椤掍焦鎳愰梻鍌氬€搁崐椋庢濮橆剦鐒界憸宥堢亱闂佸搫鍊归娆忋€掓繝姘厵闁绘垶锕╁▓鏃傜磼閻橀潧浠遍柡灞炬礃缁绘盯宕归鐓幮ゆ繝鐢靛仱濡潡宕￠幎钘夎摕闁靛鍎弨浠嬫煕閳锯偓閺呮粎鐟у┑鐘垫暩閸嬫盯骞婂畝鍕瀭闁芥ê顦藉鏍ㄧ箾瀹割喕绨荤紒鐘垫暬閺岀喖鎮滃Ο鐑╂嫽闂佹眹鍊曠€氭澘顫忓ú顏呯劵闁绘劘灏€氫即鏌涘Ο鐑樻喐缂佽鲸甯￠崺鈧い鎺嶇劍婵挳鏌ц箛鏇熷殌鐎规洏鍎靛娲礈閹绘帊绨煎┑鐐插级閻楃娀鐛幋鐘冲磯濞达絾娲樺Λ鍐极閸愨晜濯撮柛锔诲幑閳ь剙锕︾槐鎾存媴閸濆嫅锝夋煟濡や緡娈橀柟?闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾?
            try:
                from app.services.ai_product_analyzer import analyze_product
                ai_data = {
                    "name": dbp.name,
                    "category": dbp.category or "",
                    "sku_options": sku_data,
                    "sku_prices": sku_prices,
                    "weight_g": dbp.weight_g or 0,
                    "description": dbp.description or "",
                    "url_1688": dbp.url_1688 or "",
                }
                refined = await analyze_product(ai_data)
                if refined != ai_data:
                    logger.info("legacy log")
                    # 闂傚倸鍊搁崐椋庣矆娓氣偓楠炲鏁撻悩鑼槷闂佸搫绋侀崢浠嬪磻閿熺姵鐓忓璺虹墕閸擃厽绻涘顔荤盎闁告劏鍋撻梻渚€娼ч…鍫ュ磿濞差亜鍚归柕鍫濇噳閺€浠嬫煃閽樺顥滈柣蹇曞█閺岀喓鍠婇崡鐐板枈濡炪們鍨烘穱娲囪ぐ鎺撶厸閻忕偛澧介埥澶嬨亜椤愶絿绠炴い銏☆殕閹峰懘鎮锋导瀛橈紬婵犵數濮烽弫鎼佸磻濞戙垺鍋嬪┑鐘叉搐閸ㄥ倿鏌涢…鎴濇珮闁搞倖娲橀妵鍕箛閸洘顎嶉梺绋款儏椤戝寮诲☉銏╂晝闁挎繂娲ㄩ悾濂告⒑闂堟稓澧崇紒鐘虫尭椤?DB
                    dbp.sku_options = json.dumps(refined.get("sku_options", sku_data), ensure_ascii=False)
                    dbp.sku_yinliu_flags = "[]"  # 闂傚倸鍊搁崐鎼佸磹閻戣姤鍊块柨鏇氶檷娴滃綊鏌涢幇鍏哥敖闁活厽鎹囬弻娑㈩敃閿濆棛顦ㄩ梺绋款儛娴滎亪寮诲☉銏犵労闁告劗鍋撻褰掓⒑閹肩偛鈧牕煤閻旂厧钃熼柨鐔哄Т閻愬﹪鏌嶆潪鎵妽闁诲繋绶氬娲濞戞艾鈷婄紓浣哄У閹瑰洤顕ｆ繝姘伋闁归绀侀幃鎴︽⒑閸涘﹣绶遍柛鐘冲哺閸╃偛鈽夊鍡樺瘜闂侀潧鐗嗗Λ娆撴偂閵夛妇绠剧€瑰壊鍠栧顔锯偓娈垮櫘閸嬪嫰顢樻總绋跨倞闁挎棁妫勬刊浼存⒒娴ｈ棄袚闁挎碍銇勯敂璺ㄧ煓鐎殿喗鎮傞崺鈧い鎺戝€荤壕浠嬫煕鐏炲墽鎳呴柛鏂跨У娣囧﹪顢曢姀銏㈩啋閻庤娲栫紞濠傜暦婵傜鍗抽柣鎰劋閿涙姊绘担鍝ョШ婵☆偉娉曠划鍫熸媴閼叉繃绋戦～婊堝焵椤掑嫬钃熼柣鏃堫棑閺嗗鏌熷▓鍨灓闁告梹鎮傚娲川婵犲倻鍔伴梺绋款儐閹稿墽妲?
                    if refined.get("sku_prices"):
                        dbp.sku_prices = json.dumps(refined.get("sku_prices"))
                    if refined.get("weight_g") and 50 < refined["weight_g"] < 50000:
                        dbp.weight_g = refined["weight_g"]
                    if refined.get("name"):
                        dbp.name = refined["name"]
                    await db.commit()
                    # 闂傚倸鍊搁崐鎼佸磹閻戣姤鍊块柨鏇氶檷娴滃綊鏌涢幇鍏哥敖闁活厽鎹囬弻锝夊閵忊晝鍔搁梺钘夊暟閸犲酣鍩為幋锔藉亹闁告瑥顦伴幃娆撴⒑閸涘﹤鐏╁┑鐐╁亾闂佸搫鏈惄顖氼嚕閹绢喖惟闁靛鍊楅弫鏍磽?product_req
                    sku_data = refined.get("sku_options", sku_data)
                    sku_prices = refined.get("sku_prices", sku_prices)
                    product_req = ManualCollectRequest(
                        id=dbp.id, name=dbp.name, category=dbp.category or '',
                        keyword_ru=dbp.keyword_ru or '',
                        price_cny=selected_price or dbp.price_cny,
                        price_range={"min": dbp.price_range_min or 0, "max": dbp.price_range_max or 0},
                        weight_g=dbp.weight_g or 0,
                        sell_price_rub=dbp.sell_price_rub or 0,
                        supplier=dbp.supplier or '',
                        url_1688=dbp.url_1688 or '',
                        main_image=dbp.main_image or '',
                        images=json.loads(dbp.images) if dbp.images else [],
                        sku_options=sku_data,
                        sku_prices=sku_prices,
                        sku_selected_index=selected_idx,
                        description=(dbp.description or '')[:5000],
                        sales_count=dbp.sales_count or 0,
                    )
            except Exception as e:
                logger.warning("legacy log")

        # 闂傚倸鍊风粈渚€骞栭位鍥敃閿曗偓閻ょ偓绻濇繝鍌滃缂佲偓婢跺鍙忔俊鐐额嚙娴滈箖姊?pipeline闂傚倸鍊搁崐鐑芥倿閿旈敮鍋撶粭娑樻噽閻瑩鏌熸潏楣冩闁稿顑夐弻娑樷槈閸楃偞鐏撶紓浣哄█缁犳牠寮诲☉銏犖ㄦい鏃傚帶椤亪姊虹粙娆惧剭闁告梹鍨垮濠氬即閻旇櫣顔曢悷婊冪Ч瀹曟澘顫濋鐙€娴勯梺鍛婃寙閸涱垽绱冲┑鐐舵彧缂嶁偓妞ゎ偄顦甸幃锟犲Ψ閿旇桨绨婚梺鐟扮摠缁诲啴骞栭幇鐗堢厓?DB session闂?
        pipeline_req = RunPipelineRequest(product=product_req, run_content=False)
        pipeline_result = await run_manual_pipeline(pipeline_req)

        # 闂傚倸鍊搁崐椋庣矆娓氣偓楠炲鏁撻悩鑼槷闂佸搫绋侀崢浠嬪磻閿熺姵鐓忓璺虹墕閸擃厽绻涘顔荤盎闁告劏鍋撴俊鐐€栭崝鎴﹀磹濡ゅ懏鏅繝濠傜墛閳锋垿鎮峰▎蹇擃仼闁告柣鍊栭妵鍕即閵娿儱绠虹紓?
        async with async_session() as db:
            result = await db.execute(
                select(CollectedProduct).where(CollectedProduct.id == product_id)
            )
            dbp = result.scalar_one_or_none()
            if dbp:
                dbp.pipeline_status = PipelineStatus.COMPLETED
                dbp.pipeline_result = json.dumps(pipeline_result, ensure_ascii=False, default=str)
                verdict = pipeline_result.get("pricing", {}).get("verdict", Verdict.UNKNOWN)
                dbp.verdict = verdict if verdict in Verdict.ALL else Verdict.UNKNOWN
                await db.commit()
                logger.info("legacy log")

    except Exception as e:
        logger.info("legacy log")
        try:
            async with async_session() as db:
                result = await db.execute(select(CollectedProduct).where(CollectedProduct.id == product_id))
                dbp = result.scalar_one_or_none()
                if dbp:
                    dbp.pipeline_status = PipelineStatus.FAILED
                    await db.commit()
        except Exception:
            pass


# 闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾鐎涙鐭掔紒鐘崇墪椤繐煤椤忓嫮顦ㄩ梺鍦帛鐢帗娼忛崨瀛樷拺?CDP Chrome 闂傚倸鍊搁崐鎼佸磹閻戣姤鍊块柨鏇氶檷娴滃綊鏌涢幇鐢靛帒婵炲樊浜堕弫鍥煟閹般劍娅嗛柣?闂傚倸鍊搁崐椋庣矆娓氣偓瀹曨垶宕稿Δ鈧崒銊︾節婵犲倻澧曠痪鎯ь煼閺岀喖宕滆鐢盯鏌ｉ幘鍐叉殻闁哄本绋栫粻娑㈠箼閸愨敩锔界箾鐎涙鐭掔紒鐘崇墪椤繐煤椤忓嫮顦ㄩ梺鍦帛鐢帗娼忛崨瀛樷拺?

async def _cdp_extract_product(url_1688: str) -> Optional[Dict]:
    """Docstring."""
    import websockets
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            tabs = (await c.get("http://localhost:9222/json")).json()
        tab = [t for t in tabs if t.get("type") == "page"][0]
        ws_url = tab["webSocketDebuggerUrl"]

        async with websockets.connect(ws_url, max_size=50_000_000) as ws:
            # Navigate
            await ws.send(json.dumps({"id":1,"method":"Page.navigate","params":{"url":url_1688}}))
            await asyncio.sleep(0.5)
            try: await asyncio.wait_for(ws.recv(), timeout=3)
            except: pass

        # Wait for rendering
        await asyncio.sleep(8)

        # Get HTML
        tabs2 = (await httpx.AsyncClient().get("http://localhost:9222/json")).json()
        tab2 = None
        for t in tabs2:
            if t.get("type") == "page" and ("1688" in t.get("url","") or "offer" in t.get("url","")):
                tab2 = t; break
        if not tab2: return None

        async with websockets.connect(tab2["webSocketDebuggerUrl"], max_size=50_000_000) as ws:
            await ws.send(json.dumps({"id":1,"method":"Runtime.evaluate","params":{"expression":"document.documentElement.outerHTML","returnByValue":True}}))
            html = ""
            for _ in range(20):
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                if msg.get("id") == 1:
                    html = msg.get("result",{}).get("result",{}).get("value","")
                    break

        # Removed corrupted legacy text line
            logger.warning(f"[CDP] CAPTCHA page for {url_1688}")
            return None

        # Send to AI
        from app.services.ai_comprehensive import comprehensive_analysis
        ai_result = await comprehensive_analysis(html_snippet=html[:50000], page_url=url_1688)
        return ai_result

    except Exception as e:
        logger.warning(f"[CDP] extraction failed: {e}")
        return None

async def _cdp_extract_skus(url_1688: str) -> Optional[Dict]:
    """Docstring."""
    import logging, websockets
    _log = logging.getLogger("collection.cdp")
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            tabs = (await c.get("http://localhost:9222/json")).json()
        tab = [t for t in tabs if t.get("type") == "page"][0]

        async with websockets.connect(tab["webSocketDebuggerUrl"], max_size=50_000_000) as ws:
            def s(m): return ws.send(json.dumps(m))

            # Navigate
            await s({"id":1,"method":"Page.navigate","params":{"url":url_1688}})
            try: await asyncio.wait_for(ws.recv(), timeout=3)
            except: pass

            # Poll for window.context (200ms x 50 = 10s)
            ready = False
            for w in range(50):
                await asyncio.sleep(0.2)
                await s({"id":2,"method":"Runtime.evaluate","params":{"expression":"!!(window.context&&window.context.result&&window.context.result.data)","returnByValue":True}})
                for _ in range(5):
                    try:
                        m = json.loads(await asyncio.wait_for(ws.recv(), timeout=1))
                        if m.get("id") == 2 and m.get("result",{}).get("result",{}).get("value"):
                            ready = True; break
                    except: break
                if ready:
                    _log.info(f"[CDP] context ready after {(w+1)*200}ms"); break

            if not ready:
                _log.warning("[CDP] context timeout"); return None

            # Extract - build JS dynamically to avoid Python indent issues
            ext_js = open(r"D:\ozon\ozon-platform\data\cdp_extract.js").read() if __import__('os').path.exists(r"D:\ozon\ozon-platform\data\cdp_extract.js") else None
            if not ext_js:
                ext_js = r"(function(){var r={skus:[]};try{var ctx=window.context.result.data;var pm=ctx.mainPrice&&ctx.mainPrice.fields&&ctx.mainPrice.fields.finalPriceModel;var twp=pm&&pm.tradeWithoutPromotion;if(twp&&twp.skuMapOriginal){r.price=parseFloat((String(twp.skuMapOriginal[0].price||'0').match(/\d+\.?\d*/)||['0'])[0]);for(var i=0;i<twp.skuMapOriginal.length;i++){var sk=twp.skuMapOriginal[i];var n=(sk.specAttrs||'').split('>')[0].trim();var p=parseFloat((String(sk.discountPrice||sk.price||'0').match(/\d+\.?\d*/)||['0'])[0]);if(n&&p>0)r.skus.push({name:n,price:p})}}}catch(e){r.error=e.message}return JSON.stringify(r)})()"

            await s({"id":3,"method":"Runtime.evaluate","params":{"expression":ext_js,"returnByValue":True}})
            for _ in range(10):
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                if msg.get("id") == 3:
                    data = json.loads(msg.get("result",{}).get("result",{}).get("value","{}"))
                    skus = data.get("skus",[])
                    if skus:
                        seen = set()
                        deduped = []
                        for s in skus:
                            n = s.get("prop",s.get("name",""))
                            if n and n not in seen:
                                seen.add(n); deduped.append(s)
                        _log.info(f"[CDP] {len(deduped)} SKUs from {data.get('_skuDebug','no debug')}")
                        return {
                            "sku_options": [s.get("prop",s.get("name","")) for s in deduped],
                            "sku_prices": [s.get("price",0) for s in deduped],
                            "sku_images": [s.get("img","") for s in deduped],
                            "price_cny": data.get("price",0),
                            "title_1688": data.get("title",""),
                            "offer_id": data.get("offerId",""),
                            "weight_g": data.get("weightG",0),
                            "freight": data.get("freight",0),
                            "specs": data.get("specs",[]),
                            "images": data.get("images",[]),
                            "dimensions": data.get("packInfo",{}),
                        }
                    return None
    except Exception as e:
        _log.warning(f"[CDP] failed: {e}")
        return None


@router.post("/import")
async def import_product(req: ImportProductRequest, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    """Docstring."""
    try:
        # 婵犵數濮烽弫鍛婃叏閻戝鈧倹绂掔€ｎ亞鍔﹀銈嗗坊閸嬫捇鏌涢悢閿嬪仴闁糕斁鍋撳銈嗗坊閸嬫挾绱撳鍜冭含妤犵偛鍟灒閻犲洩灏欑粣鐐寸節閻㈤潧浠ч柛瀣崌閹繝濮€閵堝棌鎷洪梺缁樺姌濡嫰宕濋妷鈺傚€堕煫鍥ㄦ⒒閹冲洭鏌熼鐣屾噭缂佽桨绮欓妴鈧柟渚垮€濆濠氬磼濞嗘垵濡介柣搴ｇ懗閸涱垳鐓撻梺纭呮彧闂勫嫰宕曢弬搴撴斀闁稿本绮犻悞楣冩煛鐎ｂ晝绐旈柡灞炬礋瀹曠厧鈹戦崶鑸碉骏闂備礁纾划顖毼涢崘顔肩畺鐟滅増甯掗悙濠勬喐瀹ュ洨妫憸搴ｆ崲濞戙垹宸濇い鎾跺Х閸旑垶姊洪崫鍕拱缂佸鍨块崺鐐哄箣閿曗偓瀹告繃銇勯弽鐢电ɑ鐞氾箓姊婚崒娆愮グ妞ゆ洘鐗犲畷鏉课旈埀顒傚弲濠殿喗銇涢崑鎾搭殽閻愯尙绠荤€规洏鍔戦、妯款槾闁告瑥妫濆娲焻閻愯尪瀚板褌鍗抽弻鐔风暋閹殿喚楔闂佽鍠撻崹浠嬪箖閳╁啯鍎熼柕鍫濇噽閸樻潙鈹戦敍鍕杭闁稿﹥鐗犻幃褍螖閸涱喖浠悷婊勬閵嗕線寮崼鐔峰壆闂佹剚鍋呴妶?
        sku_names = req.sku_options if req.sku_options else [req.name[:50]]
        sku_prices = req.sku_prices if req.sku_prices else [req.price_cny]

        product = CollectedProduct(
            name=req.name,
            category=req.category,
            keyword_ru="",
            price_cny=req.price_cny,
            weight_g=req.weight_g,
            supplier=req.supplier,
            url_1688=req.url_1688,
            main_image=req.main_image,
            images=json.dumps(req.images, ensure_ascii=False),
            description=req.description,
            sales_count=req.sales_count,
            sku_options=json.dumps(sku_names, ensure_ascii=False),
            sku_prices=json.dumps(sku_prices),
            sku_selected_index=0,
            review_count=0,
            pipeline_status=PipelineStatus.PENDING,
            verdict=Verdict.UNKNOWN,
        )
        db.add(product)
        await db.commit()
        await db.refresh(product)

        # 婵犵數濮烽弫鎼佸磻閻愬搫鍨傞柛顐ｆ礀缁犱即鏌涘┑鍕姢闁活厽鎹囬弻锝夊箣閿濆棭妫勯梺鍛婁亢椤鎹㈠┑鍥╃瘈闁稿本绮岄。铏圭磽娴ｆ彃浜炬繝銏ｅ煐閸旀牠鎮¤箛鎾斀闁绘劘灏欐禒銏犫攽闄囧▔鏇犳閹烘鍋愭い鏃傚帶婵箓姊虹拠鈥虫灕婵炲鐩崺銉﹀緞婵炪垻鍠撶槐鎺懳熺拠宸紗缂傚倸鍊搁崐宄邦渻閹烘梹顐介柕鍫濇川娑撳秹鏌熸潏鎹愵吅缂傚秵鐗楃换婵嬫濞戞艾顣甸梺绋款儐閹瑰洭骞冮挊澶嗘灁閻犳亽鍔屾慨鍏肩節?
        # background_tasks.add_task(auto_run_pipeline, product.id)

        return {
            "success": True,
            "message": "Product imported. Run the pipeline manually.",
            "product_id": product.id,
            "product_name": product.name,
        }
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")
