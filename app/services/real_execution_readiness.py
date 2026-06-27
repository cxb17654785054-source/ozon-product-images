"""Real Execution Readiness Contract.

Pure in-memory contract builder that decides whether the system may proceed
from no-op preview to future guarded real execution.

Does NOT:
- Call real Ozon API
- Write to DB
- Update stock, price, warehouse, product card, or images
- Read secrets or browser profiles
- Authorize real execution (this contract only signals readiness)

This contract is read-only and never authorizes execution.
"""
from __future__ import annotations

from typing import Any


def build_real_execution_readiness_contract(
    *,
    requested_action: str | None = None,
    preflight_snapshot: dict | None = None,
    listing_release_policy_contract: dict | None = None,
    product_real_state_noop_contract: dict | None = None,
    guarded_noop_plan: dict | None = None,
    authorization_gate_snapshot: dict | None = None,
    warehouse_stock_readiness_contract: dict | None = None,
) -> dict:
    """Build real execution readiness contract.

    This contract answers: "Is the system ready to prepare for guarded real execution?"
    It does NOT authorize execution - it only signals readiness status.

    Args:
        requested_action: One of CREATE_CARD, PUBLISH_CARD, MAKE_SELLABLE,
            UPDATE_STOCK, UPDATE_PRICE, IMPORT_IMAGES, FULL_REAL_TEST.
        preflight_snapshot: Preflight artifact snapshot.
        listing_release_policy_contract: Listing release policy contract.
        product_real_state_noop_contract: Product real state no-op contract.
        guarded_noop_plan: Guarded no-op plan from B11.
        authorization_gate_snapshot: Authorization gate snapshot.
        warehouse_stock_readiness_contract: Warehouse/stock readiness contract.

    Returns:
        Dict with readiness status, blockers, and safety flags.
    """
    # Initialize result structure with safe defaults
    result = {
        "version": "real_execution_readiness_contract_v1",
        "requested_action": requested_action,
        "readiness_status": "NOT_READY",
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
        "create_card_ready": False,
        "publish_card_ready": False,
        "sellable_release_ready": False,
        "stock_update_ready": False,
        "price_update_ready": False,
        "image_import_ready": False,
        "would_call_ozon": False,
        "would_create_card": False,
        "would_publish": False,
        "would_update_stock": False,
        "would_update_price": False,
        "would_update_warehouse": False,
        "would_import_images": False,
        "blockers": [],
        "warnings": [],
        "inputs": {
            "preflight": _summarize_preflight(preflight_snapshot),
            "listing_release_policy": _summarize_listing_release_policy(listing_release_policy_contract),
            "product_real_state_noop": _summarize_product_real_state_noop(product_real_state_noop_contract),
            "guarded_noop_plan": _summarize_guarded_noop_plan(guarded_noop_plan),
            "authorization_gate": _summarize_authorization_gate(authorization_gate_snapshot),
            "warehouse_stock_readiness": _summarize_warehouse_stock_readiness(warehouse_stock_readiness_contract),
        },
        "safety": {
            "read_only": True,
            "db_write_allowed": False,
            "network_calls_allowed": False,
            "provider_calls_allowed": False,
            "secret_read_allowed": False,
            "browser_profile_read_allowed": False,
        },
    }

    blockers = []
    warnings = []

    # Extract key values from contracts
    real_state_status = None
    card_publish_policy_satisfied = False
    sellable_release_policy_satisfied = False
    auth_publish_allowed = False
    auth_blockers = []
    warehouse_ready = False
    stock_ready = False
    noop_final_decision = None
    noop_blockers = []
    preflight_score = 0
    preflight_quality_level = "LOW"

    if product_real_state_noop_contract:
        real_state_status = product_real_state_noop_contract.get("real_state_status")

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

    if warehouse_stock_readiness_contract:
        warehouse_ready = warehouse_stock_readiness_contract.get("warehouse_ready", False)
        stock_ready = warehouse_stock_readiness_contract.get("stock_ready", False)

    if guarded_noop_plan:
        noop_final_decision = guarded_noop_plan.get("final_decision")
        noop_blockers = guarded_noop_plan.get("blockers", [])

    if preflight_snapshot:
        preflight_score = preflight_snapshot.get("score", 0)
        preflight_quality_level = preflight_snapshot.get("quality_level", "LOW")

    # Rule 1: If guarded no-op plan is BLOCKED or NO_OP, propagate blockers
    if noop_final_decision in ("BLOCKED", "NO_OP"):
        for b in noop_blockers:
            if b not in blockers:
                blockers.append(b)

    # Rule 2: Product already exists - duplicate creation blocked
    if real_state_status == "ALREADY_EXISTS":
        if requested_action in ("CREATE_CARD", "PUBLISH_CARD", "FULL_REAL_TEST"):
            if "DUPLICATE_REAL_CARD_CREATION_BLOCKED" not in blockers:
                blockers.append("DUPLICATE_REAL_CARD_CREATION_BLOCKED")

    # Rule 3: Check sellable release policy
    if not sellable_release_policy_satisfied:
        if requested_action in ("MAKE_SELLABLE", "FULL_REAL_TEST"):
            if "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" not in blockers:
                blockers.append("REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED")

    # Rule 4: Check warehouse/stock readiness
    if not warehouse_ready or not stock_ready:
        if requested_action in ("MAKE_SELLABLE", "UPDATE_STOCK", "FULL_REAL_TEST"):
            if "STOCK_OR_WAREHOUSE_NOT_READY" not in blockers:
                blockers.append("STOCK_OR_WAREHOUSE_NOT_READY")

    # Rule 5: Check authorization gate blockers
    for b in auth_blockers:
        if b not in blockers:
            blockers.append(b)

    # Determine readiness status based on action and state

    # For new products with card policy ready
    if real_state_status == "NOT_CREATED":
        if card_publish_policy_satisfied and preflight_score >= 90:
            result["create_card_ready"] = True
            if not blockers:
                result["readiness_status"] = "READY_FOR_GUARDED_CREATE_CARD"

    # For sellable release
    if sellable_release_policy_satisfied and auth_publish_allowed and warehouse_ready and stock_ready:
        result["sellable_release_ready"] = True
        if not blockers and real_state_status == "ALREADY_EXISTS":
            result["readiness_status"] = "READY_FOR_GUARDED_SELLABLE_RELEASE"

    # Update readiness booleans based on state
    if real_state_status == "NOT_CREATED" and card_publish_policy_satisfied:
        result["create_card_ready"] = True

    if sellable_release_policy_satisfied:
        result["sellable_release_ready"] = auth_publish_allowed and warehouse_ready and stock_ready

    if warehouse_ready and stock_ready:
        result["stock_update_ready"] = True

    # Deduplicate blockers (stable order)
    seen_blockers = set()
    unique_blockers = []
    for b in blockers:
        if b not in seen_blockers:
            seen_blockers.add(b)
            unique_blockers.append(b)

    result["blockers"] = unique_blockers
    result["warnings"] = warnings

    # Safety: this contract never authorizes execution
    result["execution_allowed"] = False
    result["ozon_api_allowed"] = False
    result["real_write_allowed"] = False

    # All would_* flags remain False
    # This contract only signals readiness, never authorizes

    return result


def _summarize_preflight(snapshot: dict | None) -> dict:
    """Summarize preflight snapshot for inputs."""
    if not snapshot:
        return {"available": False}
    return {
        "available": True,
        "score": snapshot.get("score"),
        "quality_level": snapshot.get("quality_level"),
    }


def _summarize_listing_release_policy(contract: dict | None) -> dict:
    """Summarize listing release policy contract for inputs."""
    if not contract:
        return {"available": False}
    return {
        "available": True,
        "policy_status": contract.get("policy_status"),
        "card_publish_policy_satisfied": contract.get("card_publish_policy_satisfied", False),
        "sellable_release_policy_satisfied": contract.get("sellable_release_policy_satisfied", False),
    }


def _summarize_product_real_state_noop(contract: dict | None) -> dict:
    """Summarize product real state no-op contract for inputs."""
    if not contract:
        return {"available": False}
    return {
        "available": True,
        "real_state_status": contract.get("real_state_status"),
        "real_card_creation_action": contract.get("real_card_creation_action"),
        "duplicate_card_creation_allowed": contract.get("duplicate_card_creation_allowed", False),
    }


def _summarize_guarded_noop_plan(plan: dict | None) -> dict:
    """Summarize guarded no-op plan for inputs."""
    if not plan:
        return {"available": False}
    return {
        "available": True,
        "final_decision": plan.get("final_decision"),
        "blockers_count": len(plan.get("blockers", [])),
    }


def _summarize_authorization_gate(snapshot: dict | None) -> dict:
    """Summarize authorization gate snapshot for inputs."""
    if not snapshot:
        return {"available": False}
    return {
        "available": True,
        "authorization_status": snapshot.get("authorization_status"),
        "publish_allowed": snapshot.get("publish_allowed", False),
        "real_publish_blockers_count": len(snapshot.get("real_publish_blockers", [])),
    }


def _summarize_warehouse_stock_readiness(contract: dict | None) -> dict:
    """Summarize warehouse/stock readiness contract for inputs."""
    if not contract:
        return {"available": False}
    return {
        "available": True,
        "warehouse_ready": contract.get("warehouse_ready", False),
        "stock_ready": contract.get("stock_ready", False),
    }
