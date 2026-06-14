# -*- coding: utf-8 -*-
"""Build AI/OCR-ready fact extraction packets from collected 1688 evidence."""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.build_semiauto_collection_fact_gap_report import build_semiauto_collection_fact_gap_report


DEFAULT_DB_PATH = PROJECT_ROOT / "data/ozon.db"
DEFAULT_REPORT_DIR = PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609"
DEFAULT_GAP_REPORT_PATH = DEFAULT_REPORT_DIR / "semiauto_collection_fact_gap_report.json"
DEFAULT_OUTPUT_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_extraction_packets.json"
TARGET_REPAIR_PATHS = {
    "source_fact_extraction",
    "source_extraction_then_ocr_dimension_repair",
    "ocr_or_manual_dimension_repair",
}
DIMENSION_FIELDS = {"length_cm", "width_cm", "height_cm"}
CAPACITY_TERM_PATTERN = re.compile(r"\b\d+(?:[\.,]\d+)?\s*(?:ml|мл|l|л)\b", re.IGNORECASE)
SAFETY_FLAGS = {
    "read_only": True,
    "local_db_write_performed": False,
    "ai_api_called": False,
    "ocr_api_called": False,
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "account_write_performed": False,
    "final_upload_performed": False,
    "api_key_or_cookie_read": False,
    "seller_backend_browsed": False,
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def _parse_json(value: Any, fallback: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if not isinstance(value, str) or not value.strip():
        return fallback
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback


def _parse_json_list(value: Any) -> list[Any]:
    parsed = _parse_json(value, [])
    return parsed if isinstance(parsed, list) else []


def _excerpt(value: Any, limit: int = 6000) -> str:
    if value is None:
        return ""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _dedupe_strings(values: list[Any]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if not isinstance(value, str) or not value.strip():
            continue
        normalized = value.strip()
        if normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
    return result


def _normalize_image_url(value: Any) -> str:
    if isinstance(value, str):
        url = value.strip()
        if url.startswith("//"):
            url = f"https:{url}"
        if url.endswith("_.webp"):
            url = url[: -len("_.webp")]
        elif url.endswith(".webp"):
            url = url[: -len(".webp")]
        return url
    if isinstance(value, dict):
        for key in ("url", "src", "image_url"):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.strip():
                return _normalize_image_url(candidate)
    return ""


def _is_low_value_image_url(url: str) -> bool:
    lowered = url.lower().strip()
    if not lowered:
        return True
    if lowered.endswith(".svg"):
        return True
    if "-0-tbvideo" in lowered or "/cms/upload/" in lowered:
        return True
    if re.search(r"[-_]tps-\d{1,3}-\d{1,3}\.", lowered):
        return True
    if re.search(r"/tfs/.*-\d{1,3}-\d{1,3}\.", lowered):
        return True
    if re.search(r"[_\.](?:search|summ|sum)\.", lowered):
        return True
    if re.search(r"\.(?:220x220|250x250|310x310)\.", lowered):
        return True
    if re.search(r"_\d{2,3}x\d{2,3}\.", lowered):
        return True
    return False


def _image_owner_ids(url: str) -> set[str]:
    if not url:
        return set()
    return set(re.findall(r"!!(\d{8,})", str(url)))


def _same_product_image_owner(url: str, trusted_owner_ids: set[str]) -> bool:
    if not trusted_owner_ids:
        return True
    owner_ids = _image_owner_ids(url)
    if not owner_ids:
        return True
    return bool(owner_ids & trusted_owner_ids)


def _dedupe_image_items(values: list[Any]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        url = _normalize_image_url(value)
        if not url or _is_low_value_image_url(url) or url in seen:
            continue
        seen.add(url)
        result.append(url)
    return result


def _image_role(item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    role = str(item.get("source_role") or item.get("role") or "").strip().lower()
    if role in {"main_image", "main", "gallery", "gallery_image", "sku", "sku_image"}:
        return role
    if role in {"detail", "detail_image", "description", "description_image"}:
        return "detail_image"
    if role in {"detail_evidence", "detail_evidence_image", "detail_evidence_packet"}:
        return "detail_evidence_image"
    if role in {"selling_point", "selling_point_image", "feature", "feature_image"}:
        return "selling_point_image"
    return role


def _image_context(item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    parts = [
        item.get("dom_context"),
        item.get("container_class"),
        item.get("container_id"),
        item.get("alt"),
        item.get("image_role_reason"),
        item.get("selection_reason"),
    ]
    return " ".join(str(part).lower() for part in parts if part)


def _image_aspect_ratio(item: Any) -> float:
    if not isinstance(item, dict):
        return 0.0
    width = item.get("natural_width") or item.get("width")
    height = item.get("natural_height") or item.get("height")
    try:
        width_f = float(width)
        height_f = float(height)
    except (TypeError, ValueError):
        return 0.0
    if width_f <= 0:
        return 0.0
    return height_f / width_f


def _classify_image_item(
    item: Any,
    *,
    source_field: str,
    main_image: str,
    gallery_urls: set[str],
    trusted_owner_ids: set[str],
) -> str:
    url = _normalize_image_url(item)
    role = _image_role(item)
    context = _image_context(item)
    aspect_ratio = _image_aspect_ratio(item)
    if not url:
        return "unknown_images"
    if _is_low_value_image_url(url):
        return "unknown_images"
    if url == main_image or role in {"main_image", "main"}:
        return "main_images"
    if role in {"gallery", "gallery_image"}:
        return "gallery_images"
    if role in {"sku", "sku_image"}:
        return "sku_images"
    if role == "detail_image":
        if not _same_product_image_owner(url, trusted_owner_ids):
            return "unknown_images"
        return "detail_images"
    if role == "detail_evidence_image":
        if not _same_product_image_owner(url, trusted_owner_ids):
            return "unknown_images"
        return "detail_evidence_images"
    if role == "selling_point_image":
        return "selling_point_images"
    if any(token in context for token in ("selling", "feature", "卖点", "主卖点", "highlight")):
        return "selling_point_images"
    has_detail_source = any(
        token in context
        for token in (
            "1688_detail_source",
            "detail_container_html_url",
            "offer-detail",
            "detail-desc",
            "description",
            "rich-text",
            "详情",
        )
    )
    has_spec_signal = any(
        token in context
        for token in ("规格", "参数", "尺寸", "重量", "净重", "毛重", "spec", "parameter", "package")
    )
    has_gallery_signal = any(token in context for token in ("gallery", "preview", "magnifier", "carousel", "main-image", "主图"))
    if has_detail_source and not has_gallery_signal:
        if not _same_product_image_owner(url, trusted_owner_ids):
            return "unknown_images"
        return "detail_images"
    if aspect_ratio >= 2.2 and has_spec_signal and not has_gallery_signal:
        return "unknown_images"
    if source_field == "images" or url in gallery_urls:
        return "gallery_images"
    return "unknown_images"


def _image_sources(row: sqlite3.Row) -> dict[str, list[str]]:
    sources: dict[str, list[str]] = {
        "main_images": [],
        "gallery_images": [],
        "sku_images": [],
        "detail_images": [],
        "detail_evidence_images": [],
        "selling_point_images": [],
        "unknown_images": [],
    }
    main_image = str(row["main_image"] or "").strip() if "main_image" in row.keys() else ""
    image_items = _parse_json_list(row["images"]) if "images" in row.keys() else []
    gallery_urls = set(_dedupe_image_items(image_items))
    trusted_owner_ids: set[str] = set()
    for trusted_url in [main_image, *gallery_urls]:
        trusted_owner_ids.update(_image_owner_ids(trusted_url))
    if main_image:
        sources["main_images"].append(main_image)
    for item in image_items:
        bucket = _classify_image_item(
            item,
            source_field="images",
            main_image=main_image,
            gallery_urls=gallery_urls,
            trusted_owner_ids=trusted_owner_ids,
        )
        sources[bucket].append(_normalize_image_url(item))
    if "all_images" in row.keys():
        for item in _parse_json_list(row["all_images"]):
            bucket = _classify_image_item(
                item,
                source_field="all_images",
                main_image=main_image,
                gallery_urls=gallery_urls,
                trusted_owner_ids=trusted_owner_ids,
            )
            sources[bucket].append(_normalize_image_url(item))
    if "api_data" in row.keys():
        for item in _detail_evidence_packet_image_items(row["api_data"]):
            bucket = _classify_image_item(
                item,
                source_field="detail_evidence_packet",
                main_image=main_image,
                gallery_urls=gallery_urls,
                trusted_owner_ids=trusted_owner_ids,
            )
            sources[bucket].append(_normalize_image_url(item))
    return {key: _dedupe_image_items(value) for key, value in sources.items()}


def _detail_evidence_packet_image_items(api_data: Any) -> list[dict[str, Any]]:
    parsed = _parse_json(api_data, {})
    if not isinstance(parsed, dict):
        return []
    packet = parsed.get("detailEvidencePacket") or {}
    if not isinstance(packet, dict):
        return []
    items: list[dict[str, Any]] = []
    for field in ("detail_image_urls", "rendered_image_urls", "scroll_seen_image_urls", "shadow_image_urls"):
        values = packet.get(field) or []
        if not isinstance(values, list):
            continue
        for value in values:
            if isinstance(value, str):
                item = {"url": value}
            elif isinstance(value, dict):
                item = dict(value)
            else:
                continue
            if not _normalize_image_url(item):
                continue
            item.setdefault("source_role", "detail_evidence_image")
            item.setdefault("image_role_reason", "detail_evidence_packet_candidate")
            item.setdefault("selection_reason", f"detail_evidence_packet_{field}")
            items.append(item)
    return items


def _column_names(con: sqlite3.Connection) -> set[str]:
    rows = con.execute("pragma table_info(collected_products)").fetchall()
    return {str(row[1]) for row in rows}


def _fetch_rows_by_id(db_path: Path, product_ids: list[int]) -> dict[int, sqlite3.Row]:
    if not product_ids:
        return {}
    placeholders = ", ".join("?" for _ in product_ids)
    with sqlite3.connect(db_path) as con:
        con.row_factory = sqlite3.Row
        columns = _column_names(con)
        selected = [
            column
            for column in (
                "id",
                "name",
                "price_cny",
                "weight_g",
                "length_cm",
                "width_cm",
                "height_cm",
                "min_order",
                "supplier",
                "url_1688",
                "main_image",
                "images",
                "all_images",
                "description",
                "rich_description",
                "page_html",
                "api_data",
                "sku_options",
                "sku_prices",
                "sku_weights",
            )
            if column in columns
        ]
        rows = con.execute(
            f"select {', '.join(selected)} from collected_products where id in ({placeholders})",
            product_ids,
        ).fetchall()
    return {int(row["id"]): row for row in rows}


def _image_urls(row: sqlite3.Row) -> list[str]:
    sources = _image_sources(row)
    urls: list[Any] = []
    for field in (
        "main_images",
        "gallery_images",
        "sku_images",
        "detail_images",
        "detail_evidence_images",
        "selling_point_images",
        "unknown_images",
    ):
        urls.extend(sources[field])
    return _dedupe_strings(urls)


def _capacity_terms_from_item(item: dict[str, Any], row: sqlite3.Row) -> list[str]:
    terms = list(item.get("non_dimension_capacity_terms_seen") or [])
    for field in ("name", "description", "rich_description", "page_html", "api_data", "sku_options"):
        if field not in row.keys():
            continue
        value = row[field]
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        for match in CAPACITY_TERM_PATTERN.finditer(text or ""):
            normalized = re.sub(r"\s+", "", match.group(0).lower())
            if normalized not in terms:
                terms.append(normalized)
    return terms


def _recommended_processors(item: dict[str, Any]) -> list[str]:
    missing = set(item.get("missing_facts") or [])
    repair_path = str(item.get("recommended_repair_path") or "")
    processors: list[str] = []
    if missing & DIMENSION_FIELDS and repair_path in {
        "source_extraction_then_ocr_dimension_repair",
        "ocr_or_manual_dimension_repair",
    }:
        processors.append("ocr_detail_images")
    processors.append("ai_fact_extraction")
    return processors


def _packet_from_row(item: dict[str, Any], row: sqlite3.Row) -> dict[str, Any]:
    missing = list(item.get("missing_facts") or [])
    current_values = {
        field: row[field] if field in row.keys() else None
        for field in ("price_cny", "weight_g", "length_cm", "width_cm", "height_cm", "min_order")
    }
    image_sources = _image_sources(row)
    return {
        "product_id": int(row["id"]),
        "name": str(row["name"] or ""),
        "url_1688": str(row["url_1688"] or "") if "url_1688" in row.keys() else "",
        "queue": item.get("queue"),
        "recommended_repair_path": item.get("recommended_repair_path"),
        "recommended_processors": _recommended_processors(item),
        "current_values": current_values,
        "current_missing_facts": missing,
        "fact_quality_blockers": list(item.get("fact_quality_blockers") or []),
        "raw_evidence": {
            "supplier": str(row["supplier"] or "") if "supplier" in row.keys() else "",
            "image_sources": image_sources,
            "image_urls": _image_urls(row),
            "sku_options": _parse_json_list(row["sku_options"]) if "sku_options" in row.keys() else [],
            "sku_prices": _parse_json_list(row["sku_prices"]) if "sku_prices" in row.keys() else [],
            "sku_weights": _parse_json_list(row["sku_weights"]) if "sku_weights" in row.keys() else [],
            "description_excerpt": _excerpt(row["description"]) if "description" in row.keys() else "",
            "rich_description_excerpt": _excerpt(row["rich_description"]) if "rich_description" in row.keys() else "",
            "page_html_excerpt": _excerpt(row["page_html"]) if "page_html" in row.keys() else "",
            "api_data_excerpt": _excerpt(row["api_data"]) if "api_data" in row.keys() else "",
        },
        "negative_hints": {
            "capacity_terms_not_dimensions": _capacity_terms_from_item(item, row),
            "forbidden_defaults": ["weight_g=500", "min_order=1", "contextless_number_as_fact"],
        },
        "extraction_contract": {
            "direct_db_write_allowed": False,
            "must_return_source_note": True,
            "must_return_source_type": True,
            "must_mark_uncertain_when_fact_is_only_inferred": True,
            "do_not_translate_russian_market_terms_to_chinese": True,
            "plain_description_is_weak_source": True,
            "detail_image_requires_ocr_or_human_audit": True,
        },
        "expected_output_schema": {
            "required_fields": [
                "product_id",
                "field",
                "value",
                "unit",
                "confidence",
                "source_type",
                "source_note",
            ],
            "allowed_fields": ["weight_g", "min_order", "length_cm", "width_cm", "height_cm"],
            "allowed_source_types": [
                "page_html",
                "api_data",
                "sku_snapshot",
                "detail_image_ocr",
                "audited_manual_review",
            ],
        },
    }


def build_semiauto_ai_fact_extraction_packets(
    *,
    db_path: Path = DEFAULT_DB_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    gap_report_path: Path = DEFAULT_GAP_REPORT_PATH,
) -> dict[str, Any]:
    """Build read-only packets that an AI/OCR pass can use to extract missing facts."""
    gap_report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=gap_report_path)
    target_items = [
        item
        for item in gap_report.get("items", [])
        if item.get("queue") == "needs_fact_extraction"
        and item.get("recommended_repair_path") in TARGET_REPAIR_PATHS
    ]
    rows_by_id = _fetch_rows_by_id(db_path, [int(item["product_id"]) for item in target_items])
    packets = [
        _packet_from_row(item, rows_by_id[int(item["product_id"])])
        for item in target_items
        if int(item["product_id"]) in rows_by_id
    ]
    report = {
        "generated_at": _utc_now(),
        "status": "packets_ready_for_ai_or_ocr_review" if packets else "no_ai_fact_packets_needed",
        "read_only": True,
        "db_path": str(db_path),
        "gap_report_path": str(gap_report_path),
        "packet_count": len(packets),
        "packet_product_ids": [packet["product_id"] for packet in packets],
        "packets": packets,
        "rule": "collect_all_raw_evidence_then_ai_extract_strict_preflight",
        "rule_plain_zh": (
            "先把商品页能采到的文字、API、SKU、详情图都打包；AI/OCR 只负责快速找证据和建议字段，"
            "不能直接改库、不能默认补值、不能把容量当尺寸。最后仍由审计修复入口和本地预检放行。"
        ),
        "safety_flags": SAFETY_FLAGS,
        "next_step": "run AI/OCR review against packets, then write audited manual repair inputs",
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build AI/OCR fact extraction packets for collected 1688 products.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--gap-report", type=Path, default=DEFAULT_GAP_REPORT_PATH)
    args = parser.parse_args()
    report = build_semiauto_ai_fact_extraction_packets(
        db_path=args.db,
        output_path=args.output,
        gap_report_path=args.gap_report,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "packet_count": report["packet_count"],
                "packet_product_ids": report["packet_product_ids"],
                "output": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
