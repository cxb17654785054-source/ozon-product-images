# -*- coding: utf-8 -*-
"""Build Product 38 listing preflight package (local only, read-only DB)."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.listing_preflight import build_preflight_attempt_package  # noqa: E402
from tools.run_operator_acceptance import _product_from_mapping  # noqa: E402


AUTHORIZED_PRODUCT_ID = 38
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "ozon.db"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "listing_preflight"


def _fetch_product_row(db_path: Path, product_id: int) -> dict[str, Any]:
    if product_id != AUTHORIZED_PRODUCT_ID:
        raise ValueError("This script only supports --product-id 38")
    if not db_path.exists():
        raise ValueError(f"DB not found: {db_path}")
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    row = con.execute("select * from collected_products where id = ?", (product_id,)).fetchone()
    con.close()
    if row is None:
        raise ValueError(f"Product {product_id} not found in collected_products")
    return {key: row[key] for key in row.keys()}


def build_product_38_preflight_package(
    db_path: Path = DEFAULT_DB_PATH,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    product_id: int = AUTHORIZED_PRODUCT_ID,
) -> dict[str, Any]:
    row = _fetch_product_row(db_path, product_id)
    product = _product_from_mapping(row, product_id)
    result = build_preflight_attempt_package(product, output_dir)

    return {
        "product_id": product_id,
        "run_id": result.run_id,
        "package_dir": str(result.package_dir),
        "ready_for_dry_run": result.report.get("ready_for_dry_run", False),
        "ready_for_high_quality_submit": result.report.get("ready_for_high_quality_submit", False),
        "payload_generated": result.report.get("payload_generated", False),
        "score": result.report.get("score", 0),
        "quality_level": result.report.get("quality_level", "UNKNOWN"),
        "blockers": result.report.get("blockers", []),
        "warnings": result.report.get("warnings", []),
        "vision_evidence_recognized": result.report.get("vision_evidence_recognized", False),
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "safety_scope": {
            "db_access": "read_only_single_row",
            "sql_scope": "select * from collected_products where id = ?",
            "collection_images_read": True,
            "vision_report_read": True,
            "manual_selection_json_read": True,
            "image_files_read": False,
            "ozon_api_called": False,
            "db_write_performed": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Product 38 listing preflight package.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--product-id", type=int, required=True)
    args = parser.parse_args()

    if args.product_id != AUTHORIZED_PRODUCT_ID:
        raise ValueError("This script only supports --product-id 38")

    report = build_product_38_preflight_package(
        db_path=args.db,
        output_dir=args.output_dir,
        product_id=args.product_id,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())