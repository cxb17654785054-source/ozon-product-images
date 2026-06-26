# -*- coding: utf-8 -*-
"""Convert local_ocr_result_evidence_v1 to semiauto_ocr_text_manifest_v1 for bridge to semiauto AI execution chain."""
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

DEFAULT_INPUT_PATH = PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/local_ocr_result_evidence.json"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_ocr_text_manifest.json"

# Version constants
LOCAL_OCR_RESULT_EVIDENCE_VERSION = "local_ocr_result_evidence_v1"
SEMIAUTO_OCR_TEXT_MANIFEST_VERSION = "semiauto_ocr_text_manifest_v1"

# Status constants
STATUS_OCR_COMPLETED = "OCR_COMPLETED"
STATUS_OCR_FAILED = "OCR_FAILED"
STATUS_READY_FOR_SEMIAUTO_DRY_RUN = "READY_FOR_SEMIAUTO_DRY_RUN"

# Source type for semiauto chain
SOURCE_TYPE_DETAIL_IMAGE_OCR = "detail_image_ocr"

# Safety flags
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
        raise FileNotFoundError(f"File not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("File must be a JSON object")
    return data


def _join_text_blocks(text_blocks: list[dict[str, Any]]) -> str:
    """Join text blocks into a single string, preserving order."""
    if not text_blocks:
        return ""
    parts = []
    for block in text_blocks:
        text = str(block.get("text") or "").strip()
        if text:
            parts.append(text)
    return " ".join(parts)


def _convert_ocr_result_to_manifest_item(
    result: dict[str, Any],
    product_id: int,
) -> dict[str, Any]:
    """Convert a single OCR result to semiauto manifest item."""
    source_url = str(result.get("source_url") or "")
    local_path = str(result.get("local_path") or "")
    sha256 = str(result.get("sha256") or "")
    source_order = int(result.get("source_order") or 0)
    source_group = str(result.get("source_group") or "")
    text_blocks = result.get("text_blocks") or []
    text_block_count = int(result.get("text_block_count") or 0)
    cjk_text_block_count = int(result.get("cjk_text_block_count") or 0)
    joined_text = _join_text_blocks(text_blocks)

    return {
        "product_id": product_id,
        "source_type": SOURCE_TYPE_DETAIL_IMAGE_OCR,
        "source_group": source_group,
        "source_order": source_order,
        "source_url": source_url,
        "local_path": local_path,
        "sha256": sha256,
        "source_note": "OCR text extracted from detail image; not accepted as hard fact",
        "text_blocks": text_blocks,
        "joined_text": joined_text,
        "text_block_count": text_block_count,
        "cjk_text_block_count": cjk_text_block_count,
        "hard_fact_authority": False,
        "listing_feature_candidate_allowed": True,
        "requires_rule_validation": True,
        "requires_ai_dry_run": True,
        "status": STATUS_READY_FOR_SEMIAUTO_DRY_RUN,
    }


def convert_local_ocr_evidence_to_semiauto_format(
    *,
    input_path: Path = DEFAULT_INPUT_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    """
    Convert local_ocr_result_evidence_v1 to semiauto_ocr_text_manifest_v1.

    This converter:
    - Accepts only local_ocr_result_evidence_v1 as input
    - Converts OCR_COMPLETED results to semiauto manifest items
    - Moves OCR_FAILED results to warnings
    - Preserves excluded_items in summary/warnings
    - Ensures hard_fact_authority=False (OCR text is NOT hard fact)
    - Ensures requires_rule_validation=True
    - Ensures requires_ai_dry_run=True
    - Does NOT call OCR / AI / external API / Ozon
    - Does NOT write to DB
    """
    evidence = _read_json(input_path)

    # Validate input version
    source_version = evidence.get("version", "")
    if source_version != LOCAL_OCR_RESULT_EVIDENCE_VERSION:
        return {
            "version": SEMIAUTO_OCR_TEXT_MANIFEST_VERSION,
            "source_version": source_version,
            "product_id": evidence.get("product_id", 0),
            "source_type": SOURCE_TYPE_DETAIL_IMAGE_OCR,
            "direct_db_write_allowed": False,
            "ai_execution_allowed": False,
            "ozon_api_allowed": False,
            "items": [],
            "summary": {
                "total_input_results": 0,
                "converted_count": 0,
                "failed_count": 0,
                "excluded_count": 0,
            },
            "warnings": [
                {
                    "type": "invalid_input_version",
                    "expected": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
                    "actual": source_version,
                }
            ],
            "safety_flags": SAFETY_FLAGS,
        }

    product_id = evidence.get("product_id", 0)
    results = evidence.get("results") or []
    excluded_items = evidence.get("excluded_items") or []

    items: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    failed_count = 0

    # Process results
    for result in results:
        if not isinstance(result, dict):
            continue

        status = str(result.get("status") or "")
        if status == STATUS_OCR_COMPLETED:
            items.append(_convert_ocr_result_to_manifest_item(result, product_id))
        elif status == STATUS_OCR_FAILED:
            failed_count += 1
            warnings.append({
                "type": "ocr_failed",
                "product_id": product_id,
                "source_url": str(result.get("source_url") or ""),
                "local_path": str(result.get("local_path") or ""),
                "error": str(result.get("error") or "unknown error"),
            })
        else:
            warnings.append({
                "type": "unknown_status",
                "product_id": product_id,
                "status": status,
                "source_url": str(result.get("source_url") or ""),
            })

    # Preserve excluded_items in warnings
    for excluded in excluded_items:
        if isinstance(excluded, dict):
            warnings.append({
                "type": "excluded_from_ocr",
                "product_id": product_id,
                "source_url": str(excluded.get("source_url") or ""),
                "exclusion_reason": str(excluded.get("exclusion_reason") or ""),
            })

    summary = {
        "total_input_results": len(results),
        "converted_count": len(items),
        "failed_count": failed_count,
        "excluded_count": len(excluded_items),
        "total_text_blocks": sum(item.get("text_block_count", 0) for item in items),
        "total_cjk_text_blocks": sum(item.get("cjk_text_block_count", 0) for item in items),
    }

    manifest = {
        "version": SEMIAUTO_OCR_TEXT_MANIFEST_VERSION,
        "source_version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
        "product_id": product_id,
        "source_type": SOURCE_TYPE_DETAIL_IMAGE_OCR,
        "direct_db_write_allowed": False,
        "ai_execution_allowed": False,
        "ozon_api_allowed": False,
        "items": items,
        "summary": summary,
        "warnings": warnings,
        "safety_flags": SAFETY_FLAGS,
        "generated_at": _utc_now(),
        "rule": "ocr_text_is_not_hard_fact_requires_rule_validation_and_ai_dry_run",
        "rule_plain_zh": (
            "OCR 提取的文本不能直接成为 hard fact（硬事实）。"
            "必须经过 rule validation（规则验证）和 AI dry-run（AI 预演）。"
            "可用于 listing feature（上架卖点特征）候选。"
        ),
        "next_step": "feed to build_ocr_fact_candidate_preview or build_ocr_listing_context_packet",
    }

    _write_json_atomic(output_path, manifest)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert local OCR evidence to semiauto format for AI execution chain."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=args.input,
        output_path=args.output,
    )

    print(
        json.dumps(
            {
                "version": manifest["version"],
                "product_id": manifest["product_id"],
                "converted_count": manifest["summary"]["converted_count"],
                "failed_count": manifest["summary"]["failed_count"],
                "output": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
