# -*- coding: utf-8 -*-
"""Build audited repair input from an operator-selected SKU fact group."""
from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT_DIR = PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609"
DEFAULT_FINDINGS_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_findings.json"
DEFAULT_VALIDATION_REPORT_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_findings_validation_report.json"
DEFAULT_SELECTION_INPUT_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_sku_selection_input.json"
DEFAULT_QUEUE_OUTPUT_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_sku_conflict_queue.json"
DEFAULT_REPAIR_OUTPUT_PATH = DEFAULT_REPORT_DIR / "semiauto_ai_fact_audited_repair_input.json"

ALLOWED_FIELDS = {"weight_g", "min_order", "length_cm", "width_cm", "height_cm"}
SKU_SOURCE_PATTERN = re.compile(r"sku spec table:\s*(.*?)\s*->\s*[^-]+?\s*->", re.IGNORECASE)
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
    return [item for item in data if isinstance(item, dict)]


def _normalise_selections(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict) and isinstance(data.get("selections"), list):
        data = data["selections"]
    if not isinstance(data, list):
        raise ValueError("SKU selection input must be a list or an object with selections[]")
    return [item for item in data if isinstance(item, dict)]


def _positive_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _confidence(value: Any) -> float:
    if _positive_number(value) and float(value) <= 1:
        return float(value)
    return 0.8


def _sku_key(source_note: Any) -> str:
    if not isinstance(source_note, str):
        return ""
    match = SKU_SOURCE_PATTERN.search(source_note)
    return match.group(1).strip() if match else ""


def _is_repairable_finding(finding: dict[str, Any]) -> bool:
    return (
        isinstance(finding.get("product_id"), int)
        and finding.get("field") in ALLOWED_FIELDS
        and _positive_number(finding.get("value"))
        and isinstance(finding.get("source_type"), str)
        and bool(str(finding.get("source_type")).strip())
        and isinstance(finding.get("source_note"), str)
        and bool(str(finding.get("source_note")).strip())
    )


def _conflicted_product_ids(validation_report: dict[str, Any]) -> set[int]:
    product_ids: set[int] = set()
    for item in validation_report.get("rejected_findings") or []:
        if (
            isinstance(item, dict)
            and "conflicting_values_for_product_field" in (item.get("reject_codes") or [])
            and isinstance(item.get("product_id"), int)
        ):
            product_ids.add(int(item["product_id"]))
    return product_ids


def _build_queue(findings: list[dict[str, Any]], conflicted_products: set[int]) -> list[dict[str, Any]]:
    grouped: dict[tuple[int, str], dict[str, Any]] = {}
    for finding in findings:
        if not _is_repairable_finding(finding):
            continue
        product_id = int(finding["product_id"])
        if product_id not in conflicted_products:
            continue
        sku_key = _sku_key(finding.get("source_note"))
        if not sku_key:
            continue
        group = grouped.setdefault(
            (product_id, sku_key),
            {"product_id": product_id, "sku_key": sku_key, "facts": []},
        )
        group["facts"].append(
            {
                "field": finding["field"],
                "value": finding["value"],
                "unit": finding.get("unit", ""),
                "confidence": finding.get("confidence"),
                "source_type": finding["source_type"],
                "source_note": finding["source_note"],
            }
        )
    queue = list(grouped.values())
    for group in queue:
        group["fields"] = sorted({fact["field"] for fact in group["facts"]})
        group["fact_count"] = len(group["facts"])
    return sorted(queue, key=lambda item: (item["product_id"], item["sku_key"]))


def _selection_index(selections: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    index: dict[int, dict[str, Any]] = {}
    for selection in selections:
        product_id = selection.get("product_id")
        sku_key = selection.get("selected_sku_key")
        source_note = selection.get("source_note")
        if not isinstance(product_id, int) or product_id <= 0:
            raise ValueError("selection product_id must be a positive integer")
        if not isinstance(sku_key, str) or not sku_key.strip():
            raise ValueError(f"selected_sku_key is required for product {product_id}")
        if not isinstance(source_note, str) or not source_note.strip():
            raise ValueError(f"selection source_note is required for product {product_id}")
        index[product_id] = {
            "product_id": product_id,
            "selected_sku_key": sku_key.strip(),
            "source_note": source_note.strip(),
            "confidence": _confidence(selection.get("confidence")),
        }
    return index


def _repairs_from_selections(
    queue: list[dict[str, Any]],
    selections: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_selection = _selection_index(selections)
    queue_by_key = {(int(item["product_id"]), str(item["sku_key"])): item for item in queue}
    repairs: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []

    for product_id, selection in sorted(by_selection.items()):
        key = (product_id, selection["selected_sku_key"])
        group = queue_by_key.get(key)
        if group is None:
            unresolved.append(
                {
                    "product_id": product_id,
                    "selected_sku_key": selection["selected_sku_key"],
                    "reason": "selected_sku_key_not_found_in_conflict_queue",
                }
            )
            continue
        seen_fields: set[str] = set()
        for fact in sorted(group["facts"], key=lambda item: str(item["field"])):
            field = str(fact["field"])
            if field in seen_fields:
                continue
            seen_fields.add(field)
            repairs.append(
                {
                    "product_id": product_id,
                    "field": field,
                    "value": fact["value"],
                    "unit": fact.get("unit", ""),
                    "confidence": min(float(_confidence(fact.get("confidence"))), selection["confidence"]),
                    "source_type": fact["source_type"],
                    "source_note": (
                        f"audited SKU selection: {selection['selected_sku_key']} | "
                        f"{selection['source_note']} | original: {fact['source_note']}"
                    ),
                }
            )
    return repairs, unresolved


def build_semiauto_ai_sku_selection_repair_input(
    *,
    findings_path: Path = DEFAULT_FINDINGS_PATH,
    validation_report_path: Path = DEFAULT_VALIDATION_REPORT_PATH,
    selection_input_path: Path = DEFAULT_SELECTION_INPUT_PATH,
    queue_output_path: Path = DEFAULT_QUEUE_OUTPUT_PATH,
    repair_output_path: Path = DEFAULT_REPAIR_OUTPUT_PATH,
) -> dict[str, Any]:
    """Create a SKU conflict queue and optional audited repair draft for selected SKUs."""
    findings = _normalise_findings(_read_json_file(findings_path))
    validation_report = _read_json_file(validation_report_path)
    if not isinstance(validation_report, dict):
        raise ValueError("validation report must be an object")
    queue = _build_queue(findings, _conflicted_product_ids(validation_report))
    queue_report = {
        "generated_at": _utc_now(),
        "status": "sku_conflicts_found" if queue else "no_sku_conflicts",
        "findings_path": str(findings_path),
        "validation_report_path": str(validation_report_path),
        "conflict_group_count": len(queue),
        "conflict_queue": queue,
        "rule": "sku_conflicts_require_operator_selection_before_product_level_repair",
        "rule_plain_zh": "同一个商品多个 SKU 的重量/尺寸不同，必须先选定 SKU，才能生成商品级修复输入。",
        "safety_flags": SAFETY_FLAGS,
    }
    _write_json_atomic(queue_output_path, queue_report)

    selections = _normalise_selections(_read_json_file(selection_input_path)) if selection_input_path.exists() else []
    repairs, unresolved = _repairs_from_selections(queue, selections) if selections else ([], [])
    repair_input = {
        "generated_at": _utc_now(),
        "status": "ready_for_audited_repair" if repairs and not unresolved else "selection_required",
        "repairs": repairs,
        "unresolved_selections": unresolved,
        "rule": "audited_sku_selection_to_ai_repair_input",
        "rule_plain_zh": "人工/审计选定 SKU 后，只把该 SKU 的事实转成修复草稿；这里不写数据库。",
        "safety_flags": SAFETY_FLAGS,
    }
    if selections:
        _write_json_atomic(repair_output_path, repair_input)

    return {
        "generated_at": _utc_now(),
        "status": repair_input["status"] if selections else queue_report["status"],
        "queue_output_path": str(queue_output_path),
        "repair_output_path": str(repair_output_path) if selections else None,
        "conflict_group_count": len(queue),
        "selection_count": len(selections),
        "repair_count": len(repairs),
        "unresolved_selection_count": len(unresolved),
        "safety_flags": SAFETY_FLAGS,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build repair input from audited SKU selection.")
    parser.add_argument("--findings", type=Path, default=DEFAULT_FINDINGS_PATH)
    parser.add_argument("--validation-report", type=Path, default=DEFAULT_VALIDATION_REPORT_PATH)
    parser.add_argument("--selection-input", type=Path, default=DEFAULT_SELECTION_INPUT_PATH)
    parser.add_argument("--queue-output", type=Path, default=DEFAULT_QUEUE_OUTPUT_PATH)
    parser.add_argument("--repair-output", type=Path, default=DEFAULT_REPAIR_OUTPUT_PATH)
    args = parser.parse_args()
    report = build_semiauto_ai_sku_selection_repair_input(
        findings_path=args.findings,
        validation_report_path=args.validation_report,
        selection_input_path=args.selection_input,
        queue_output_path=args.queue_output,
        repair_output_path=args.repair_output,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
