# -*- coding: utf-8 -*-
"""Import source-bound detail-image OCR findings into the semiauto validator."""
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

from tools.validate_semiauto_ai_fact_findings import (
    DEFAULT_OUTPUT_PATH as DEFAULT_VALIDATION_OUTPUT_PATH,
    DEFAULT_PACKETS_PATH,
    DEFAULT_REPAIR_INPUT_OUTPUT_PATH,
    validate_semiauto_ai_fact_findings,
)


DEFAULT_REPORT_DIR = PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609"
DEFAULT_QUEUE_PATH = DEFAULT_REPORT_DIR / "semiauto_detail_image_ocr_queue.json"
DEFAULT_INPUT_PATH = DEFAULT_REPORT_DIR / "manual_detail_image_ocr_findings.json"
DEFAULT_FINDINGS_OUTPUT_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_findings.json"
DEFAULT_IMPORT_REPORT_PATH = DEFAULT_REPORT_DIR / "semiauto_detail_image_ocr_findings_import_report.json"
ALLOWED_FIELDS = {"weight_g", "min_order", "length_cm", "width_cm", "height_cm"}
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


def _read_json_file(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _normalise_input(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict) and isinstance(data.get("findings"), list):
        data = data["findings"]
    if not isinstance(data, list):
        raise ValueError("detail image OCR findings input must be a list or an object with findings[]")
    findings: list[dict[str, Any]] = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"finding item {index} must be an object")
        findings.append(item)
    return findings


def _queue_index(queue_report: dict[str, Any]) -> dict[int, set[str]]:
    items = queue_report.get("items") or []
    if not isinstance(items, list):
        raise ValueError("detail image OCR queue must contain items[]")
    index: dict[int, set[str]] = {}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("product_id"), int):
            continue
        image_urls = item.get("image_urls") or []
        index[int(item["product_id"])] = {
            str(url).strip()
            for url in image_urls
            if isinstance(url, str) and url.strip()
        }
    return index


def _positive_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _confidence(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= float(value) <= 1


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _source_image_allowed(source_image: str, queued_images: set[str]) -> bool:
    if source_image in queued_images:
        return True
    path = Path(source_image)
    return path.is_absolute() and path.exists()


def _normalise_finding(item: dict[str, Any], queue_by_product: dict[int, set[str]]) -> dict[str, Any]:
    product_id = item.get("product_id")
    field = item.get("field")
    value = item.get("value")
    unit = _text(item.get("unit"))
    confidence = item.get("confidence")
    source_note = _text(item.get("source_note"))
    source_image = _text(item.get("source_image"))

    if not isinstance(product_id, int) or product_id <= 0:
        raise ValueError("product_id must be a positive integer")
    if product_id not in queue_by_product:
        raise ValueError(f"product_id is not in detail image OCR queue: {product_id}")
    if field not in ALLOWED_FIELDS:
        raise ValueError(f"field is not allowed for detail image OCR import: {field}")
    if not _positive_number(value):
        raise ValueError(f"value must be a positive number for product {product_id}/{field}")
    if not unit:
        raise ValueError(f"unit is required for product {product_id}/{field}")
    if not _confidence(confidence):
        raise ValueError(f"confidence must be between 0 and 1 for product {product_id}/{field}")
    if not source_note:
        raise ValueError(f"source_note is required for product {product_id}/{field}")
    if not source_image:
        raise ValueError(f"source_image is required for product {product_id}/{field}")
    if not _source_image_allowed(source_image, queue_by_product[product_id]):
        raise ValueError(f"source_image is not in queued images for product {product_id}: {source_image}")

    return {
        "product_id": product_id,
        "field": field,
        "value": value,
        "unit": unit,
        "confidence": float(confidence),
        "source_type": "detail_image_ocr",
        "source_note": source_note,
        "source_image": source_image,
    }


def import_semiauto_detail_image_ocr_findings(
    *,
    queue_path: Path = DEFAULT_QUEUE_PATH,
    input_path: Path = DEFAULT_INPUT_PATH,
    findings_output_path: Path = DEFAULT_FINDINGS_OUTPUT_PATH,
    import_report_path: Path = DEFAULT_IMPORT_REPORT_PATH,
    packets_path: Path = DEFAULT_PACKETS_PATH,
    validation_output_path: Path = DEFAULT_VALIDATION_OUTPUT_PATH,
    repair_input_output_path: Path = DEFAULT_REPAIR_INPUT_OUTPUT_PATH,
    run_validation: bool = True,
) -> dict[str, Any]:
    """Validate a human/OCR findings file against the detail-image queue and run the standard validator."""
    queue_report = _read_json_file(queue_path)
    if not isinstance(queue_report, dict):
        raise ValueError("detail image OCR queue must be a JSON object")
    queue_by_product = _queue_index(queue_report)
    findings = [
        _normalise_finding(item, queue_by_product)
        for item in _normalise_input(_read_json_file(input_path))
    ]
    findings_output = {
        "generated_at": _utc_now(),
        "source": str(input_path),
        "findings": findings,
        "rule": "detail_image_ocr_findings_must_match_queue_product_and_source_image",
        "rule_plain_zh": "详情图识别结果必须先核对商品和图片来源；不能把别的商品图片挂到当前商品。",
        "safety_flags": SAFETY_FLAGS,
    }
    _write_json_atomic(findings_output_path, findings_output)

    validation_report = None
    if run_validation:
        validation_report = validate_semiauto_ai_fact_findings(
            packets_path=packets_path,
            findings_path=findings_output_path,
            output_path=validation_output_path,
            repair_input_output_path=repair_input_output_path,
        )

    report = {
        "generated_at": _utc_now(),
        "status": "imported_and_validated" if run_validation else "imported",
        "queue_path": str(queue_path),
        "input_path": str(input_path),
        "findings_output_path": str(findings_output_path),
        "validation_output_path": str(validation_output_path) if run_validation else None,
        "repair_input_output_path": str(repair_input_output_path) if run_validation else None,
        "imported_count": len(findings),
        "imported_product_ids": sorted({finding["product_id"] for finding in findings}),
        "validator_status": validation_report.get("status") if validation_report else None,
        "validator_accepted_count": validation_report.get("accepted_count") if validation_report else None,
        "validator_rejected_count": validation_report.get("rejected_count") if validation_report else None,
        "rule": "import_detail_image_ocr_findings_before_audited_repair",
        "rule_plain_zh": "人工/OCR 看图结果只先进 findings，再走 validator；这里不写数据库、不碰 Ozon。",
        "safety_flags": SAFETY_FLAGS,
        "next_step": "inspect validator report, then run audited repair only for accepted facts",
    }
    _write_json_atomic(import_report_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Import source-bound detail-image OCR findings.")
    parser.add_argument("--queue", type=Path, default=DEFAULT_QUEUE_PATH)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_PATH)
    parser.add_argument("--findings-output", type=Path, default=DEFAULT_FINDINGS_OUTPUT_PATH)
    parser.add_argument("--import-report", type=Path, default=DEFAULT_IMPORT_REPORT_PATH)
    parser.add_argument("--packets", type=Path, default=DEFAULT_PACKETS_PATH)
    parser.add_argument("--validation-output", type=Path, default=DEFAULT_VALIDATION_OUTPUT_PATH)
    parser.add_argument("--repair-input-output", type=Path, default=DEFAULT_REPAIR_INPUT_OUTPUT_PATH)
    parser.add_argument("--no-validation", action="store_true")
    args = parser.parse_args()
    report = import_semiauto_detail_image_ocr_findings(
        queue_path=args.queue,
        input_path=args.input,
        findings_output_path=args.findings_output,
        import_report_path=args.import_report,
        packets_path=args.packets,
        validation_output_path=args.validation_output,
        repair_input_output_path=args.repair_input_output,
        run_validation=not args.no_validation,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "imported_count": report["imported_count"],
                "imported_product_ids": report["imported_product_ids"],
                "validator_status": report["validator_status"],
                "validator_accepted_count": report["validator_accepted_count"],
                "validator_rejected_count": report["validator_rejected_count"],
                "output": str(args.import_report),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
