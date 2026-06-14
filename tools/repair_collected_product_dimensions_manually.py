# -*- coding: utf-8 -*-
"""Apply audited manual dimension repairs for locally collected 1688 products."""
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
    "manual_dimension_repairs.json"
)
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "manual_dimension_repair_report.json"
)
DIMENSION_FIELDS = ("length_cm", "width_cm", "height_cm")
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
        raise ValueError("manual dimension input must be a list or an object with repairs[]")
    repairs: list[dict[str, Any]] = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"repair item {index} must be an object")
        repairs.append(item)
    return repairs


def _validate_repair(item: dict[str, Any]) -> dict[str, Any]:
    product_id = item.get("product_id")
    if not isinstance(product_id, int) or product_id <= 0:
        raise ValueError("product_id must be a positive integer")
    values: dict[str, float] = {}
    for field in DIMENSION_FIELDS:
        value = item.get(field)
        if not _positive_number(value):
            raise ValueError(f"{field} must be a positive number for product {product_id}")
        values[field] = float(value)
    source_type = item.get("source_type")
    source_note = item.get("source_note")
    if not _non_empty_text(source_type):
        raise ValueError(f"source_type is required for product {product_id}")
    if not _non_empty_text(source_note):
        raise ValueError(f"source_note is required for product {product_id}")
    return {
        "product_id": product_id,
        "values": values,
        "source_type": source_type.strip(),
        "source_note": source_note.strip(),
        "source_image": str(item.get("source_image", "") or "").strip(),
        "source_url": str(item.get("source_url", "") or "").strip(),
    }


def _fetch_product(con: sqlite3.Connection, product_id: int) -> sqlite3.Row:
    row = con.execute("select * from collected_products where id = ?", (product_id,)).fetchone()
    if row is None:
        raise ValueError(f"collected product not found: {product_id}")
    return row


def _row_dimensions(row: sqlite3.Row) -> dict[str, float]:
    return {field: float(row[field] or 0) for field in DIMENSION_FIELDS}


def _same_dimensions(current: dict[str, float], target: dict[str, float]) -> bool:
    return all(abs(float(current[field]) - float(target[field])) < 0.001 for field in DIMENSION_FIELDS)


def repair_collected_product_dimensions_manually(
    *,
    db_path: Path = DEFAULT_DB_PATH,
    input_path: Path = DEFAULT_INPUT_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    """Apply manual dimension repairs and write a durable audit report."""
    validated_repairs = [_validate_repair(item) for item in _normalise_input(_read_json_file(input_path))]
    results: list[dict[str, Any]] = []

    with sqlite3.connect(db_path) as con:
        con.row_factory = sqlite3.Row
        columns = {str(row[1]) for row in con.execute("pragma table_info(collected_products)").fetchall()}
        has_updated_at = "updated_at" in columns
        for repair in validated_repairs:
            product_id = int(repair["product_id"])
            before = _fetch_product(con, product_id)
            before_dimensions = _row_dimensions(before)
            values = repair["values"]
            status = "unchanged" if _same_dimensions(before_dimensions, values) else "applied"
            if status == "applied":
                set_parts = [f"{field} = ?" for field in DIMENSION_FIELDS]
                params: list[Any] = [values[field] for field in DIMENSION_FIELDS]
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
                    "status": status,
                    "values": values,
                    "source_type": repair["source_type"],
                    "source_note": repair["source_note"],
                    "source_image": repair["source_image"],
                    "source_url": repair["source_url"],
                    "before": before_dimensions,
                    "after": _row_dimensions(after),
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
        "repaired_product_ids": [item["product_id"] for item in results if item["status"] == "applied"],
        "repairs": results,
        "rule": "manual_dimensions_require_audited_source",
        "rule_plain_zh": "人工补尺寸可以用，但必须有来源说明；重复执行相同补录不会制造新进度。",
        "safety_flags": SAFETY_FLAGS,
        "next_step": "rerun semiauto collection gap report and local import validation",
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply audited manual dimension repairs for collected products.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    report = repair_collected_product_dimensions_manually(
        db_path=args.db,
        input_path=args.input,
        output_path=args.output,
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
