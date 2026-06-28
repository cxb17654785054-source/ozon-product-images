#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Execute one-time read-only warehouse list probe for C9-H.2.

This script executes C9-H.2 read-only warehouse list probe.
Safety constraints:
- Only endpoint: /v2/warehouse/list
- Only method: POST
- Only payload: {} (empty)
- No write operations
- No credentials print
- No raw response save
- Only returns summary

Default mode is dry-run (no real Ozon call).

Usage:
    # Dry-run (default)
    python tools/execute_one_click_warehouse_list_read_probe.py

    # Try real mode without transport (will be blocked)
    python tools/execute_one_click_warehouse_list_read_probe.py --real --authorize \
        --authorization-phrase "授权执行 C9-H warehouse list 只读探测"

    # With mock transport callable (testing only)
    python tools/execute_one_click_warehouse_list_read_probe.py --real --authorize \
        --authorization-phrase "授权执行 C9-H warehouse list 只读探测" \
        --with-mock-transport

    # Real execution (C9-H.2)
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

Requirements for real mode execution (all required):
    1. --real flag
    2. --authorize flag
    3. --authorization-phrase with correct phrase
    4. (optional) --json for JSON output

SAFETY: This script NEVER:
- Calls /v2/products/stocks
- Writes stock/price/image
- Prints credentials
- Saves raw response
- Triggers stock write
"""
import sys
import json as json_module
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

from app.services.one_click_warehouse_list_read_probe_real_transport import (
    build_mock_warehouse_list_response,
    parse_mock_warehouse_list_response,
    build_real_warehouse_list_probe_transport_callable,
)


def mock_transport_callable():
    """Mock transport callable for testing."""
    response = build_mock_warehouse_list_response(warehouse_count=3)
    return parse_mock_warehouse_list_response(response)


def real_transport_callable():
    """Real transport callable for C9-H.2 execution."""
    callable_func = build_real_warehouse_list_probe_transport_callable()
    return callable_func()


def main():
    """Execute warehouse list read probe (dry-run by default)."""
    import argparse

    parser = argparse.ArgumentParser(description="C9-H.2 warehouse list read-only probe")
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
        "--with-mock-transport",
        action="store_true",
        help="Use mock transport callable (testing only)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output as JSON",
    )
    args = parser.parse_args()

    # Determine mode
    mode = "real" if args.real else "dry_run"

    # Determine transport callable
    # Priority: --with-mock-transport for testing, real for production
    if args.with_mock_transport:
        transport_callable = mock_transport_callable
    elif mode == "real" and args.authorize and args.authorization_phrase == get_required_authorization_phrase():
        # Real mode with correct authorization: use real transport
        transport_callable = real_transport_callable
    else:
        transport_callable = None

    # Build runner
    runner = build_warehouse_list_read_probe_runner(
        mode=mode,
        endpoint=ALLOWED_ENDPOINT,
        method=ALLOWED_METHOD,
        payload={},
        authorization_phrase=args.authorization_phrase,
        authorize=args.authorize,
        real_transport_callable=transport_callable,
        product_38_visible_by_api=None,
    )

    # JSON output
    if args.json:
        probe_result = runner.get("probe_result") or {}
        output = {
            "runner_version": runner["version"],
            "mode": runner["mode"],
            "authorize": runner["authorize"],
            "real_transport_callable_provided": runner["real_transport_callable_provided"],
            "authorization_status": runner["authorization_status"],
            "runner_status": runner["runner_status"],
            "final_decision": runner["final_decision"],
            "transport_states": runner["transport_states"],
            "probe_result": runner.get("probe_result"),
            "blocked_reasons": runner["blocked_reasons"],
            "safety": {
                "stock_write_allowed": probe_result.get("stock_write_allowed", False),
                "raw_response_persisted": probe_result.get("raw_response_persisted", False),
                "raw_response_returned": probe_result.get("raw_response_returned", False),
                "credentials_printed": probe_result.get("credentials_printed", False),
            },
        }
        print(json_module.dumps(output, ensure_ascii=False, indent=2))
        sys.exit(0 if runner["runner_status"] == "TRANSPORT_EXECUTED_MOCK" else 2)

    # Human-readable output
    print("=" * 60)
    print("C9-H.2 仓库列表只读探测")
    print("=" * 60)
    print()
    print(f"Runner 版本: {RUNNER_VERSION}")
    print(f"模式: {mode}")
    print(f"授权开关: {args.authorize}")
    print(f"Transport 类型: {'mock' if args.with_mock_transport else ('real' if transport_callable else 'none')}")
    print()
    print("目标:")
    print(f"  endpoint: {ALLOWED_ENDPOINT}")
    print(f"  method: {ALLOWED_METHOD}")
    print(f"  payload: {{}} (空)")
    print()
    print("安全约束:")
    print("  - 只读接口")
    print("  - 空 payload")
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
    print("真实模式要求:")
    print("  1. --real")
    print("  2. --authorize")
    print("  3. --authorization-phrase '正确短语'")
    print()

    # Runner status
    print("=" * 60)
    print("Runner 状态")
    print("=" * 60)
    print()

    print(f"authorization_status: {runner['authorization_status']}")
    print(f"runner_status: {runner['runner_status']}")
    print(f"final_decision: {runner['final_decision']}")
    print()

    if runner["blocked_reasons"]:
        print("blocked_reasons:")
        for reason in runner["blocked_reasons"]:
            print(f"  - {reason}")
    print()

    # Transport states
    print("=" * 60)
    print("Transport 状态")
    print("=" * 60)
    print()

    transport_states = runner.get("transport_states", {})
    print(f"real_transport_skeleton_ready: {transport_states.get('real_transport_skeleton_ready', 'N/A')}")
    print(f"real_network_transport_connected: {transport_states.get('real_network_transport_connected', 'N/A')}")
    print(f"actual_ozon_call_made: {transport_states.get('actual_ozon_call_made', 'N/A')}")
    print()

    # Probe result status semantics
    if runner.get("probe_result"):
        print("=" * 60)
        print("Probe 结果")
        print("=" * 60)
        print()

        probe = runner["probe_result"]
        print(f"probe_status: {probe.get('probe_status', 'N/A')}")
        print(f"actual_ozon_call_made: {probe.get('actual_ozon_call_made', 'N/A')}")
        print(f"warehouse_count_evidence: {probe.get('warehouse_count_evidence', 'N/A')}")
        print(f"warehouse_discovery_status: {probe.get('warehouse_discovery_status', 'N/A')}")
        print(f"warehouse_count: {probe.get('warehouse_count', 'N/A')}")
        print(f"stock_write_allowed: {probe.get('stock_write_allowed', 'N/A')}")
        print(f"raw_response_persisted: {probe.get('raw_response_persisted', 'N/A')}")
        print(f"raw_response_returned: {probe.get('raw_response_returned', 'N/A')}")
        print(f"credentials_printed: {probe.get('credentials_printed', 'N/A')}")

        if probe.get("warehouses"):
            print(f"warehouses (count={len(probe['warehouses'])}):")
            for wh in probe["warehouses"]:
                print(f"  - id={wh.get('warehouse_id')}, name={wh.get('name')}, status={wh.get('status')}, candidate={wh.get('can_be_candidate_for_stock_write')}")

        if probe.get("candidate_warehouse_ids"):
            print(f"candidate_warehouse_ids: {probe['candidate_warehouse_ids']}")

        print()
        print(f"next_step: {probe.get('next_step', 'N/A')}")
        print()

    # Final status
    print("=" * 60)
    print("最终状态")
    print("=" * 60)
    print()

    if runner["runner_status"] == "TRANSPORT_EXECUTED_MOCK":
        print("[OK] Mock transport 执行成功")
        print("[WARN] mock 结果不是真实 Ozon 证据")
        print("[OK] 没有调用 /v2/products/stocks")
        print("[OK] 没有写库存")
        print("[OK] 没有打印完整凭据")
        print("[OK] 没有保存 raw response")
        print("[OK] stock_write_allowed = false")
        if runner.get("probe_result"):
            print(f"[INFO] mock 发现 {runner['probe_result']['warehouse_count']} 个仓库候选（非真实证据）")
            print(f"[INFO] warehouse_count_evidence = {runner['probe_result'].get('warehouse_count_evidence', 'N/A')}")
        print("[INFO] 返回仓库候选不等于允许写库存")
        sys.exit(0)
    elif runner["runner_status"] == "TRANSPORT_EXECUTED_REAL":
        print("[OK] 真实 Ozon API 调用执行成功")
        print("[OK] 没有调用 /v2/products/stocks")
        print("[OK] 没有写库存")
        print("[OK] 没有打印完整凭据")
        print("[OK] 没有保存 raw response")
        print("[OK] stock_write_allowed = false")
        if runner.get("probe_result"):
            print(f"[INFO] 真实发现 {runner['probe_result']['warehouse_count']} 个仓库候选")
            print(f"[INFO] warehouse_count_evidence = {runner['probe_result'].get('warehouse_count_evidence', 'N/A')}")
        print("[INFO] 返回仓库候选不等于允许写库存")
        sys.exit(0)
    elif runner["runner_status"] == "BLOCKED_OZON_API_NOT_CONFIGURED":
        print("[BLOCK] Ozon API 未配置")
        print("[INFO] 需要: 配置 OZON_CLIENT_ID 和 OZON_API_KEY")
        print("[INFO] probe_status = CONFIGURATION_MISSING")
        print("[WARN] 未配置不能当成空仓库成功")
        sys.exit(2)
    elif runner["runner_status"] == "WAITING_FOR_REAL_TRANSPORT":
        print("[BLOCK] 授权通过，但缺少 real_transport_callable")
        print("[INFO] 需要 --with-mock-transport (测试) 或正确授权 (生产)")
        sys.exit(2)
    elif runner["runner_status"] == "AUTHORIZATION_PASSED_READ_ONLY_READY" and mode == "dry_run":
        print("[OK] Dry-run 通过")
        print("[OK] 没有真实 Ozon API 调用")
        sys.exit(0)
    elif mode == "real" and not args.authorize:
        print("[BLOCK] --real alone 缺少 --authorize")
        print("[INFO] 真实模式需要: --real --authorize --authorization-phrase")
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