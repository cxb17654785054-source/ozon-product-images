#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Execute one-time read-only warehouse list probe for C9-H.

This script prepares C9-H read-only warehouse list probe.
Safety constraints:
- Only endpoint: /v2/warehouse/list
- Only method: POST
- Only payload: {} (empty)
- No write operations
- No credentials print
- No raw response save

Default mode is dry-run (no real Ozon call).

Usage:
    # Dry-run (default)
    python tools/execute_one_click_warehouse_list_read_probe.py

    # Try real mode (will be blocked due to missing --authorize or --authorization-phrase)
    python tools/execute_one_click_warehouse_list_read_probe.py --real

    # Full authorization (future C9-H.2, currently blocked due to no real transport)
    python tools/execute_one_click_warehouse_list_read_probe.py \
        --real \
        --authorize \
        --authorization-phrase "授权执行 C9-H warehouse list 只读探测" \
        --json

Authorization phrase required for real mode:
    授权执行 C9-H warehouse list 只读探测

Blocked authorization phrases:
    授权执行 C9-B Product 38 stock=1 真实库存写入
    授权执行 C8-C.4 offer_id 只读探测
    授权执行 C8-C.1 product_id 只读探测

Requirements for real mode (all three required):
    1. --real flag
    2. --authorize flag
    3. --authorization-phrase with correct phrase
"""
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.services.one_click_warehouse_list_read_probe_transport import (
    build_warehouse_list_read_probe_transport,
    get_required_authorization_phrase,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    FORBIDDEN_AUTHORIZATION_PHRASES,
)

from app.services.one_click_warehouse_list_read_probe_runner import (
    build_warehouse_list_read_probe_runner,
    validate_runner_safety,
    VERSION as RUNNER_VERSION,
)


def main():
    """Execute warehouse list read probe (dry-run by default)."""
    import argparse

    parser = argparse.ArgumentParser(description="C9-H warehouse list read-only probe")
    parser.add_argument(
        "--real",
        action="store_true",
        help="Try real mode (requires --authorize and --authorization-phrase)",
    )
    parser.add_argument(
        "--authorize",
        action="store_true",
        help="Authorize real mode (requires --real and correct --authorization-phrase)",
    )
    parser.add_argument(
        "--authorization-phrase",
        type=str,
        default=None,
        help="Authorization phrase (required for real mode)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output as JSON (future use)",
    )
    args = parser.parse_args()

    # Determine mode
    mode = "real" if args.real else "dry_run"

    print("=" * 60)
    print("C9-H 仓库列表只读探测准备")
    print("=" * 60)
    print()
    print(f"Runner 版本: {RUNNER_VERSION}")
    print(f"模式: {mode}")
    print(f"授权开关: {args.authorize}")
    print()
    print("目标:")
    print(f"  endpoint: {ALLOWED_ENDPOINT}")
    print(f"  method: {ALLOWED_METHOD}")
    print(f"  payload: {} (空)")
    print()
    print("安全约束:")
    print("  - 只读接口")
    print("  - 空 payload (无 product-specific 字段)")
    print("  - 无写操作")
    print("  - 不保存原始响应")
    print("  - 不打印凭据")
    print()
    print("授权短语:")
    print(f"  正确: '{get_required_authorization_phrase()}'")
    print("  禁止:")
    for phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
        print(f"    - '{phrase}'")
    print()
    print("真实模式要求 (三者缺一不可):")
    print("  1. --real")
    print("  2. --authorize")
    print("  3. --authorization-phrase '正确短语'")
    print()

    # Build transport contract
    print("=" * 60)
    print("Transport 合约")
    print("=" * 60)
    print()

    transport = build_warehouse_list_read_probe_transport(
        endpoint=ALLOWED_ENDPOINT,
        method=ALLOWED_METHOD,
        payload={},
        authorization_phrase=args.authorization_phrase,
    )

    print(f"version: {transport['version']}")
    print(f"mode: {transport['mode']}")
    print(f"endpoint: {transport['endpoint']}")
    print(f"method: {transport['method']}")
    print(f"payload: {transport['payload']}")
    print()
    print(f"read_only_effect: {transport['read_only_effect']}")
    print(f"write_effect: {transport['write_effect']}")
    print(f"ozon_write_allowed: {transport['ozon_write_allowed']}")
    print(f"stock_write_allowed: {transport['stock_write_allowed']}")
    print(f"price_write_allowed: {transport['price_write_allowed']}")
    print(f"publish_allowed: {transport['publish_allowed']}")
    print(f"image_import_allowed: {transport['image_import_allowed']}")
    print(f"product_import_allowed: {transport['product_import_allowed']}")
    print()
    print(f"raw_response_persisted: {transport['raw_response_persisted']}")
    print(f"credentials_printed: {transport['credentials_printed']}")
    print()
    print(f"authorization_status: {transport['authorization_status']}")
    print(f"transport_status: {transport['transport_status']}")
    print()

    if transport["blocked_reasons"]:
        print("blocked_reasons:")
        for reason in transport["blocked_reasons"]:
            print(f"  - {reason}")
    print()

    # Build runner
    print("=" * 60)
    print("Runner 状态")
    print("=" * 60)
    print()

    runner = build_warehouse_list_read_probe_runner(
        mode=mode,
        endpoint=ALLOWED_ENDPOINT,
        method=ALLOWED_METHOD,
        payload={},
        authorization_phrase=args.authorization_phrase,
        authorize=args.authorize,
        real_transport_available=False,  # C9-H.1: transport prepared but not wired
        product_38_visible_by_api=None,  # Not used for authorization
    )

    print(f"version: {runner['version']}")
    print(f"mode: {runner['mode']}")
    print(f"authorize: {runner['authorize']}")
    print(f"real_call_allowed: {runner['real_call_allowed']}")
    print(f"write_call_allowed: {runner['write_call_allowed']}")
    print()
    print(f"authorization_status: {runner['authorization_status']}")
    print(f"runner_status: {runner['runner_status']}")
    print(f"final_decision: {runner['final_decision']}")
    print(f"next_step: {runner['next_step']}")
    print()

    if runner["blocked_reasons"]:
        print("blocked_reasons:")
        for reason in runner["blocked_reasons"]:
            print(f"  - {reason}")
    print()

    # Validate runner safety
    safety_validation = validate_runner_safety(runner)
    print(f"safety_validation.valid: {safety_validation['valid']}")
    if safety_validation["errors"]:
        print("safety_validation.errors:")
        for error in safety_validation["errors"]:
            print(f"  - {error}")
    print()

    # Final status
    print("=" * 60)
    print("最终状态")
    print("=" * 60)
    print()

    if runner["runner_status"] == "AUTHORIZATION_PASSED_READ_ONLY_READY" and mode == "dry_run":
        print("[OK] Dry-run 通过，Transport 进入 read-only ready 状态")
        print("[OK] 没有真实 Ozon API 调用")
        print("[OK] 没有写库存")
        print("[OK] 没有读取凭据")
        print("[OK] 没有保存 raw response")
        sys.exit(0)
    elif runner["runner_status"] == "AUTHORIZATION_PASSED_READ_ONLY_READY" and mode == "real" and args.authorize:
        print("[OK] Authorization 通过，但 real transport 未接线")
        print("[INFO] C9-H.1 只准备 transport，不接线真实调用")
        print("[INFO] 未来 C9-H.2 才允许用户执行真实调用")
        print("[OK] 没有真实 Ozon API 调用")
        print("[OK] 没有写库存")
        sys.exit(2)
    elif mode == "real" and not args.authorize:
        print("[BLOCK] --real alone 缺少 --authorize")
        print("[INFO] 真实模式需要同时: --real --authorize --authorization-phrase")
        sys.exit(2)
    elif mode == "real" and args.authorize and not args.authorization_phrase:
        print("[BLOCK] --real --authorize 缺少 --authorization-phrase")
        print(f"[INFO] 正确授权短语: '{get_required_authorization_phrase()}'")
        sys.exit(2)
    elif runner["runner_status"] == "WAITING_FOR_AUTHORIZATION":
        print("[BLOCK] 等待授权短语")
        print(f"[INFO] 正确授权短语: '{get_required_authorization_phrase()}'")
        sys.exit(2)
    elif runner["runner_status"] == "AUTHORIZATION_PHRASE_FORBIDDEN_OLD":
        print("[BLOCK] 授权短语是旧版禁止短语")
        sys.exit(2)
    elif runner["runner_status"] == "AUTHORIZATION_PHRASE_MISMATCH":
        print("[BLOCK] 授权短语不匹配")
        print(f"[INFO] 正确授权短语: '{get_required_authorization_phrase()}'")
        sys.exit(2)
    else:
        print("[BLOCK] Runner 被阻止")
        sys.exit(2)


if __name__ == "__main__":
    main()