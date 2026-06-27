"""Guarded Real-Test No-Op Execution Plan.

Pure in-memory plan builder that answers what the system would do
if a real-test action were requested. Never authorizes real execution.

Does NOT:
- Call real Ozon API
- Write to DB
- Update stock, price, warehouse, product card, or images
- Read secrets or browser profiles
"""

from __future__ import annotations

from typing import Any


def build_guarded_real_test_noop_plan(
    *,
    preflight_snapshot: dict | None = None,
    listing_release_policy_contract: dict | None = None,
    product_real_state_noop_contract: dict | None = None,
    authorization_gate_snapshot: dict | None = None,
    requested_action: str | None = None,
) -> dict:
    """Build guarded real-test no-op execution plan.

    This is a pure read-only function that answers:
    "If a real-test action were requested, what would the system do?"

    For existing products and blocked states, the answer is NO_OP or BLOCKED.
    For new products with policies satisfied, the answer is READY_FOR_FUTURE_GUARDED_EXECUTION
    but execution_allowed is still False - this plan never authorizes real writes.

    Args:
        preflight_snapshot: Preflight artifact snapshot.
        listing_release_policy_contract: Listing release policy contract.
        product_real_state_noop_contract: Product real state no-op contract.
        authorization_gate_snapshot: Authorization gate snapshot.
        requested_action: One of CREATE_CARD, PUBLISH_CARD, MAKE_SELLABLE,
            UPDATE_STOCK, UPDATE_PRICE, IMPORT_IMAGES, FULL_REAL_TEST.

    Returns:
        Dict with guarded no-op plan including decisions, blockers, and safety flags.
    """
    # Initialize result structure
    result = {
        "version": "guarded_real_test_noop_plan_v1",
        "mode": "real_test_noop",
        "requested_action": requested_action,
        "final_decision": None,
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "would_call_ozon": False,
        "would_create_card": False,
        "would_publish": False,
        "would_make_sellable": False,
        "would_update_stock": False,
        "would_update_price": False,
        "would_import_images": False,
        "reasons": [],
        "blockers": [],
        "inputs": {
            "preflight": _summarize_preflight(preflight_snapshot),
            "listing_release_policy": _summarize_listing_release_policy(listing_release_policy_contract),
            "product_real_state_noop": _summarize_product_real_state_noop(product_real_state_noop_contract),
            "authorization_gate": _summarize_authorization_gate(authorization_gate_snapshot),
        },
        "safety": {
            "read_only": True,
            "db_write_allowed": False,
            "provider_calls_allowed": False,
            "network_calls_allowed": False,
            "secret_read_allowed": False,
            "browser_profile_read_allowed": False,
        },
    }

    # Extract key values from contracts
    real_state_status = None
    real_state_blockers = []
    card_publish_policy_satisfied = False
    sellable_release_policy_satisfied = False
    auth_publish_allowed = False
    auth_blockers = []

    if product_real_state_noop_contract:
        real_state_status = product_real_state_noop_contract.get("real_state_status")
        real_state_blockers = product_real_state_noop_contract.get("blockers", [])

    if listing_release_policy_contract:
        card_publish_policy_satisfied = listing_release_policy_contract.get(
            "card_publish_policy_satisfied", False
        )
        sellable_release_policy_satisfied = listing_release_policy_contract.get(
            "sellable_release_policy_satisfied", False
        )

    if authorization_gate_snapshot:
        auth_publish_allowed = authorization_gate_snapshot.get("publish_allowed", False)
        auth_blockers = authorization_gate_snapshot.get("real_publish_blockers", [])

    # Determine decision based on state
    reasons = []
    blockers = []

    # Rule 1: Existing real product - create/card publish becomes no-op
    if real_state_status == "ALREADY_EXISTS":
        reasons.append("PRODUCT_ALREADY_EXISTS_ON_OZON")
        if requested_action in ("CREATE_CARD", "PUBLISH_CARD", "FULL_REAL_TEST"):
            blockers.append("DUPLICATE_REAL_CARD_CREATION_BLOCKED")
            reasons.append("CARD_ALREADY_EXISTS_NO_OP")

    # Rule 2: Sellable release not satisfied
    if not sellable_release_policy_satisfied:
        if requested_action in ("MAKE_SELLABLE", "UPDATE_STOCK", "FULL_REAL_TEST"):
            blockers.append("REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED")
            reasons.append("SELLABLE_RELEASE_POLICY_NOT_SATISFIED_NO_OP")

    # Check for stock/warehouse blockers from auth gate
    if "STOCK_OR_WAREHOUSE_NOT_READY" in auth_blockers:
        if requested_action in ("MAKE_SELLABLE", "UPDATE_STOCK", "FULL_REAL_TEST"):
            blockers.append("STOCK_OR_WAREHOUSE_NOT_READY")

    # Rule 3: Authorization gate blocked
    if not auth_publish_allowed:
        reasons.append("AUTHORIZATION_GATE_BLOCKED")
        blockers.extend(auth_blockers)

    # Rule 5: Unknown state
    if real_state_status == "UNKNOWN":
        blockers.append("REAL_PRODUCT_STATE_UNKNOWN")
        reasons.append("REAL_PRODUCT_STATE_UNKNOWN_BLOCKED")

    # Determine final decision
    final_decision = None

    if real_state_status == "ALREADY_EXISTS":
        # Existing product - no-op for card creation
        if requested_action in ("CREATE_CARD", "PUBLISH_CARD"):
            final_decision = "NO_OP"
        elif blockers:
            final_decision = "BLOCKED"
        else:
            final_decision = "NO_OP"
    elif real_state_status == "UNKNOWN":
        final_decision = "BLOCKED"
    elif real_state_status == "NOT_CREATED":
        if card_publish_policy_satisfied and requested_action in ("CREATE_CARD", "PUBLISH_CARD"):
            # Ready for future, but B11 never authorizes execution
            final_decision = "READY_FOR_FUTURE_GUARDED_EXECUTION"
            reasons.append("CARD_POLICY_SATISFIED_READY_FOR_FUTURE")
        elif blockers:
            final_decision = "BLOCKED"
        else:
            final_decision = "BLOCKED"
            reasons.append("CARD_POLICY_NOT_SATISFIED")
    else:
        # Default: blocked if any blockers exist
        if blockers:
            final_decision = "BLOCKED"
        else:
            final_decision = "NO_OP"
            reasons.append("DEFAULT_NO_OP")

    # Set write flags based on decision (all False for B11)
    # These flags answer "what would happen" but execution_allowed is always False
    if final_decision == "READY_FOR_FUTURE_GUARDED_EXECUTION":
        # Future execution would do these, but not now
        if requested_action in ("CREATE_CARD", "PUBLISH_CARD", "FULL_REAL_TEST"):
            result["would_create_card"] = False  # B11 never allows
        if requested_action in ("PUBLISH_CARD", "FULL_REAL_TEST"):
            result["would_publish"] = False
        if requested_action in ("MAKE_SELLABLE", "FULL_REAL_TEST"):
            result["would_make_sellable"] = False
        if requested_action in ("UPDATE_STOCK", "FULL_REAL_TEST"):
            result["would_update_stock"] = False
        if requested_action in ("UPDATE_PRICE", "FULL_REAL_TEST"):
            result["would_update_price"] = False
        if requested_action in ("IMPORT_IMAGES", "FULL_REAL_TEST"):
            result["would_import_images"] = False

    # Deduplicate blockers and reasons (stable order, first occurrence wins)
    seen_blockers = set()
    unique_blockers = []
    for b in blockers:
        if b not in seen_blockers:
            seen_blockers.add(b)
            unique_blockers.append(b)

    seen_reasons = set()
    unique_reasons = []
    for r in reasons:
        if r not in seen_reasons:
            seen_reasons.add(r)
            unique_reasons.append(r)

    # Update result
    result["final_decision"] = final_decision
    result["reasons"] = unique_reasons
    result["blockers"] = unique_blockers

    # Safety flags - all False, never authorizes real writes
    result["execution_allowed"] = False
    result["ozon_api_allowed"] = False
    result["would_call_ozon"] = False

    return result


def _summarize_preflight(snapshot: dict | None) -> dict:
    """Summarize preflight snapshot for plan inputs."""
    if not snapshot:
        return {"available": False}
    return {
        "available": True,
        "product_id": snapshot.get("product_id"),
        "score": snapshot.get("score"),
        "quality_level": snapshot.get("quality_level"),
    }


def _summarize_listing_release_policy(contract: dict | None) -> dict:
    """Summarize listing release policy contract for plan inputs."""
    if not contract:
        return {"available": False}
    return {
        "available": True,
        "policy_status": contract.get("policy_status"),
        "card_publish_policy_satisfied": contract.get("card_publish_policy_satisfied", False),
        "sellable_release_policy_satisfied": contract.get("sellable_release_policy_satisfied", False),
    }


def _summarize_product_real_state_noop(contract: dict | None) -> dict:
    """Summarize product real state no-op contract for plan inputs."""
    if not contract:
        return {"available": False}
    return {
        "available": True,
        "real_state_status": contract.get("real_state_status"),
        "real_card_creation_action": contract.get("real_card_creation_action"),
        "duplicate_card_creation_allowed": contract.get("duplicate_card_creation_allowed", False),
    }


def _summarize_authorization_gate(snapshot: dict | None) -> dict:
    """Summarize authorization gate snapshot for plan inputs."""
    if not snapshot:
        return {"available": False}
    return {
        "available": True,
        "authorization_status": snapshot.get("authorization_status"),
        "publish_allowed": snapshot.get("publish_allowed", False),
        "real_publish_blockers_count": len(snapshot.get("real_publish_blockers", [])),
    }