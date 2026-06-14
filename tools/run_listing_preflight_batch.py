# -*- coding: utf-8 -*-
"""Run local listing preflight attempts for DB-backed collected products."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.models.collected_product import CollectedProduct  # noqa: E402
from app.services.listing_preflight import build_preflight_attempt_package  # noqa: E402
from tools.run_operator_acceptance import _product_from_mapping  # noqa: E402


def _load_products(db_path: Path, product_ids: list[int] | None, limit: int) -> list[CollectedProduct]:
    if not db_path.exists() or db_path.stat().st_size == 0:
        return []
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        if product_ids:
            placeholders = ",".join("?" for _ in product_ids)
            rows = con.execute(
                f"select * from collected_products where id in ({placeholders}) order by id",
                tuple(product_ids),
            ).fetchall()
        else:
            rows = con.execute("select * from collected_products order by id limit ?", (limit,)).fetchall()
    finally:
        con.close()
    return [_product_from_mapping(dict(row), 200000 + idx) for idx, row in enumerate(rows)]


def _batch_item(product: CollectedProduct, output_dir: Path) -> dict[str, Any]:
    result = build_preflight_attempt_package(product, output_dir)
    return {
        "product_id": product.id,
        "run_id": result.run_id,
        "package_dir": str(result.package_dir),
        "ready_for_dry_run": result.report.get("ready_for_dry_run", False),
        "ready_for_high_quality_submit": result.report.get("ready_for_high_quality_submit", False),
        "payload_generated": result.report.get("payload_generated", False),
        "blockers": result.report.get("blockers", []),
        "vision_evidence_recognized": result.report.get("vision_evidence_recognized", False),
        "vision_evidence": result.report.get("vision_evidence"),
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
    }


def run_listing_preflight_batch(
    product_ids: list[int] | None = None,
    db_path: str | Path = PROJECT_ROOT / "data" / "ozon.db",
    output_dir: str | Path = PROJECT_ROOT / "data" / "listing_preflight",
    batch_output_dir: str | Path | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    batch_run_id = f"LPB-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
    batch_path = Path(batch_output_dir) if batch_output_dir else PROJECT_ROOT / "data" / "listing_preflight_batch" / batch_run_id
    batch_path.mkdir(parents=True, exist_ok=True)

    products = _load_products(Path(db_path), product_ids, limit)
    items = [_batch_item(product, output_path) for product in products]
    report = {
        "batch_run_id": batch_run_id,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "db_path": str(db_path),
        "product_ids": [item["product_id"] for item in items],
        "product_count": len(items),
        "ready_for_dry_run_count": sum(1 for item in items if item["ready_for_dry_run"]),
        "blocked_count": sum(1 for item in items if item["blockers"]),
        "items": items,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
    }
    report_path = batch_path / "batch_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["batch_report_path"] = str(report_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run DB-backed local listing preflight batch.")
    parser.add_argument("--db", type=Path, default=PROJECT_ROOT / "data" / "ozon.db")
    parser.add_argument("--product-ids", nargs="*", type=int, default=None)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "data" / "listing_preflight")
    parser.add_argument(
        "--batch-output-dir",
        type=Path,
        default=None,
        help="Optional exact directory for batch_report.json.",
    )
    args = parser.parse_args()

    report = run_listing_preflight_batch(
        product_ids=args.product_ids,
        db_path=args.db,
        output_dir=args.output_dir,
        batch_output_dir=args.batch_output_dir,
        limit=args.limit,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
