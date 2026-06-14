# -*- coding: utf-8 -*-
"""Build a read-only OCR/vision queue for 1688 detail images."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.build_semiauto_ai_fact_extraction_packets import (
    DEFAULT_OUTPUT_PATH as DEFAULT_PACKETS_PATH,
    build_semiauto_ai_fact_extraction_packets,
)

DEFAULT_REPORT_DIR = PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609"
DEFAULT_OUTPUT_PATH = DEFAULT_REPORT_DIR / "semiauto_detail_image_ocr_queue.json"
DIMENSION_FIELDS = {"length_cm", "width_cm", "height_cm"}
SUPPORTED_IMAGE_FACT_FIELDS = [
    "weight_g",
    "min_order",
    "length_cm",
    "width_cm",
    "height_cm",
    "material",
    "capacity",
    "color",
]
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


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        build_semiauto_ai_fact_extraction_packets(output_path=path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("AI fact extraction packets file must be a JSON object")
    return data


def _dedupe_urls(urls: Any) -> list[str]:
    if not isinstance(urls, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for url in urls:
        if not isinstance(url, str) or not url.strip():
            continue
        normalized = url.strip()
        if normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
    return result


def _image_sources(packet: dict[str, Any]) -> dict[str, list[str]]:
    evidence = packet.get("raw_evidence") or {}
    sources = evidence.get("image_sources") or {}
    if not isinstance(sources, dict):
        sources = {}
    result: dict[str, list[str]] = {}
    for key in (
        "main_images",
        "gallery_images",
        "sku_images",
        "detail_images",
        "detail_evidence_images",
        "selling_point_images",
        "unknown_images",
    ):
        result[key] = _dedupe_urls(sources.get(key) or [])
    if not any(result.values()):
        result["unknown_images"] = _dedupe_urls(evidence.get("image_urls") or [])
    return result


def _selected_detail_images(packet: dict[str, Any]) -> tuple[list[str], str, bool]:
    sources = _image_sources(packet)
    detail_images = sources["detail_images"]
    if detail_images:
        return detail_images, "classified_detail_images", False
    detail_evidence_images = sources["detail_evidence_images"]
    if detail_evidence_images:
        return detail_evidence_images, "detail_evidence_packet_candidate_images", True
    unknown_images = sources["unknown_images"]
    if unknown_images:
        return [], "unknown_images_not_allowed_for_hard_fact_ocr", False
    return [], "no_classified_detail_or_unknown_images", False


def _missing_facts(packet: dict[str, Any]) -> list[str]:
    facts = packet.get("current_missing_facts") or packet.get("missing_facts") or []
    return [str(fact) for fact in facts if isinstance(fact, str) and fact.strip()]


def _needs_detail_image_ocr(packet: dict[str, Any]) -> bool:
    processors = packet.get("recommended_processors") or []
    missing = set(_missing_facts(packet))
    return "ocr_detail_images" in processors or bool(missing & (DIMENSION_FIELDS | {"weight_g"}))


def _queue_item(packet: dict[str, Any]) -> dict[str, Any]:
    capacity_terms = ((packet.get("negative_hints") or {}).get("capacity_terms_not_dimensions") or [])
    image_sources = _image_sources(packet)
    detail_images, selection_reason, fallback_used = _selected_detail_images(packet)
    return {
        "product_id": packet.get("product_id"),
        "name": packet.get("name") or "",
        "url_1688": packet.get("url_1688") or "",
        "recommended_repair_path": packet.get("recommended_repair_path"),
        "missing_facts": _missing_facts(packet),
        "image_urls": detail_images,
        "detail_image_urls": detail_images,
        "selling_point_image_urls": image_sources["selling_point_images"],
        "image_sources": image_sources,
        "image_selection_reason": selection_reason,
        "fallback_used": fallback_used,
        "source_image_required": True,
        "required_output_schema": {
            "product_id": "integer",
            "field": "|".join(SUPPORTED_IMAGE_FACT_FIELDS),
            "value": "string or number copied from OCR/visual evidence",
            "unit": "g|pcs|cm|ml|text",
            "confidence": "0..1",
            "source_type": "detail_image_ocr",
            "source_note": "exact OCR text or visual evidence; mark inferred values clearly",
            "source_image": "image URL or local path actually inspected",
        },
        "negative_hints": {
            "capacity_terms_are_not_dimensions": capacity_terms,
            "do_not_turn_capacity_into_length_width_height": True,
            "selling_point_images_are_for_content_optimization_not_hard_logistics_facts": True,
        },
        "content_insight_output_schema": {
            "selling_points": "list of source-backed product selling points visible in selling/detail images",
            "materials": "list of source-backed material claims",
            "use_cases": "list of source-backed use cases",
            "included_items": "list of source-backed package contents",
            "warnings": "list of source-backed warnings or restrictions",
            "care_instructions": "list of source-backed care instructions",
            "audience": "list of source-backed target users or pets",
            "visual_claims": "list of visual-only claims that must stay marked as inferred",
        },
        "safety_flags": SAFETY_FLAGS,
    }


def build_semiauto_detail_image_ocr_queue(
    *,
    packets_path: Path = DEFAULT_PACKETS_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    """Build a queue of product detail images that need OCR/vision review."""
    packets_report = _read_json(packets_path)
    packets = packets_report.get("packets") or []
    if not isinstance(packets, list):
        raise ValueError("AI fact extraction packets report must contain packets[]")

    queue: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for packet in packets:
        if not isinstance(packet, dict) or not _needs_detail_image_ocr(packet):
            continue
        images, selection_reason, fallback_used = _selected_detail_images(packet)
        if not images:
            skipped.append(
                {
                    "product_id": packet.get("product_id"),
                    "reason": selection_reason,
                    "fallback_used": fallback_used,
                    "missing_facts": _missing_facts(packet),
                }
            )
            continue
        queue.append(_queue_item(packet))

    report = {
        "generated_at": _utc_now(),
        "status": "detail_image_ocr_queue_ready" if queue else "no_detail_image_ocr_items_ready",
        "packets_path": str(packets_path),
        "queue_count": len(queue),
        "queue_product_ids": [item["product_id"] for item in queue],
        "skipped_count": len(skipped),
        "skipped_items": skipped,
        "items": queue,
        "rule": "detail_image_pixels_must_be_processed_before_claiming_detail_image_ocr",
        "rule_plain_zh": (
            "详情图不能再和主图、SKU 图、卖点图、unknown 图混用。OCR/视觉硬事实队列只看真正详情长图；"
            "没有分类详情图时直接跳过，不能用 unknown fallback 去补重量、尺寸或起订。卖点图单独提取卖点，"
            "用于后续内容优化。"
        ),
        "safety_flags": SAFETY_FLAGS,
        "next_step": "run a vision/OCR adapter or import human OCR findings with source_image into validator",
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build detail-image OCR queue for 1688 fact extraction.")
    parser.add_argument("--packets", type=Path, default=DEFAULT_PACKETS_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    report = build_semiauto_detail_image_ocr_queue(packets_path=args.packets, output_path=args.output)
    print(
        json.dumps(
            {
                "status": report["status"],
                "queue_count": report["queue_count"],
                "queue_product_ids": report["queue_product_ids"],
                "skipped_count": report["skipped_count"],
                "output": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
