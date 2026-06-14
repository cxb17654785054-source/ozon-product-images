# -*- coding: utf-8 -*-
"""Apply validated AI fact repairs for locally collected 1688 products."""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "data/ozon.db"
DEFAULT_INPUT_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "semiauto_ai_fact_audited_repair_input.json"
)
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "semiauto_ai_fact_audited_repair_report.json"
)
DEFAULT_LEDGER_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "semiauto_ai_fact_audited_repair_ledger.jsonl"
)
ALLOWED_FIELDS = {"weight_g", "min_order", "length_cm", "width_cm", "height_cm"}
SAFETY_FLAGS = {
    "local_db_write_performed": True,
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


def _append_jsonl(path: Path, entries: list[dict[str, Any]]) -> None:
    if not entries:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        for entry in entries:
            file.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")


def _read_json_file(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _positive_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _non_empty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _normalise_input(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict) and isinstance(data.get("repairs"), list):
        data = data["repairs"]
    if not isinstance(data, list):
        raise ValueError("AI audited repair input must be a list or an object with repairs[]")
    repairs: list[dict[str, Any]] = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"repair item {index} must be an object")
        repairs.append(item)
    return repairs


def _validate_repair(item: dict[str, Any]) -> dict[str, Any]:
    product_id = item.get("product_id")
    field = item.get("field")
    value = item.get("value")
    if not isinstance(product_id, int) or product_id <= 0:
        raise ValueError("product_id must be a positive integer")
    if field not in ALLOWED_FIELDS:
        raise ValueError(f"field is not allowed for product {product_id}: {field}")
    if not _positive_number(value):
        raise ValueError(f"value must be a positive number for product {product_id}/{field}")
    if not _non_empty_text(item.get("source_type")):
        raise ValueError(f"source_type is required for product {product_id}/{field}")
    if not _non_empty_text(item.get("source_note")):
        raise ValueError(f"source_note is required for product {product_id}/{field}")
    confidence = item.get("confidence")
    if not _positive_number(confidence) or float(confidence) > 1:
        raise ValueError(f"confidence must be between 0 and 1 for product {product_id}/{field}")
    return {
        "product_id": product_id,
        "field": str(field),
        "value": float(value),
        "unit": str(item.get("unit", "") or "").strip(),
        "confidence": float(confidence),
        "source_type": str(item["source_type"]).strip(),
        "source_note": str(item["source_note"]).strip(),
    }


def _reject_conflicts(repairs: list[dict[str, Any]]) -> None:
    seen: dict[tuple[int, str], float] = {}
    for repair in repairs:
        key = (int(repair["product_id"]), str(repair["field"]))
        value = float(repair["value"])
        if key in seen and abs(seen[key] - value) >= 0.001:
            raise ValueError(f"conflicting repair values for product {key[0]} field {key[1]}")
        seen[key] = value


def _fetch_product(con: sqlite3.Connection, product_id: int) -> sqlite3.Row:
    row = con.execute("select * from collected_products where id = ?", (product_id,)).fetchone()
    if row is None:
        raise ValueError(f"collected product not found: {product_id}")
    return row


def _same_value(current: Any, target: float) -> bool:
    return abs(float(current or 0) - float(target)) < 0.001


def repair_collected_product_facts_from_ai_audit(
    *,
    db_path: Path = DEFAULT_DB_PATH,
    input_path: Path = DEFAULT_INPUT_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    ledger_path: Path = DEFAULT_LEDGER_PATH,
) -> dict[str, Any]:
    """Apply validator-approved AI fact repairs and write a durable audit report."""
    repairs = [_validate_repair(item) for item in _normalise_input(_read_json_file(input_path))]
    _reject_conflicts(repairs)
    results: list[dict[str, Any]] = []

    with sqlite3.connect(db_path) as con:
        con.row_factory = sqlite3.Row
        columns = {str(row[1]) for row in con.execute("pragma table_info(collected_products)").fetchall()}
        missing_columns = {repair["field"] for repair in repairs if repair["field"] not in columns}
        if missing_columns:
            raise ValueError(f"collected_products missing columns: {sorted(missing_columns)}")
        has_updated_at = "updated_at" in columns

        for repair in repairs:
            product_id = int(repair["product_id"])
            field = str(repair["field"])
            value = float(repair["value"])
            before = _fetch_product(con, product_id)
            status = "unchanged" if _same_value(before[field], value) else "applied"
            if status == "applied":
                set_parts = [f"{field} = ?"]
                params: list[Any] = [int(value) if field == "min_order" else value]
                if has_updated_at:
                    set_parts.append("updated_at = ?")
                    params.append(_utc_now())
                params.append(product_id)
                con.execute(f"update collected_products set {', '.join(set_parts)} where id = ?", params)
            after = _fetch_product(con, product_id)
            results.append(
                {
                    "product_id": product_id,
                    "name": str(before["name"] or ""),
                    "field": field,
                    "status": status,
                    "value": int(value) if field == "min_order" else value,
                    "unit": repair["unit"],
                    "confidence": repair["confidence"],
                    "source_type": repair["source_type"],
                    "source_note": repair["source_note"],
                    "before": before[field],
                    "after": after[field],
                }
            )
        con.commit()

    report = {
        "generated_at": _utc_now(),
        "status": "applied" if any(item["status"] == "applied" for item in results) else "unchanged",
        "db_path": str(db_path),
        "input_path": str(input_path),
        "repair_count": len(results),
        "applied_count": sum(1 for item in results if item["status"] == "applied"),
        "unchanged_count": sum(1 for item in results if item["status"] == "unchanged"),
        "repaired_product_ids": sorted({item["product_id"] for item in results if item["status"] == "applied"}),
        "repairs": results,
        "rule": "ai_audited_repairs_require_validator_source_and_no_conflict",
        "rule_plain_zh": "AI 只能先给建议；validator 放行且没有同字段冲突后，才允许写本地 DB。",
        "safety_flags": SAFETY_FLAGS,
        "next_step": "rerun semiauto collection gap report and local import validation",
    }
    _write_json_atomic(output_path, report)
    _append_jsonl(ledger_path, results)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply validated AI fact repairs for collected products.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER_PATH)
    args = parser.parse_args()
    report = repair_collected_product_facts_from_ai_audit(
        db_path=args.db,
        input_path=args.input,
        output_path=args.output,
        ledger_path=args.ledger,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "repair_count": report["repair_count"],
                "applied_count": report["applied_count"],
                "unchanged_count": report["unchanged_count"],
                "repaired_product_ids": report["repaired_product_ids"],
                "output": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
