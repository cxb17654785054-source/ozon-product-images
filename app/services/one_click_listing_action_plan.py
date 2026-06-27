# -*- coding: utf-8 -*-
"""C1 One-Click Listing Action Planner.

Pure in-memory action planner for one-click listing flow.
Generates an ordered action plan with READY/NO_OP/BLOCKED status for each step.

Core principles:
- Pure function: No DB, no API, no env, no secrets, no file I/O
- Read-only: All execution flags are always False
- Deterministic: Same inputs always produce same outputs
- Conservative: Default to BLOCKED when uncertain

Action order (fixed):
1. CREATE_CARD - Create product card on Ozon
2. IMPORT_IMAGES - Import images to Ozon
3. UPDATE_PRICE - Set product price
4. UPDATE_STOCK - Set stock quantity
5. MAKE_SELLABLE - Make product available for purchase

Each action has one of three statuses:
- READY: Conditions met, could be executed by guarded executor in the future
- NO_OP: Already done, automatic skip
- BLOCKED: Conditions not met, automatic block

The planner NEVER executes anything. It only plans.
"""
from __future__ import annotations

from typing import Any


VERSION = "one_click_listing_action_plan_v1"

# Action names in fixed order
ACTION_ORDER = (
    "CREATE_CARD",
    "IMPORT_IMAGES",
    "UPDATE_PRICE",
    "UPDATE_STOCK",
    "MAKE_SELLABLE",
)

# Reason codes
REASON_PRODUCT_ALREADY_EXISTS_ON_OZON = "PRODUCT_ALREADY_EXISTS_ON_OZON"
REASON_IMAGES_ALREADY_IMPORTED = "IMAGES_ALREADY_IMPORTED"
REASON_IMAGES_NOT_READY = "IMAGES_NOT_READY"
REASON_PRICE_READY = "PRICE_READY"
REASON_PRICE_NOT_READY = "PRICE_NOT_READY"
REASON_STOCK_OR_WAREHOUSE_NOT_READY = "STOCK_OR_WAREHOUSE_NOT_READY"
REASON_SELLABLE_RELEASE_POLICY_NOT_SATISFIED = "SELLABLE_RELEASE_POLICY_NOT_SATISFIED"
REASON_CARD_NOT_CREATED = "CARD_NOT_CREATED"
REASON_UNKNOWN_STATE = "UNKNOWN_STATE"


def build_one_click_listing_action_plan(
    *,
    product_identity_snapshot: dict | None = None,
    preflight_snapshot: dict | None = None,
    listing_release_policy_snapshot: dict | None = None,
    product_real_state_snapshot: dict | None = None,
    warehouse_stock_readiness_snapshot: dict | None = None,
    pricing_snapshot: dict | None = None,
    image_readiness_snapshot: dict | None = None,
    authorization_snapshot: dict | None = None,
) -> dict[str, Any]:
    """Build one-click listing action plan from input snapshots.

    Pure function: No external calls, no DB, no .env, no secrets.
    Only reads input snapshots and generates action plan dict.

    Args:
        product_identity_snapshot: Product identity information.
            Expected keys:
            - product_id: int
            - offer_id: str
            - ozon_product_id: int | None
            - sku: int | None

        preflight_snapshot: Preflight quality report snapshot.
            Expected keys:
            - score: int
            - quality_level: str
            - ready_for_high_quality_submit: bool
            - blockers: list[str]

        listing_release_policy_snapshot: Listing release policy contract.
            Expected keys:
            - card_publish_policy_satisfied: bool
            - sellable_release_policy_satisfied: bool
            - policy_status: str

        product_real_state_snapshot: Product real state snapshot.
            Expected keys:
            - real_state_status: str ("ALREADY_EXISTS", "NOT_CREATED", etc.)
            - has_real_ozon_product: bool
            - has_real_sku: bool

        warehouse_stock_readiness_snapshot: Warehouse/stock readiness contract.
            Expected keys:
            - warehouse_ready: bool
            - stock_ready: bool
            - can_publish_card: bool
            - can_make_sellable: bool

        pricing_snapshot: Pricing information snapshot.
            Expected keys:
            - price: float | None
            - currency_code: str
            - price_ready: bool

        image_readiness_snapshot: Image readiness snapshot.
            Expected keys:
            - images_ready: bool
            - main_image_ready: bool
            - images_imported: bool
            - image_count: int

        authorization_snapshot: Authorization gate snapshot.
            Expected keys:
            - publish_allowed: bool
            - authorization_status: str

    Returns:
        Action plan dict with:
            - version: Plan version string
            - read_only: Always True
            - execution_allowed: Always False
            - ozon_api_allowed: Always False
            - real_write_allowed: Always False
            - product_identity: Product identity info
            - actions: Ordered list of action dicts
            - summary: Counts of READY/NO_OP/BLOCKED
            - final_decision: Overall decision
    """
    actions: list[dict[str, Any]] = []
    ready_count = 0
    noop_count = 0
    blocked_count = 0

    # Extract product identity
    product_id = None
    offer_id = None
    ozon_product_id = None
    sku = None

    if product_identity_snapshot:
        product_id = product_identity_snapshot.get("product_id")
        offer_id = product_identity_snapshot.get("offer_id")
        ozon_product_id = product_identity_snapshot.get("ozon_product_id")
        sku = product_identity_snapshot.get("sku")

    # Extract real state
    real_state_status = None
    has_real_ozon_product = False
    has_real_sku = False

    if product_real_state_snapshot:
        real_state_status = product_real_state_snapshot.get("real_state_status")
        has_real_ozon_product = product_real_state_snapshot.get("has_real_ozon_product", False)
        has_real_sku = product_real_state_snapshot.get("has_real_sku", False)

    # Extract warehouse/stock readiness
    warehouse_ready = False
    stock_ready = False
    can_make_sellable = False

    if warehouse_stock_readiness_snapshot:
        warehouse_ready = warehouse_stock_readiness_snapshot.get("warehouse_ready", False)
        stock_ready = warehouse_stock_readiness_snapshot.get("stock_ready", False)
        can_make_sellable = warehouse_stock_readiness_snapshot.get("can_make_sellable", False)

    # Extract listing release policy
    card_publish_policy_satisfied = False
    sellable_release_policy_satisfied = False

    if listing_release_policy_snapshot:
        card_publish_policy_satisfied = listing_release_policy_snapshot.get(
            "card_publish_policy_satisfied", False
        )
        sellable_release_policy_satisfied = listing_release_policy_snapshot.get(
            "sellable_release_policy_satisfied", False
        )

    # Extract pricing
    price = None
    price_ready = False

    if pricing_snapshot:
        price = pricing_snapshot.get("price")
        price_ready = pricing_snapshot.get("price_ready", False)

    # Extract image readiness
    images_ready = False
    images_imported = False

    if image_readiness_snapshot:
        images_ready = image_readiness_snapshot.get("images_ready", False)
        images_imported = image_readiness_snapshot.get("images_imported", False)

    # --- 1. CREATE_CARD ---
    if has_real_ozon_product or has_real_sku or real_state_status == "ALREADY_EXISTS":
        create_card_status = "NO_OP"
        create_card_reason = REASON_PRODUCT_ALREADY_EXISTS_ON_OZON
        noop_count += 1
    elif card_publish_policy_satisfied:
        create_card_status = "READY"
        create_card_reason = "CARD_PUBLISH_POLICY_SATISFIED"
        ready_count += 1
    elif real_state_status == "NOT_CREATED":
        create_card_status = "BLOCKED"
        create_card_reason = "CARD_PUBLISH_POLICY_NOT_SATISFIED"
        blocked_count += 1
    else:
        create_card_status = "BLOCKED"
        create_card_reason = REASON_UNKNOWN_STATE
        blocked_count += 1

    actions.append({
        "action": "CREATE_CARD",
        "status": create_card_status,
        "reason": create_card_reason,
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
    })

    # --- 2. IMPORT_IMAGES ---
    if images_imported:
        import_images_status = "NO_OP"
        import_images_reason = REASON_IMAGES_ALREADY_IMPORTED
        noop_count += 1
    elif images_ready:
        import_images_status = "READY"
        import_images_reason = "IMAGES_READY"
        ready_count += 1
    else:
        import_images_status = "BLOCKED"
        import_images_reason = REASON_IMAGES_NOT_READY
        blocked_count += 1

    actions.append({
        "action": "IMPORT_IMAGES",
        "status": import_images_status,
        "reason": import_images_reason,
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
    })

    # --- 3. UPDATE_PRICE ---
    if price_ready or (price is not None and price > 0):
        update_price_status = "READY"
        update_price_reason = REASON_PRICE_READY
        ready_count += 1
    else:
        update_price_status = "BLOCKED"
        update_price_reason = REASON_PRICE_NOT_READY
        blocked_count += 1

    actions.append({
        "action": "UPDATE_PRICE",
        "status": update_price_status,
        "reason": update_price_reason,
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
    })

    # --- 4. UPDATE_STOCK ---
    if not warehouse_ready or not stock_ready:
        update_stock_status = "BLOCKED"
        update_stock_reason = REASON_STOCK_OR_WAREHOUSE_NOT_READY
        blocked_count += 1
    elif can_make_sellable:
        update_stock_status = "READY"
        update_stock_reason = "STOCK_AND_WAREHOUSE_READY"
        ready_count += 1
    else:
        update_stock_status = "BLOCKED"
        update_stock_reason = REASON_STOCK_OR_WAREHOUSE_NOT_READY
        blocked_count += 1

    actions.append({
        "action": "UPDATE_STOCK",
        "status": update_stock_status,
        "reason": update_stock_reason,
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
    })

    # --- 5. MAKE_SELLABLE ---
    if not warehouse_ready or not stock_ready:
        make_sellable_status = "BLOCKED"
        make_sellable_reason = REASON_STOCK_OR_WAREHOUSE_NOT_READY
        blocked_count += 1
    elif not sellable_release_policy_satisfied:
        make_sellable_status = "BLOCKED"
        make_sellable_reason = REASON_SELLABLE_RELEASE_POLICY_NOT_SATISFIED
        blocked_count += 1
    elif not has_real_ozon_product and create_card_status != "NO_OP":
        make_sellable_status = "BLOCKED"
        make_sellable_reason = REASON_CARD_NOT_CREATED
        blocked_count += 1
    else:
        make_sellable_status = "READY"
        make_sellable_reason = "SELLABLE_RELEASE_READY"
        ready_count += 1

    actions.append({
        "action": "MAKE_SELLABLE",
        "status": make_sellable_status,
        "reason": make_sellable_reason,
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
    })

    # --- Final decision ---
    if blocked_count == 0:
        final_decision = "READY_FOR_GUARDED_EXECUTOR"
    elif ready_count > 0 or noop_count > 0:
        final_decision = "PARTIAL_READY"
    else:
        final_decision = "BLOCKED"

    return {
        "version": VERSION,
        "read_only": True,
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
        "product_identity": {
            "product_id": product_id,
            "offer_id": offer_id,
            "ozon_product_id": ozon_product_id,
            "sku": sku,
        },
        "actions": actions,
        "summary": {
            "ready_count": ready_count,
            "noop_count": noop_count,
            "blocked_count": blocked_count,
            "total": len(actions),
        },
        "final_decision": final_decision,
    }
