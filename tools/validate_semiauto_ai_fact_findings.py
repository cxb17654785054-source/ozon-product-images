# -*- coding: utf-8 -*-
"""Validate AI/OCR fact findings before any audited repair step."""
from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT_DIR = PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609"
DEFAULT_PACKETS_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_extraction_packets.json"
DEFAULT_FINDINGS_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_findings.json"
DEFAULT_OUTPUT_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_findings_validation_report.json"
DEFAULT_REPAIR_INPUT_OUTPUT_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_audited_repair_input.json"

ALLOWED_FIELDS = {"weight_g", "min_order", "length_cm", "width_cm", "height_cm"}
DIMENSION_FIELDS = {"length_cm", "width_cm", "height_cm"}
ALLOWED_SOURCE_TYPES = {
    "page_html",
    "api_data",
    "sku_snapshot",
    "detail_image_ocr",
    "audited_manual_review",
}
LOGISTICS_FIELDS = {"weight_g", "min_order", "length_cm", "width_cm", "height_cm"}
CAPACITY_PATTERN = re.compile(r"\b\d+(?:[\.,]\d+)?\s*(?:ml|мл|l|л)\b", re.IGNORECASE)
MIN_ORDER_PROOF_PATTERN = re.compile(
    r"(起批|起订|最小起订|最少订购|min\s*order|minimum\s*order)",
    re.IGNORECASE,
)
WEIGHT_PROOF_PATTERN = re.compile(r"(重量|毛重|净重|件重|weight|g|kg|кг|г)", re.IGNORECASE)
NO_EXPLICIT_NUMBER_PATTERN = re.compile(
    r"(no\s+explicit\s+(?:numeric\s+)?(?:number|value)|without\s+explicit\s+(?:numeric\s+)?(?:number|value)|"
    r"not\s+show(?:n)?\s+explicit\s+(?:numeric\s+)?(?:number|value)|没有明确数字|未显示明确数字|无明确数字)",
    re.IGNORECASE,
)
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


def _normalise_findings(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict) and isinstance(data.get("findings"), list):
        data = data["findings"]
    if not isinstance(data, list):
        raise ValueError("AI fact findings input must be a list or an object with findings[]")
    findings: list[dict[str, Any]] = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            findings.append({"_raw_index": index, "_invalid_type": type(item).__name__})
            continue
        finding = dict(item)
        finding["_raw_index"] = index
        findings.append(finding)
    return findings


def _packet_index(packets_report: dict[str, Any]) -> dict[int, dict[str, Any]]:
    packets = packets_report.get("packets") or []
    index: dict[int, dict[str, Any]] = {}
    for packet in packets:
        if isinstance(packet, dict) and isinstance(packet.get("product_id"), int):
            index[int(packet["product_id"])] = packet
    for product_id in packets_report.get("packet_product_ids") or []:
        if isinstance(product_id, int):
            index.setdefault(product_id, {"product_id": product_id})
    return index


def _is_positive_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _is_confidence(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= float(value) <= 1


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _capacity_terms(packet: dict[str, Any]) -> set[str]:
    hints = packet.get("negative_hints") or {}
    terms = hints.get("capacity_terms_not_dimensions") or []
    return {str(term).strip().lower() for term in terms if str(term).strip()}


def _mentions_capacity(value: Any, unit: Any, source_note: str, packet: dict[str, Any]) -> bool:
    haystack = f"{value} {unit} {source_note}".lower()
    if CAPACITY_PATTERN.search(haystack):
        return True
    return any(term and term in haystack for term in _capacity_terms(packet))


def _default_is_proven(field: str, source_note: str) -> bool:
    if field == "weight_g":
        return bool(WEIGHT_PROOF_PATTERN.search(source_note)) and "default" not in source_note.lower()
    if field == "min_order":
        if NO_EXPLICIT_NUMBER_PATTERN.search(source_note):
            return False
        return bool(MIN_ORDER_PROOF_PATTERN.search(source_note)) and not re.search(
            r"(assume|default|fallback|默认|兜底|未找到)",
            source_note,
            re.IGNORECASE,
        )
    return False


def _validate_finding(finding: dict[str, Any], packets_by_product: dict[int, dict[str, Any]]) -> dict[str, Any]:
    reject_codes: list[str] = []
    product_id = finding.get("product_id")
    field = finding.get("field")
    value = finding.get("value")
    unit = finding.get("unit")
    confidence = finding.get("confidence")
    source_type = finding.get("source_type")
    source_note = _text(finding.get("source_note"))
    source_image = _text(finding.get("source_image"))

    if not isinstance(product_id, int) or product_id <= 0:
        reject_codes.append("product_id_invalid")
    packet = packets_by_product.get(product_id) if isinstance(product_id, int) else None
    if isinstance(product_id, int) and packet is None:
        reject_codes.append("product_not_in_ai_packet")
        packet = {}

    if field not in ALLOWED_FIELDS:
        reject_codes.append("field_not_allowed")
    if not _is_positive_number(value):
        reject_codes.append("value_must_be_positive_number")
    if not _text(unit):
        reject_codes.append("unit_required")
    if not _is_confidence(confidence):
        reject_codes.append("confidence_out_of_range")
    if source_type not in ALLOWED_SOURCE_TYPES:
        reject_codes.append("source_type_not_allowed")
    if not source_note:
        reject_codes.append("source_note_required")
    if source_type == "detail_image_ocr" and not source_image:
        reject_codes.append("source_image_required_for_detail_image_ocr")

    if field in LOGISTICS_FIELDS and source_type not in ALLOWED_SOURCE_TYPES:
        reject_codes.append("weak_source_for_logistics_fact")
    if field in DIMENSION_FIELDS and _mentions_capacity(value, unit, source_note, packet or {}):
        reject_codes.append("capacity_term_used_as_dimension")
    if field == "weight_g" and value == 500 and not _default_is_proven(field, source_note):
        reject_codes.append("forbidden_default_weight_500")
    if field == "min_order" and value == 1 and not _default_is_proven(field, source_note):
        reject_codes.append("forbidden_default_min_order_1")
    if field == "min_order" and source_note and not _default_is_proven(field, source_note):
        reject_codes.append("min_order_source_note_lacks_order_keyword")

    normalised = {
        "product_id": product_id,
        "field": field,
        "value": value,
        "unit": unit,
        "confidence": confidence,
        "source_type": source_type,
        "source_note": source_note,
        "source_image": source_image,
        "raw_index": finding.get("_raw_index"),
    }
    return {
        "accepted": not reject_codes,
        "finding": normalised,
        "reject_codes": sorted(set(reject_codes)),
    }


def _repair_input_from_accepted(accepted: list[dict[str, Any]]) -> dict[str, Any]:
    repairs = []
    for item in accepted:
        finding = item["finding"]
        repairs.append(
            {
                "product_id": finding["product_id"],
                "field": finding["field"],
                "value": finding["value"],
                "unit": finding["unit"],
                "confidence": finding["confidence"],
                "source_type": finding["source_type"],
                "source_note": finding["source_note"],
                **({"source_image": finding["source_image"]} if finding.get("source_image") else {}),
            }
        )
    return {
        "generated_at": _utc_now(),
        "status": "ready_for_audited_repair" if repairs else "no_valid_repairs",
        "repairs": repairs,
        "rule": "ai_findings_require_validation_before_repair",
        "rule_plain_zh": "AI/OCR 只能提交带来源的事实建议；这里不写数据库，只生成可审计修复输入。",
        "safety_flags": SAFETY_FLAGS,
    }


def _split_conflicting_accepted(
    accepted: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    grouped: dict[tuple[int, str], list[dict[str, Any]]] = {}
    for item in accepted:
        finding = item["finding"]
        grouped.setdefault((int(finding["product_id"]), str(finding["field"])), []).append(item)

    final_accepted: list[dict[str, Any]] = []
    final_rejected = list(rejected)
    for items in grouped.values():
        unique_values = {
            (
                item["finding"]["value"],
                item["finding"]["unit"],
            )
            for item in items
        }
        if len(unique_values) > 1:
            for item in items:
                final_rejected.append(
                    {
                        "accepted": False,
                        "finding": item["finding"],
                        "reject_codes": ["conflicting_values_for_product_field"],
                    }
                )
            continue
        best = max(items, key=lambda item: float(item["finding"].get("confidence") or 0))
        final_accepted.append(best)
    return final_accepted, final_rejected


def validate_semiauto_ai_fact_findings(
    *,
    packets_path: Path = DEFAULT_PACKETS_PATH,
    findings_path: Path = DEFAULT_FINDINGS_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    repair_input_output_path: Path = DEFAULT_REPAIR_INPUT_OUTPUT_PATH,
) -> dict[str, Any]:
    """Validate AI/OCR findings and write a read-only validation report plus repair draft."""
    packets_report = _read_json_file(packets_path)
    packets_by_product = _packet_index(packets_report if isinstance(packets_report, dict) else {})
    findings = _normalise_findings(_read_json_file(findings_path))
    validated = [_validate_finding(finding, packets_by_product) for finding in findings]
    accepted = [item for item in validated if item["accepted"]]
    rejected = [item for item in validated if not item["accepted"]]
    accepted, rejected = _split_conflicting_accepted(accepted, rejected)
    repair_input = _repair_input_from_accepted(accepted)

    status = "accepted_with_repair_draft" if accepted and not rejected else "partially_accepted" if accepted else "rejected"
    report = {
        "generated_at": _utc_now(),
        "status": status,
        "packets_path": str(packets_path),
        "findings_path": str(findings_path),
        "repair_input_output_path": str(repair_input_output_path),
        "packet_product_ids": sorted(packets_by_product),
        "finding_count": len(findings),
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "accepted_findings": [item["finding"] for item in accepted],
        "rejected_findings": [
            {**item["finding"], "reject_codes": item["reject_codes"]}
            for item in rejected
        ],
        "rule": "validate_ai_fact_findings_before_any_db_write",
        "rule_plain_zh": (
            "AI/OCR 的结果先过验收：必须是当前证据包商品、字段合法、数值为正、有可信来源和来源说明；"
            "默认值、容量当尺寸、弱来源物流事实一律拦住。"
        ),
        "safety_flags": SAFETY_FLAGS,
        "next_step": "human/audited repair tool may consume the repair draft after review",
    }
    _write_json_atomic(repair_input_output_path, repair_input)
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate AI/OCR fact findings before audited repair.")
    parser.add_argument("--packets", type=Path, default=DEFAULT_PACKETS_PATH)
    parser.add_argument("--findings", type=Path, default=DEFAULT_FINDINGS_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--repair-input-output", type=Path, default=DEFAULT_REPAIR_INPUT_OUTPUT_PATH)
    args = parser.parse_args()
    report = validate_semiauto_ai_fact_findings(
        packets_path=args.packets,
        findings_path=args.findings,
        output_path=args.output,
        repair_input_output_path=args.repair_input_output,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "finding_count": report["finding_count"],
                "accepted_count": report["accepted_count"],
                "rejected_count": report["rejected_count"],
                "output": str(args.output),
                "repair_input_output": str(args.repair_input_output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
