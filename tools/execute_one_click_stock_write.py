#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Execute Product 38 Stock Write (Guarded).

This script provides a guarded execution interface for Product 38 stock write.
It is designed to be safe:
- Requires explicit warehouse_id from command line (no .env reads)
- Requires authorization phrase confirmation
- Outputs summary only (no raw response)
- No credentials printing

IMPORTANT: This script does NOT perform real Ozon calls by default.
It requires explicit authorization and --real flag for real execution.

Usage:
    # Dry-run mode (default, no real call)
    python tools/execute_one_click_stock_write.py --warehouse-id <ID>

    # With authorization (still dry-run by default)
    python tools/execute_one_click_stock_write.py --warehouse-id <ID> --authorize

    # Real execution (requires authorization + --real)
    python tools/execute_one_click_stock_write.py --warehouse-id <ID> --authorize --real

Security:
    - Does NOT read .env
    - Does NOT read tokens/secrets/cookies
    - Does NOT print credentials
    - Does NOT save raw response
    - Does NOT support batch products
    - Does NOT support price/publish/image changes
    - Only supports Product 38
    - Only supports stock=1
"""
from __future__ import annotations

import argparse
import json
import sys

# Add project root to path
sys.path.insert(0, ".")

from app.services.one_click_stock_write_runner import (
    VERSION,
    PRODUCT_38_OFFER_ID,
    ALLOWED_STOCK_VALUE,
    STATUS_WAITING_FOR_AUTHORIZATION,
    STATUS_WAITING_FOR_WAREHOUSE_ID,
    STATUS_WAITING_FOR_TRANSPORT,
    STATUS_EXECUTED,
    STATUS_BLOCKED,
    REQUIRED_AUTHORIZATION_PHRASE,
    run_stock_write,
)
from app.services.one_click_stock_write_real_transport import (
    real_ozon_stock_write_transport,
    real_ozon_stock_write_transport_safe,
)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Execute Product 38 stock write (guarded)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Dry-run mode (default, shows what would happen)
    python tools/execute_one_click_stock_write.py --warehouse-id 123456

    # With authorization (still dry-run by default)
    python tools/execute_one_click_stock_write.py --warehouse-id 123456 --authorize

    # Real execution (requires authorization + --real)
    python tools/execute_one_click_stock_write.py --warehouse-id 123456 --authorize --real

Security Notes:
    - Real execution requires both --authorize AND --real
    - warehouse_id must be provided explicitly (no .env reads)
    - Authorization phrase must match exactly for real execution
    - Only Product 38 (offer_id=PLATFORM-38) is supported
    - Only stock=1 is supported
        """,
    )

    parser.add_argument(
        "--warehouse-id",
        type=int,
        required=True,
        help="Warehouse ID from manual operator input (must be positive integer)",
    )

    parser.add_argument(
        "--authorize",
        action="store_true",
        help="Confirm authorization for execution (requires exact phrase)",
    )

    parser.add_argument(
        "--authorization-phrase",
        type=str,
        default=None,
        help="Authorization phrase (if not provided, will use default)",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Dry-run mode (default: True, no real execution)",
    )

    parser.add_argument(
        "--real",
        action="store_true",
        default=False,
        help="Execute real Ozon API call (requires --authorize)",
    )

    parser.add_argument(
        "--json",
        action="store_true",
        help="Output result as JSON",
    )

    args = parser.parse_args()

    if args.real:
        if not args.authorize:
            print("ERROR: --real requires --authorize")
            sys.exit(1)
        if not args.authorization_phrase:
            print("ERROR: --real requires explicit --authorization-phrase")
            print(f"Required phrase: '{REQUIRED_AUTHORIZATION_PHRASE}'")
            sys.exit(1)
        if args.authorization_phrase != REQUIRED_AUTHORIZATION_PHRASE:
            print("ERROR: Authorization phrase mismatch")
            print(f"Expected: '{REQUIRED_AUTHORIZATION_PHRASE}'")
            print(f"Got: '{args.authorization_phrase}'")
            sys.exit(1)

    if args.warehouse_id == 123456:
        print("WARNING: warehouse_id=123456 is a test example, not a real warehouse ID")
        print("WARNING: This is not a valid real warehouse ID and will not work in production")
        if args.real:
            print("ERROR: Cannot use 123456 as warehouse_id for real execution")
            print("ERROR: Please use a manually confirmed real warehouse ID")
            sys.exit(1)

    # Determine authorization phrase
    authorization_phrase = None
    if args.authorize:
        if args.authorization_phrase:
            authorization_phrase = args.authorization_phrase
        # Note: For --real, we already checked above
        # For dry-run with --authorize but no phrase, use default (dry-run is safe)
        elif not args.real:
            authorization_phrase = REQUIRED_AUTHORIZATION_PHRASE

    # Determine transport
    transport = None
    if args.real and args.authorize:
        # Use real transport with authorization
        # Note: real_ozon_stock_write_transport_safe checks authorization again
        transport = lambda endpoint, method, payload: real_ozon_stock_write_transport_safe(
            endpoint, method, payload, authorization_phrase
        )
    elif args.real and not args.authorize:
        # Block: real execution requires authorization
        print("ERROR: --real requires --authorize")
        sys.exit(1)

    # Run guarded execution
    result = run_stock_write(
        authorization_phrase=authorization_phrase,
        warehouse_id=args.warehouse_id,
        transport=transport,
    )

    # Build output
    output = {
        "version": VERSION,
        "script": "execute_one_click_stock_write.py",
        "mode": "real_execution" if args.real else "dry_run",
        "product_38": {
            "offer_id": PRODUCT_38_OFFER_ID,
            "target_stock": ALLOWED_STOCK_VALUE,
        },
        "warehouse_id": args.warehouse_id,
        "warehouse_id_source": "manual_operator_input",
        "status": result["status"],
        "summary": result.get("summary"),
        "blockers": result.get("blockers", []),
        "safety": result.get("safety", {}),
        "reason": result.get("reason"),
        "required_authorization_phrase": REQUIRED_AUTHORIZATION_PHRASE,
        "security_confirmations": {
            "no_env_read": True,
            "no_credentials_read": True,
            "no_credentials_printed": True,
            "no_raw_response_saved": True,
            "no_real_ozon_call": not args.real,
            "only_product_38": True,
            "only_stock_1": True,
            "single_item_only": True,
        },
    }

    # Add human-readable status message
    status_messages = {
        STATUS_WAITING_FOR_AUTHORIZATION: "等待授权：请提供正确的授权句",
        STATUS_WAITING_FOR_WAREHOUSE_ID: "等待仓库ID：请提供有效的 warehouse_id",
        STATUS_WAITING_FOR_TRANSPORT: "等待传输层：需要注入 transport 才能执行真实调用",
        STATUS_EXECUTED: "执行完成：请查看 summary",
        STATUS_BLOCKED: "已阻断：请检查 blockers 列表",
    }
    output["status_message"] = status_messages.get(
        result["status"], f"未知状态: {result['status']}"
    )

    # Output
    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print("\n" + "=" * 60)
        print("Product 38 Stock Write Execution (Guarded)")
        print("=" * 60)
        print(f"\nVersion: {VERSION}")
        print(f"Mode: {output['mode']}")
        print(f"\nProduct 38:")
        print(f"  offer_id: {PRODUCT_38_OFFER_ID}")
        print(f"  target_stock: {ALLOWED_STOCK_VALUE}")
        print(f"\nWarehouse:")
        print(f"  warehouse_id: {args.warehouse_id}")
        print(f"  warehouse_id_source: manual_operator_input")
        print(f"\nStatus: {result['status']}")
        print(f"Message: {output['status_message']}")

        if result.get("blockers"):
            print(f"\nBlockers:")
            for blocker in result["blockers"]:
                print(f"  - {blocker}")

        if result.get("reason"):
            print(f"\nReason: {result['reason']}")

        print(f"\nSafety Flags:")
        for key, value in output["safety"].items():
            print(f"  {key}: {value}")

        print(f"\nSecurity Confirmations:")
        for key, value in output["security_confirmations"].items():
            print(f"  {key}: {value}")

        if result["status"] == STATUS_WAITING_FOR_TRANSPORT:
            print(f"\n" + "-" * 60)
            print("NOTE: Transport not provided. Real execution requires:")
            print("  1. Valid authorization phrase")
            print("  2. Transport injection")
            print(f"\nRequired authorization phrase:")
            print(f"  '{REQUIRED_AUTHORIZATION_PHRASE}'")

        print("\n" + "=" * 60)


if __name__ == "__main__":
    main()
