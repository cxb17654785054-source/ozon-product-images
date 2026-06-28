#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Execute one-time real Ozon read-only probe for Product 38 by product_id.

This script executes C8-C.2 real read probe with user authorization.
Safety constraints:
- Only endpoint: /v3/product/info/list
- Only method: POST
- Only payload: {"product_id": [5178756010]}
- No write operations
- No credentials print
- No raw response save

Usage:
    python tools/execute_one_click_real_read_probe.py

Authorization phrase required:
    授权执行 C8-C.1 product_id 只读探测
"""
import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.services.one_click_real_read_probe_ozon_transport import (
    OneClickRealReadProbeOzonTransport,
    REQUIRED_AUTHORIZATION_PHRASE,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    PRODUCT_38_OZON_PRODUCT_ID,
)


async def main():
    """Execute one-time real Ozon read probe by product_id."""
    print("=" * 60)
    print("C8-C.2 真实 Ozon 只读探测 (product_id 版本)")
    print("=" * 60)
    print()
    print(f"授权确认: {REQUIRED_AUTHORIZATION_PHRASE}")
    print()
    print("目标:")
    print(f"  endpoint: {ALLOWED_ENDPOINT}")
    print(f"  method: {ALLOWED_METHOD}")
    print(f"  payload: {{'product_id': [{PRODUCT_38_OZON_PRODUCT_ID}]}}")
    print()
    print("安全约束:")
    print("  - 只读接口")
    print("  - 单商品查询 (Product 38)")
    print("  - 无写操作")
    print("  - 不保存原始响应")
    print("  - 不打印凭据")
    print("  - 不接受 offer_id payload")
    print()

    # Create transport
    transport = OneClickRealReadProbeOzonTransport()

    # Check credentials
    if not transport.is_configured():
        print("=" * 60)
        print("[FAIL] Ozon API 凭据未配置")
        print("=" * 60)
        print()
        print("请确保以下环境变量已设置:")
        print("  - OZON_CLIENT_ID")
        print("  - OZON_API_KEY")
        print()
        print("或在 .env 文件中配置:")
        print("  ozon_client_id=...")
        print("  ozon_api_key=...")
        print()
        sys.exit(1)

    print("=" * 60)
    print("开始执行 Ozon 只读探测...")
    print("=" * 60)
    print()

    # Execute probe with product_id
    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={"product_id": [PRODUCT_38_OZON_PRODUCT_ID]},
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    # Print summary
    print("=" * 60)
    print("探测结果摘要")
    print("=" * 60)
    print()
    print(f"probe_status: {result['probe_status']}")
    print(f"endpoint: {result['endpoint']}")
    print(f"http_method: {result['http_method']}")
    print(f"read_only_effect: {result['read_only_effect']}")
    print(f"write_effect: {result['write_effect']}")
    print()
    print(f"product_found: {result['product_found']}")
    print(f"identity_matched: {result['identity_matched']}")
    print(f"offer_id: {result['offer_id']}")
    print(f"ozon_product_id: {result['ozon_product_id']}")
    print(f"sku: {result['sku']}")
    print()
    print(f"visible: {result['visible']}")
    print(f"has_stock: {result['has_stock']}")
    print(f"archived: {result['archived']}")
    print()
    print(f"raw_response_persisted: {result['raw_response_persisted']}")
    print(f"write_calls_made: {result['write_calls_made']}")
    print()
    print(f"reason: {result['reason']}")
    print()
    print("=" * 60)

    # Exit based on status
    if result["probe_status"] == "SUCCESS":
        print("[OK] 探测成功")
        if result["identity_matched"]:
            print("[OK] Product 38 身份匹配")
        else:
            print("[WARN] Product 38 身份不匹配")
        sys.exit(0)
    elif result["probe_status"] == "FAILED":
        print("[FAIL] 探测失败")
        sys.exit(1)
    else:
        print("[BLOCK] 探测被阻止")
        sys.exit(2)


if __name__ == "__main__":
    asyncio.run(main())