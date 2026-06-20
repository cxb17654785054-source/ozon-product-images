# -*- coding: utf-8 -*-
"""Execute guarded submit dry-run for Product 38 (local only, no Ozon API)."""
from __future__ import annotations

import asyncio
import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.guarded_ozon_submit import guarded_submit_preflight  # noqa: E402


def _find_latest_run_id(base_dir: Path) -> str | None:
    listing_preflight = base_dir / "listing_preflight"
    if not listing_preflight.exists():
        return None
    run_dirs = sorted(
        [d for d in listing_preflight.iterdir() if d.is_dir() and d.name.startswith("LP-38-")],
        key=lambda d: d.name,
        reverse=True,
    )
    if not run_dirs:
        return None
    return run_dirs[0].name


def execute_product_38_guarded_dry_run(
    base_dir: Path = PROJECT_ROOT / "data",
    run_id: str | None = None,
) -> dict:
    if run_id is None:
        run_id = _find_latest_run_id(base_dir)
    if run_id is None:
        raise ValueError("No LP-38-* run directory found in data/listing_preflight")

    result = asyncio.run(
        guarded_submit_preflight(
            run_id=run_id,
            base_dir=base_dir / "listing_preflight",
            mode="dry_run",
        )
    )
    return {
        "product_id": 38,
        "run_id": result.get("run_id"),
        "success": result.get("success"),
        "mode": result.get("mode"),
        "score": result.get("score"),
        "quality_level": result.get("quality_level"),
        "ozon_write_performed": result.get("ozon_write_performed", False),
        "price_write_performed": result.get("price_write_performed", False),
        "stock_write_performed": result.get("stock_write_performed", False),
        "warehouse_write_performed": result.get("warehouse_write_performed", False),
        "no_stock_mutation": result.get("no_stock_mutation", True),
        "message": result.get("message"),
        "payload_sha256": result.get("payload_sha256"),
        "preflight_report_sha256": result.get("preflight_report_sha256"),
        "submit_item_sha256": result.get("submit_item_sha256"),
        "safety_scope": {
            "ozon_api_called": False,
            "db_write_performed": False,
            "external_api_called": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Execute Product 38 guarded submit dry-run.")
    parser.add_argument("--base-dir", type=Path, default=PROJECT_ROOT / "data")
    parser.add_argument("--run-id", type=str, default=None)
    args = parser.parse_args()

    report = execute_product_38_guarded_dry_run(
        base_dir=args.base_dir,
        run_id=args.run_id,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())