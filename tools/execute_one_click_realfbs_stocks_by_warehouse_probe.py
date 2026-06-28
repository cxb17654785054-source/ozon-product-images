# -*- coding: utf-8 -*-
"""C9-K.3: realFBS stocks-by-warehouse probe CLI tool (DRY RUN ONLY).

This tool provides CLI interface for running the stocks-by-warehouse probe.
By default, it runs in DRY RUN mode and does NOT make real Ozon API calls.

Usage:
    python tools/execute_one_click_realfbs_stocks_by_warehouse_probe.py
    python tools/execute_one_click_realfbs_stocks_by_warehouse_probe.py --dry-run
    python tools/execute_one_click_realfbs_stocks_by_warehouse_probe.py --authorize "授权执行 C9-K.3 realFBS stocks-by-warehouse 只读探测"

SAFETY:
    - This tool NEVER makes real Ozon API calls by default
    - Requires explicit authorization phrase for any execution
    - Requires explicit --real flag (currently disabled) for real calls
    - All results are MOCK only, not real warehouse_id evidence
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any

# Add parent directory to path for imports
sys.path.insert(0, str(__file__).rsplit("/tools", 1)[0])

from app.services.one_click_realfbs_stocks_by_warehouse_probe_runner import (
    run_stocks_by_warehouse_fbs_probe_dry_run,
    validate_runner_safety,
    get_runner_version,
)
from app.services.one_click_realfbs_stocks_by_warehouse_real_transport import (
    REQUIRED_AUTHORIZATION_PHRASE,
    build_real_transport_skeleton,
)


def main() -> dict[str, Any]:
    """Main function for CLI tool.

    Returns:
        Result dict with probe status
    """
    parser = argparse.ArgumentParser(
        description="C9-K.3: realFBS stocks-by-warehouse probe (DRY RUN ONLY)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Run in dry-run mode (default: True)",
    )
    parser.add_argument(
        "--authorize",
        type=str,
        default=None,
        help="Authorization phrase for probe execution",
    )
    parser.add_argument(
        "--real",
        action="store_true",
        default=False,
        help="Run real probe (DISABLED - will always fail)",
    )
    parser.add_argument(
        "--output",
        type=str,
        choices=["json", "text"],
        default="text",
        help="Output format (default: text)",
    )

    args = parser.parse_args()

    # Check authorization phrase
    if args.authorize is None:
        result = {
            "status": "BLOCKED",
            "reason": "Authorization phrase required. Use --authorize '授权执行 C9-K.3 realFBS stocks-by-warehouse 只读探测'",
            "runner_version": get_runner_version(),
            "actual_ozon_call_made": False,
        }
        if args.output == "json":
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"[BLOCKED] {result['reason']}")
        return result

    # Check authorization phrase matches required phrase
    if args.authorize != REQUIRED_AUTHORIZATION_PHRASE:
        result = {
            "status": "BLOCKED",
            "reason": f"Invalid authorization phrase. Required: '{REQUIRED_AUTHORIZATION_PHRASE}'",
            "runner_version": get_runner_version(),
            "actual_ozon_call_made": False,
        }
        if args.output == "json":
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"[BLOCKED] {result['reason']}")
        return result

    # Check --real flag (currently always disabled)
    if args.real:
        result = {
            "status": "BLOCKED",
            "reason": "Real probe execution is DISABLED. This tool only supports dry-run mode.",
            "runner_version": get_runner_version(),
            "actual_ozon_call_made": False,
            "note": "Real Ozon API calls are not allowed in this version.",
        }
        if args.output == "json":
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"[BLOCKED] {result['reason']}")
        return result

    # Run dry-run probe
    runner_result = run_stocks_by_warehouse_fbs_probe_dry_run(
        authorization_phrase=args.authorize,
    )

    # Validate safety
    safety_validation = validate_runner_safety(runner_result)

    result = {
        "status": "DRY_RUN_COMPLETE",
        "runner_version": get_runner_version(),
        "probe_status": runner_result["probe_status"],
        "actual_ozon_call_made": runner_result["actual_ozon_call_made"],
        "transport_ready": runner_result["transport_ready"],
        "warehouse_id_evidence": runner_result["warehouse_id_evidence"],
        "stock_write_allowed": runner_result["stock_write_allowed"],
        "safety_validation": "PASSED" if safety_validation["valid"] else "FAILED",
        "safety_errors": safety_validation.get("errors", []),
        "note": "This is a DRY RUN. No real Ozon API call was made. Results are MOCK only.",
    }

    if args.output == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"[{result['status']}] Probe status: {result['probe_status']}")
        print(f"  - Transport ready: {result['transport_ready']}")
        print(f"  - Actual Ozon call made: {result['actual_ozon_call_made']}")
        print(f"  - Warehouse ID evidence: {result['warehouse_id_evidence']}")
        print(f"  - Stock write allowed: {result['stock_write_allowed']}")
        print(f"  - Safety validation: {result['safety_validation']}")
        if result['safety_errors']:
            print(f"  - Safety errors: {result['safety_errors']}")
        print(f"\n  NOTE: {result['note']}")

    return result


if __name__ == "__main__":
    result = main()
    sys.exit(0 if result.get("status") == "DRY_RUN_COMPLETE" else 1)
