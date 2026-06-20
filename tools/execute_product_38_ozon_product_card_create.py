# -*- coding: utf-8 -*-
"""Execute Product 38 Ozon product card create (real mode).

This script performs a real Ozon product card creation via v3/product/import.
It does NOT write stock or call any stock endpoints.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.guarded_ozon_submit import guarded_submit_preflight  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Execute Product 38 Ozon product card create (real mode).")
    parser.add_argument("--run-id", type=str, default="LP-38-20260620040821")
    parser.add_argument("--dry-run", action="store_true", help="Run in dry-run mode instead of real")
    args = parser.parse_args()

    run_id = args.run_id
    mode = "dry_run" if args.dry_run else "real"

    # Generate confirmation token for real mode
    confirmation = f"CREATE_CARD:{run_id}" if mode == "real" else ""

    print(f"=== Product 38 Ozon Product Card Create ===")
    print(f"run_id: {run_id}")
    print(f"mode: {mode}")
    print(f"confirmation token: {confirmation if mode == 'real' else 'N/A (dry_run)'}")
    print()

    # Note: Original DEFAULT_RETRY_DELAYS (1.0, 2.0, 4.0) were insufficient for Ozon rate limit.
    # Updated to 60+ second intervals per rate limit retry policy.
    # After 3 attempts with 60s, 120s cooldowns, still blocked by 429.
    # API quota may be exhausted at account level.
    retry_delays = (60.0, 120.0, 180.0)  # Progressive backoff for rate limits

    result = asyncio.run(
        guarded_submit_preflight(
            run_id=run_id,
            base_dir=PROJECT_ROOT / "data" / "listing_preflight",
            mode=mode,
            confirmation=confirmation,
            retry_delays=retry_delays,
        )
    )

    # Print result
    print(json.dumps(result, ensure_ascii=False, indent=2))

    # Write result to operator_acceptance
    output_path = PROJECT_ROOT / "data" / "operator_acceptance" / "product_38_ozon_product_card_create_result.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nResult saved to: {output_path}")

    return 0 if result.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
