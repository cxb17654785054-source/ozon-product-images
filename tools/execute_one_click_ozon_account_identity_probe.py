#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Execute Ozon Account Identity Probe (Read-Only).

This script provides a read-only probe for Ozon account identity confirmation.
It is designed to be safe:
- Only calls read-only endpoints
- Never writes to any endpoint
- Never persists raw response
- Never prints credentials

Usage:
    # Basic probe
    python tools/execute_one_click_ozon_account_identity_probe.py

    # With UI observed seller ID for comparison
    python tools/execute_one_click_ozon_account_identity_probe.py --ui-seller-id 4269285

    # With API error company ID for comparison
    python tools/execute_one_click_ozon_account_identity_probe.py --api-error-company-id 5089931

    # JSON output
    python tools/execute_one_click_ozon_account_identity_probe.py --json

Security:
    - Does NOT call write endpoints
    - Does NOT read tokens/secrets/cookies
    - Does NOT print credentials
    - Does NOT save raw response
    - Only probes account identity and warehouse list
"""
from __future__ import annotations

import argparse
import json
import sys

# Add project root to path
sys.path.insert(0, ".")

from app.services.one_click_ozon_account_identity_probe import (
    VERSION,
    run_ozon_account_identity_probe,
)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Execute Ozon Account Identity Probe (Read-Only)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Basic probe
    python tools/execute_one_click_ozon_account_identity_probe.py

    # With UI observed seller ID for comparison
    python tools/execute_one_click_ozon_account_identity_probe.py --ui-seller-id 4269285

    # With API error company ID for comparison
    python tools/execute_one_click_ozon_account_identity_probe.py --api-error-company-id 5089931

    # JSON output
    python tools/execute_one_click_ozon_account_identity_probe.py --json

Security Notes:
    - This script only calls read-only endpoints
    - It does NOT perform any write operations
    - It does NOT print credentials
    - It does NOT save raw response
        """,
    )

    parser.add_argument(
        "--ui-seller-id",
        type=str,
        default=None,
        help="Seller ID observed from Ozon Seller UI (for comparison)",
    )

    parser.add_argument(
        "--api-error-company-id",
        type=str,
        default=None,
        help="Company ID from API error message (for comparison)",
    )

    parser.add_argument(
        "--json",
        action="store_true",
        help="Output result as JSON",
    )

    args = parser.parse_args()

    # Run probe
    result = run_ozon_account_identity_probe(
        ui_observed_seller_id=args.ui_seller_id,
        api_error_company_id=args.api_error_company_id,
    )

    # Output
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("\n" + "=" * 60)
        print("Ozon Account Identity Probe (Read-Only)")
        print("=" * 60)
        print(f"\nVersion: {VERSION}")
        print(f"Probe Status: {result['probe_status']}")
        print(f"Read-Only Effect: {result['read_only_effect']}")
        print(f"Write Effect: {result['write_effect']}")

        # Seller info
        seller_probe = result.get("seller_probe", {})
        if seller_probe.get("probe_status") == "SUCCESS":
            print(f"\nSeller Info:")
            print(f"  Seller Name: {seller_probe.get('seller_name', 'N/A')}")
            print(f"  Company ID: {seller_probe.get('company_id', 'N/A')}")
            print(f"  Client ID (masked): {seller_probe.get('client_id_masked', 'N/A')}")
        else:
            print(f"\nSeller Info: FAILED - {seller_probe.get('error', 'Unknown error')}")

        # Warehouse list
        warehouse_probe = result.get("warehouse_probe", {})
        if warehouse_probe.get("probe_status") == "SUCCESS":
            warehouses = warehouse_probe.get("warehouses", [])
            print(f"\nWarehouse List:")
            print(f"  Count: {len(warehouses)}")
            for wh in warehouses:
                print(f"    - ID: {wh.get('warehouse_id')}, Name: {wh.get('name', 'N/A')}")
        else:
            print(f"\nWarehouse List: FAILED - {warehouse_probe.get('error', 'Unknown error')}")

        # Identity consistency
        print(f"\nIdentity Consistency:")
        print(f"  UI Observed Seller ID: {result.get('ui_observed_seller_id', 'N/A')}")
        print(f"  API Error Company ID: {result.get('api_error_company_id', 'N/A')}")
        print(f"  Status: {result.get('identity_consistency_status', 'N/A')}")

        # Recommended next step
        print(f"\nRecommended Next Step:")
        print(f"  {result.get('recommended_next_step', 'N/A')}")

        # Safety confirmations
        print(f"\nSafety Confirmations:")
        print(f"  read_only_effect: {result.get('read_only_effect')}")
        print(f"  write_effect: {result.get('write_effect')}")
        print(f"  credentials_printed: {result.get('credentials_printed')}")
        print(f"  raw_response_persisted: {result.get('raw_response_persisted')}")

        print("\n" + "=" * 60)


if __name__ == "__main__":
    main()
