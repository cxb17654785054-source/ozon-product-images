#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Execute Ozon Shop Identity Guard (Read-Only).

This script provides a guard that blocks stock write if API credentials
don't match the expected UI shop.

Usage:
    # Basic guard check
    python tools/execute_one_click_ozon_shop_identity_guard.py

    # With expected shop info
    python tools/execute_one_click_ozon_shop_identity_guard.py --shop-name LY --seller-id 4269285

    # JSON output
    python tools/execute_one_click_ozon_shop_identity_guard.py --json

Security:
    - Only calls read-only endpoints
    - Never writes to any endpoint
    - Never prints credentials
    - Never saves raw response
    - Blocks all write if shop mismatch
"""
from __future__ import annotations

import argparse
import json
import sys

# Add project root to path
sys.path.insert(0, ".")

from app.services.one_click_ozon_shop_identity_guard import (
    VERSION,
    run_shop_identity_guard,
)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Execute Ozon Shop Identity Guard (Read-Only)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Basic guard check
    python tools/execute_one_click_ozon_shop_identity_guard.py

    # With expected shop info
    python tools/execute_one_click_ozon_shop_identity_guard.py --shop-name LY --seller-id 4269285

    # JSON output
    python tools/execute_one_click_ozon_shop_identity_guard.py --json

Security Notes:
    - This script only calls read-only endpoints
    - It does NOT perform any write operations
    - It does NOT print credentials
    - It does NOT save raw response
    - It blocks all write operations if shop mismatch
        """,
    )

    parser.add_argument(
        "--shop-name",
        type=str,
        default="LY",
        help="Expected UI shop name (default: LY)",
    )

    parser.add_argument(
        "--seller-id",
        type=str,
        default="4269285",
        help="Expected UI seller ID (default: 4269285)",
    )

    parser.add_argument(
        "--json",
        action="store_true",
        help="Output result as JSON",
    )

    args = parser.parse_args()

    # Run guard
    result = run_shop_identity_guard(
        expected_ui_shop_name=args.shop_name,
        expected_ui_seller_id=args.seller_id,
    )

    # Output
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("\n" + "=" * 60)
        print("Ozon Shop Identity Guard (Read-Only)")
        print("=" * 60)
        print(f"\nVersion: {VERSION}")
        print(f"Mode: {result['mode']}")
        print(f"Read-Only Effect: {result['read_only_effect']}")
        print(f"Write Effect: {result['write_effect']}")

        print(f"\nExpected Shop:")
        print(f"  Shop Name: {result['expected_ui_shop_name']}")
        print(f"  Seller ID: {result['expected_ui_seller_id']}")

        print(f"\nAPI Credentials:")
        print(f"  Client ID (masked): {result['api_client_id_masked']}")
        print(f"  Company ID: {result['api_company_id']}")
        print(f"  Seller Name: {result['api_seller_name']}")

        print(f"\nWarehouse Status:")
        print(f"  Visible Count: {result['warehouse_list_count']}")
        warehouses = result.get('warehouses_summary', [])
        if warehouses:
            print(f"  Warehouses:")
            for wh in warehouses[:5]:  # Show max 5
                print(f"    - ID: {wh.get('warehouse_id')}, Name: {wh.get('name', 'N/A')}")

        print(f"\nProduct 38 Status:")
        print(f"  Visible by API: {result['product_38_visible_by_api']}")
        print(f"  offer_id Matched: {result['product_38_offer_id_matched']}")
        print(f"  ozon_product_id Matched: {result['product_38_ozon_product_id_matched']}")

        print(f"\nIdentity Consistency:")
        print(f"  Status: {result['identity_consistency_status']}")
        print(f"  Write Allowed: {result['write_allowed']}")
        print(f"  Final Decision: {result['final_decision']}")

        if result.get('blockers'):
            print(f"\nBlockers:")
            for blocker in result['blockers']:
                print(f"  - {blocker}")

        print(f"\nNext Step:")
        print(f"  {result['next_step']}")

        print(f"\nSafety Confirmations:")
        print(f"  read_only_effect: {result['read_only_effect']}")
        print(f"  write_effect: {result['write_effect']}")
        print(f"  credentials_printed: {result['credentials_printed']}")
        print(f"  raw_response_persisted: {result['raw_response_persisted']}")

        print("\n" + "=" * 60)


if __name__ == "__main__":
    main()