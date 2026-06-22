# -*- coding: utf-8 -*-
"""Prepare or execute the Product 38 minimum stock update via v2/products/stocks."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.ozon_api import OzonAPIClient  # noqa: E402

LOCAL_PRODUCT_ID = 38
OFFER_ID = "PLATFORM-38"
OZON_PRODUCT_ID = 5178756010
SKU = "4805980873"
TARGET_STOCK = 1
ENDPOINT = "v2/products/stocks"
OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "operator_acceptance"
    / "product_38_min_stock_v2_result.json"
)


def build_product_38_min_stock_payload(warehouse_id: int) -> dict[str, list[dict[str, Any]]]:
    if not isinstance(warehouse_id, int) or warehouse_id <= 0:
        raise ValueError("warehouse_id must be a positive integer")
    return {
        "stocks": [
            {
                "offer_id": OFFER_ID,
                "product_id": OZON_PRODUCT_ID,
                "stock": TARGET_STOCK,
                "warehouse_id": warehouse_id,
            }
        ]
    }


def validate_product_38_min_stock_payload(payload: dict[str, Any]) -> None:
    stocks = payload.get("stocks")
    if not isinstance(stocks, list) or len(stocks) != 1:
        raise ValueError("stocks.length must be 1")
    item = stocks[0]
    if not isinstance(item, dict):
        raise ValueError("stocks[0] must be an object")
    expected = {
        "offer_id": OFFER_ID,
        "product_id": OZON_PRODUCT_ID,
        "stock": TARGET_STOCK,
    }
    for key, value in expected.items():
        if item.get(key) != value:
            raise ValueError(f"stocks[0].{key} must be {value!r}")
    if not isinstance(item.get("warehouse_id"), int) or item["warehouse_id"] <= 0:
        raise ValueError("stocks[0].warehouse_id must be a positive integer")


def build_plan(warehouse_id: int, execute: bool) -> dict[str, Any]:
    return {
        "stock_endpoint_diagnosis_complete": True,
        "stock_test_only": True,
        "dry_run": not execute,
        "would_call_ozon_stock_api": execute,
        "would_call_ozon_product_create_api": False,
        "would_call_ozon_image_import_api": False,
        "would_call_ozon_price_api": False,
        "would_process_batch": False,
        "endpoint": ENDPOINT,
        "product_id": LOCAL_PRODUCT_ID,
        "offer_id": OFFER_ID,
        "ozon_product_id": OZON_PRODUCT_ID,
        "sku": SKU,
        "stock": TARGET_STOCK,
        "warehouse_id": warehouse_id,
        "stocks_length": 1,
    }


async def execute_product_38_min_stock_v2(*, warehouse_id: int, execute: bool) -> dict[str, Any]:
    payload = build_product_38_min_stock_payload(warehouse_id)
    validate_product_38_min_stock_payload(payload)
    plan = build_plan(warehouse_id, execute)
    result: dict[str, Any] = {
        "plan": plan,
        "endpoint": ENDPOINT,
        "payload": payload,
        "ozon_write_performed": False,
        "safety": {
            "product_create_performed": False,
            "image_import_performed": False,
            "price_update_performed": False,
            "batch_performed": False,
            "other_products_processed": False,
            "only_product_38": True,
            "only_offer_id_platform_38": True,
            "only_ozon_product_id_5178756010": True,
            "only_sku_4805980873": True,
            "only_stock_1": True,
        },
    }
    if execute:
        client = OzonAPIClient()
        result["ozon_response"] = await client.update_stocks_v2(payload["stocks"])
        result["ozon_write_performed"] = True
    else:
        result["ozon_response"] = None
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Product 38 minimum stock update via v2/products/stocks.")
    parser.add_argument("--warehouse-id", type=int, required=True)
    parser.add_argument("--execute", action="store_true", help="Perform the real stock write.")
    args = parser.parse_args()

    result = asyncio.run(
        execute_product_38_min_stock_v2(
            warehouse_id=args.warehouse_id,
            execute=args.execute,
        )
    )
    print(json.dumps(result["plan"], ensure_ascii=False, indent=2))
    print(json.dumps(result["payload"], ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nResult saved to: {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

