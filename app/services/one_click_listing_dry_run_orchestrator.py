# -*- coding: utf-8 -*-
"""One-Click Listing Dry-Run Orchestrator.

This orchestrator runs the complete one-click listing dry-run flow:
1. Aggregate snapshots from product_id
2. Build preflight report (if not provided)
3. Build C1 action plan
4. Run C2 guarded executor dry-run
5. Aggregate blocked reasons

Key principles:
- No real Ozon API calls
- No DB writes
- No credential reads
- All execution flags are False
- Missing evidence = BLOCKED, not fake READY

Product 38 Special Case:
- Product 38 has existing ozon_product_id=5178756010
- CREATE_CARD should be NO_OP (not from-zero test)
- UPDATE_STOCK/MAKE_SELLABLE should be BLOCKED if warehouse/stock not ready
"""
from __future__ import annotations

from typing import Any

from app.services.one_click_snapshot_aggregator import aggregate_one_click_snapshots
from app.services.one_click_listing_action_plan import build_one_click_listing_action_plan
from app.services.one_click_guarded_executor_dry_run import build_one_click_guarded_executor_dry_run


VERSION = "one_click_listing_dry_run_orchestrator_v1"


def aggregate_blocked_reasons(
    action_plan: dict[str, Any] | None,
    executor_dry_run: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Aggregate blocked reasons from action plan and executor dry-run.

    Args:
        action_plan: C1 action plan
        executor_dry_run: C2 executor dry-run result

    Returns:
        List of blocked reason dicts with gate, action, blocker code
    """
    blocked_reasons = []

    if not action_plan:
        blocked_reasons.append({
            "gate": "action_plan",
            "action": None,
            "blocker": "ACTION_PLAN_MISSING",
            "severity": "CRITICAL",
        })
        return blocked_reasons

    # Extract blockers from each action
    for action in action_plan.get("actions", []):
        action_name = action.get("action")
        status = action.get("status")

        if status == "BLOCKED":
            reason = action.get("reason", "UNKNOWN_BLOCKER")
            blocked_reasons.append({
                "gate": _map_action_to_gate(action_name),
                "action": action_name,
                "blocker": reason,
                "severity": "HIGH",
            })

    # Check preflight blockers
    preflight_snapshot = action_plan.get("inputs", {}).get("preflight_snapshot", {})
    if preflight_snapshot:
        for blocker in preflight_snapshot.get("blockers", []):
            blocked_reasons.append({
                "gate": "preflight",
                "action": None,
                "blocker": blocker,
                "severity": "MEDIUM",
            })

    return blocked_reasons


def _map_action_to_gate(action_name: str | None) -> str:
    """Map action name to gate name."""
    mapping = {
        "CREATE_CARD": "card_publish",
        "IMPORT_IMAGES": "image_readiness",
        "UPDATE_PRICE": "pricing",
        "UPDATE_STOCK": "warehouse_stock",
        "MAKE_SELLABLE": "sellable_release",
    }
    return mapping.get(action_name, "unknown")


def run_one_click_listing_dry_run(
    product_id: int,
    product_data: dict[str, Any] | None = None,
    preflight_report: dict[str, Any] | None = None,
    warehouse_stock_contract: dict[str, Any] | None = None,
    authorization_gate: dict[str, Any] | None = None,
    warehouse_id: int | None = None,
    stock: int | None = None,
    sellable_release_allowed: bool = False,
) -> dict[str, Any]:
    """Run complete one-click listing dry-run flow.

    This is the main orchestrator entry point. It:
    1. Aggregates all snapshots from product_id
    2. Builds C1 action plan
    3. Runs C2 guarded executor dry-run
    4. Aggregates blocked reasons
    5. Returns complete dry-run result

    SAFETY: This function NEVER:
    - Calls real Ozon API
    - Writes to DB
    - Reads credentials
    - Executes real operations

    Args:
        product_id: Local product ID (required)
        product_data: Product data dict (from DB or API)
        preflight_report: Pre-built preflight report (optional)
        warehouse_stock_contract: Pre-built warehouse stock contract (optional)
        authorization_gate: Pre-built authorization gate (optional)
        warehouse_id: Warehouse ID (if known)
        stock: Stock quantity (if known)
        sellable_release_allowed: Whether sellable release is allowed

    Returns:
        Complete dry-run result dict with:
        - version: Orchestrator version
        - product_id: Product ID
        - mode: Always "dry_run"
        - execution_allowed: Always False
        - ozon_api_allowed: Always False
        - real_write_allowed: Always False
        - snapshots: Aggregated snapshots
        - action_plan: C1 action plan
        - executor_dry_run: C2 executor dry-run result
        - blocked_reasons: Structured blocked reasons
        - final_decision: Overall decision
        - safety: Safety flags
    """
    # Step 1: Aggregate snapshots
    snapshots = aggregate_one_click_snapshots(
        product_id=product_id,
        product_data=product_data,
        preflight_report=preflight_report,
        warehouse_stock_contract=warehouse_stock_contract,
        authorization_gate=authorization_gate,
        warehouse_id=warehouse_id,
        stock=stock,
        sellable_release_allowed=sellable_release_allowed,
    )

    # Step 2: Build C1 action plan
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot=snapshots["product_identity_snapshot"],
        preflight_snapshot=snapshots["preflight_snapshot"],
        listing_release_policy_snapshot=snapshots["listing_release_policy_snapshot"],
        product_real_state_snapshot=snapshots["product_real_state_snapshot"],
        warehouse_stock_readiness_snapshot=snapshots["warehouse_stock_readiness_snapshot"],
        pricing_snapshot=snapshots["pricing_snapshot"],
        image_readiness_snapshot=snapshots["image_readiness_snapshot"],
        authorization_snapshot=snapshots["authorization_snapshot"],
    )

    # Step 3: Run C2 guarded executor dry-run
    executor_dry_run = build_one_click_guarded_executor_dry_run(
        action_plan=action_plan,
        authorization_snapshot=snapshots["authorization_snapshot"],
    )

    # Step 4: Aggregate blocked reasons
    blocked_reasons = aggregate_blocked_reasons(action_plan, executor_dry_run)

    # Step 5: Build final result
    final_decision = action_plan.get("final_decision", "BLOCKED")
    has_ready_actions = any(
        a.get("status") in ("READY", "NO_OP")
        for a in action_plan.get("actions", [])
    )

    return {
        "version": VERSION,
        "product_id": product_id,
        "mode": "dry_run",
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
        "snapshots": snapshots,
        "action_plan": action_plan,
        "executor_dry_run": executor_dry_run,
        "blocked_reasons": blocked_reasons,
        "final_decision": final_decision,
        "has_ready_actions": has_ready_actions,
        "safety": {
            "read_only": True,
            "no_ozon_api_call": True,
            "no_stock_write": True,
            "no_price_write": True,
            "no_image_import": True,
            "no_publish": True,
            "no_warehouse_write": True,
            "no_db_write": True,
            "no_credential_read": True,
        },
    }


# Product 38 constants for testing
PRODUCT_38_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873


def run_product_38_dry_run(
    warehouse_id: int | None = None,
    stock: int | None = None,
    sellable_release_allowed: bool = False,
) -> dict[str, Any]:
    """Run Product 38 one-click listing dry-run.

    Product 38 is a known test product with:
    - ozon_product_id = 5178756010 (already exists on Ozon)
    - offer_id = PLATFORM-38
    - sku = 4805980873

    Expected results:
    - CREATE_CARD = NO_OP (already exists)
    - IMPORT_IMAGES = depends on image_readiness
    - UPDATE_PRICE = depends on pricing
    - UPDATE_STOCK = BLOCKED if warehouse_id missing or stock=0
    - MAKE_SELLABLE = BLOCKED if warehouse/stock not ready

    This function provides a quick way to test the dry-run flow
    with Product 38's known identity.

    Args:
        warehouse_id: Warehouse ID (if provided)
        stock: Stock quantity (if provided)
        sellable_release_allowed: Whether sellable release is allowed

    Returns:
        Complete dry-run result for Product 38
    """
    product_data = {
        "product_id": PRODUCT_38_ID,
        "id": PRODUCT_38_ID,
        "offer_id": PRODUCT_38_OFFER_ID,
        "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
        "sku": PRODUCT_38_SKU,
        "name": "Product 38 Test Item",
        "title_ru_seo": "Тестовый товар Product 38",
        "rich_description": "Описание тестового товара для Product 38",
        "ozon_category_id": 17028968,  # Example category
        "sell_price_rub": 1990.0,
        "images": '["https://example.com/image1.jpg"]',
        "main_image": "https://example.com/image1.jpg",
    }

    return run_one_click_listing_dry_run(
        product_id=PRODUCT_38_ID,
        product_data=product_data,
        warehouse_id=warehouse_id,
        stock=stock,
        sellable_release_allowed=sellable_release_allowed,
    )
