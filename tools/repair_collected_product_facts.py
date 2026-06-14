# -*- coding: utf-8 -*-
"""Apply audited local repairs for collected 1688 product logistics facts."""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "data/ozon.db"
DEFAULT_REPORT_DIR = PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609"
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


def _positive_number(value: float) -> bool:
    return value > 0


def _read_row(con: sqlite3.Connection, product_id: int) -> sqlite3.Row:
    con.row_factory = sqlite3.Row
    row = con.execute(
        """
        select id, name, price_cny, weight_g, length_cm, width_cm, height_cm,
               supplier, url_1688, main_image
        from collected_products
        where id = ?
        """,
        (product_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"collected product not found: {product_id}")
    return row


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {key: row[key] for key in row.keys()}


def repair_collected_product_facts(
    *,
    db_path: Path,
    product_id: int,
    weight_g: float,
    length_cm: float,
    width_cm: float,
    height_cm: float,
    evidence_note: str,
    output: Path,
) -> dict[str, Any]:
    """Patch missing logistics facts for one local collected product and write an audit report."""
    if not all(_positive_number(value) for value in (weight_g, length_cm, width_cm, height_cm)):
        raise ValueError("weight_g, length_cm, width_cm, and height_cm must all be positive")
    if not evidence_note.strip():
        raise ValueError("evidence_note is required")

    with sqlite3.connect(db_path) as con:
        before = _read_row(con, product_id)
        con.execute(
            """
            update collected_products
            set weight_g = ?, length_cm = ?, width_cm = ?, height_cm = ?, updated_at = ?
            where id = ?
            """,
            (weight_g, length_cm, width_cm, height_cm, _utc_now(), product_id),
        )
        after = _read_row(con, product_id)
        con.commit()

    report = {
        "generated_at": _utc_now(),
        "status": "local_collected_product_facts_repaired",
        "db_path": str(db_path),
        "product_id": product_id,
        "evidence_note": evidence_note.strip(),
        "before": _row_to_dict(before),
        "after": _row_to_dict(after),
        "repair_values": {
            "weight_g": weight_g,
            "length_cm": length_cm,
            "width_cm": width_cm,
            "height_cm": height_cm,
        },
        "safety_flags": SAFETY_FLAGS,
        "next_step": (
            "rerun tools/build_semiauto_new_candidate_intake_from_collection.py and "
            "tools/validate_semiauto_new_candidate_input.py"
        ),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Repair local collected product logistics facts.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--product-id", type=int, required=True)
    parser.add_argument("--weight-g", type=float, required=True)
    parser.add_argument("--length-cm", type=float, required=True)
    parser.add_argument("--width-cm", type=float, required=True)
    parser.add_argument("--height-cm", type=float, required=True)
    parser.add_argument("--evidence-note", required=True)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    output = args.output or DEFAULT_REPORT_DIR / f"collected_product_{args.product_id}_fact_repair_report.json"
    report = repair_collected_product_facts(
        db_path=args.db,
        product_id=args.product_id,
        weight_g=args.weight_g,
        length_cm=args.length_cm,
        width_cm=args.width_cm,
        height_cm=args.height_cm,
        evidence_note=args.evidence_note,
        output=output,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "product_id": report["product_id"],
                "repair_values": report["repair_values"],
                "output": str(output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
