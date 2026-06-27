"""Guarded Real-Test Operator Package.

Pure in-memory package builder that aggregates all preflight contracts
into a single top-level decision for the operator/control layer.

Does NOT:
- Call real Ozon API
- Write to DB
- Update stock, price, warehouse, product card, or images
- Read secrets or browser profiles
- Authorize real execution (this package only reports status)

This package is read-only and never authorizes execution.
"""
from __future__ import annotations

from typing import Any


def build_guarded_real_test_operator_package(
    *,
    product_snapshot: dict | None = None,
    preflight_snapshot: dict | None = None,
    listing_release_policy_contract: dict | None = None,
    product_real_state_noop_contract: dict | None = None,
    authorization_gate_snapshot: dict | None = None,
    guarded_noop_plan: dict | None = None,
    real_execution_readiness_contract: dict | None = None,
) -> dict:
    """Build guarded real-test operator package.

    This package aggregates the current state of all preflight contracts
    and produces a single top-level decision for the operator/control layer.

    It does NOT authorize execution - it only reports the aggregated status.

    Args:
        product_snapshot: Product identity snapshot (product_id, offer_id, etc).
        preflight_snapshot: Preflight artifact snapshot.
        listing_release_policy_contract: Listing release policy contract.
        product_real_state_noop_contract: Product real state no-op contract.
        authorization_gate_snapshot: Authorization gate snapshot.
        guarded_noop_plan: Guarded no-op plan from B11.
        real_execution_readiness_contract: Real execution readiness contract from B15.

    Returns:
        Dict with package_status, final_decision, operator_view, safety flags, and blockers.
    """
    # Initialize result with safe defaults
    result = {
        "version": "guarded_real_test_operator_package_v1",
        "mode": "read_only_operator_package",
        "package_status": "BLOCKED",
        "final_decision": {
            "decision": "DO_NOT_EXECUTE_REAL_ACTIONS",
            "execution_allowed": False,
            "real_write_allowed": False,
            "ozon_api_allowed": False,
            "reason": "Default safe behavior: missing inputs or blocked state",
        },
        "product_identity": {
            "product_id": None,
            "offer_id": None,
            "ozon_product_id": None,
            "sku": None,
            "real_state_status": None,
        },
        "summary": {
            "quality_status": "UNKNOWN",
            "image_status": "UNKNOWN",
            "card_publish_status": "UNKNOWN",
            "sellable_release_status": "UNKNOWN",
            "real_state_status": "UNKNOWN",
            "noop_plan_status": "UNKNOWN",
            "real_execution_readiness_status": "UNKNOWN",
            "image_gate_status": "UNKNOWN",
        },
        "blockers": [],
        "warnings": [],
        "operator_view": {
            "what_is_ready": [],
            "what_is_blocked": [],
            "next_allowed_system_action": "GUARDED_NOOP_PREVIEW_ONLY",
            "next_forbidden_actions": [
                "CREATE_CARD",
                "PUBLISH_CARD",
                "MAKE_SELLABLE",
                "UPDATE_STOCK",
                "UPDATE_PRICE",
                "IMPORT_IMAGES",
                "FULL_REAL_TEST_EXECUTION",
            ],
        },
        "inputs": {
            "preflight": _summarize_preflight(preflight_snapshot),
            "listing_release_policy": _summarize_listing_release_policy(listing_release_policy_contract),
            "product_real_state_noop": _summarize_product_real_state_noop(product_real_state_noop_contract),
            "authorization_gate": _summarize_authorization_gate(authorization_gate_snapshot),
            "guarded_noop_plan": _summarize_guarded_noop_plan(guarded_noop_plan),
            "real_execution_readiness": _summarize_real_execution_readiness(real_execution_readiness_contract),
        },
        "safety": {
            "read_only": True,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "db_write_allowed": False,
            "network_calls_allowed": False,
            "provider_calls_allowed": False,
            "secret_read_allowed": False,
            "browser_profile_read_allowed": False,
            "would_call_ozon": False,
            "would_create_card": False,
            "would_publish": False,
            "would_update_stock": False,
            "would_update_price": False,
            "would_import_images": False,
        },
    }

    blockers = []
    warnings = []
    what_is_ready = []
    what_is_blocked = []

    # Extract product identity from product_snapshot first, then enrich from product_real_state_noop_contract
    if product_snapshot:
        result["product_identity"]["product_id"] = product_snapshot.get("product_id")
        result["product_identity"]["offer_id"] = product_snapshot.get("offer_id")
        result["product_identity"]["ozon_product_id"] = product_snapshot.get("ozon_product_id")
        result["product_identity"]["sku"] = product_snapshot.get("sku")

    # Enrich product identity from product_real_state_noop_contract if available
    if product_real_state_noop_contract:
        identity_from_contract = product_real_state_noop_contract.get("product_identity", {})
        # Only override if contract has more complete values
        if identity_from_contract.get("offer_id") and not result["product_identity"]["offer_id"]:
            result["product_identity"]["offer_id"] = identity_from_contract.get("offer_id")
        if identity_from_contract.get("ozon_product_id") and not result["product_identity"]["ozon_product_id"]:
            result["product_identity"]["ozon_product_id"] = identity_from_contract.get("ozon_product_id")
        if identity_from_contract.get("sku") and not result["product_identity"]["sku"]:
            result["product_identity"]["sku"] = identity_from_contract.get("sku")

    # Extract key values from contracts
    real_state_status = None
    card_publish_policy_satisfied = False
    sellable_release_policy_satisfied = False
    auth_publish_allowed = False
    auth_blockers = []
    noop_final_decision = None
    noop_blockers = []
    readiness_status = None
    readiness_blockers = []
    preflight_score = 0
    preflight_quality_level = "LOW"

    if product_real_state_noop_contract:
        real_state_status = product_real_state_noop_contract.get("real_state_status")
        result["product_identity"]["real_state_status"] = real_state_status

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

    if guarded_noop_plan:
        noop_final_decision = guarded_noop_plan.get("final_decision")
        noop_blockers = guarded_noop_plan.get("blockers", [])

    if real_execution_readiness_contract:
        readiness_status = real_execution_readiness_contract.get("readiness_status")
        readiness_blockers = real_execution_readiness_contract.get("blockers", [])

    if preflight_snapshot:
        preflight_score = preflight_snapshot.get("score", 0)
        preflight_quality_level = preflight_snapshot.get("quality_level", "LOW")

    # Determine quality status
    if preflight_score >= 90 and preflight_quality_level == "HIGH":
        result["summary"]["quality_status"] = "PASS"
        what_is_ready.append("PRODUCT_QUALITY_READY")
    elif preflight_score >= 70:
        result["summary"]["quality_status"] = "MEDIUM"
        what_is_blocked.append("PRODUCT_QUALITY_NOT_HIGH")
    else:
        result["summary"]["quality_status"] = "LOW"
        what_is_blocked.append("PRODUCT_QUALITY_NOT_READY")

    # Determine image status - check if image gate passed
    image_gate_failed = False
    if authorization_gate_snapshot:
        image_gate_failed = authorization_gate_snapshot.get("image_quality_gate_failed", False)
        # Also check for image blockers in auth blockers
        auth_blockers_list = authorization_gate_snapshot.get("real_publish_blockers", [])
        if "IMAGE_QUALITY_GATE_NOT_PASSED" in auth_blockers_list or "IMAGE_HUMAN_REVIEW_REQUIRED" in auth_blockers_list:
            image_gate_failed = True

    if not image_gate_failed:
        result["summary"]["image_status"] = "IMAGE_GATE_READY"
        result["summary"]["image_gate_status"] = "PASS"
        what_is_ready.append("IMAGE_GATE_READY")
    else:
        result["summary"]["image_status"] = "IMAGE_GATE_NOT_READY"
        result["summary"]["image_gate_status"] = "BLOCKED"
        what_is_blocked.append("IMAGE_GATE_NOT_READY")

    # Determine real state status
    if real_state_status:
        result["summary"]["real_state_status"] = real_state_status
        if real_state_status == "ALREADY_EXISTS":
            what_is_blocked.append("DUPLICATE_REAL_CARD_CREATION_BLOCKED")
            blockers.append("DUPLICATE_REAL_CARD_CREATION_BLOCKED")
        elif real_state_status == "NOT_CREATED":
            what_is_ready.append("PRODUCT_NOT_YET_CREATED")
        elif real_state_status == "UNKNOWN":
            what_is_blocked.append("REAL_PRODUCT_STATE_UNKNOWN")
            blockers.append("REAL_PRODUCT_STATE_UNKNOWN")

    # Determine card publish status
    if card_publish_policy_satisfied:
        result["summary"]["card_publish_status"] = "CARD_PUBLISH_READY"
        what_is_ready.append("CARD_PUBLISH_POLICY_READY")
    else:
        result["summary"]["card_publish_status"] = "CARD_PUBLISH_NOT_READY"
        what_is_blocked.append("CARD_PUBLISH_POLICY_NOT_READY")

    # Determine sellable release status
    if sellable_release_policy_satisfied:
        result["summary"]["sellable_release_status"] = "READY"
        what_is_ready.append("SELLABLE_RELEASE_READY")
    else:
        result["summary"]["sellable_release_status"] = "BLOCKED"
        what_is_blocked.append("SELLABLE_RELEASE_NOT_READY")
        blockers.append("REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED")

    # Determine noop plan status
    if noop_final_decision:
        result["summary"]["noop_plan_status"] = noop_final_decision
        if noop_final_decision == "BLOCKED":
            what_is_blocked.append("NOOP_PLAN_BLOCKED")
        elif noop_final_decision == "NO_OP":
            what_is_ready.append("NOOP_PLAN_NO_OP")

    # Determine real execution readiness status
    if readiness_status:
        result["summary"]["real_execution_readiness_status"] = readiness_status
        if readiness_status == "NOT_READY":
            what_is_blocked.append("REAL_EXECUTION_NOT_READY")
        elif readiness_status == "READY_FOR_GUARDED_CREATE_CARD":
            what_is_ready.append("REAL_EXECUTION_READY_FOR_CREATE_CARD")
        elif readiness_status == "READY_FOR_GUARDED_SELLABLE_RELEASE":
            what_is_ready.append("REAL_EXECUTION_READY_FOR_SELLABLE")

    # Propagate blockers from noop plan
    for b in noop_blockers:
        if b not in blockers:
            blockers.append(b)

    # Propagate blockers from real execution readiness
    for b in readiness_blockers:
        if b not in blockers:
            blockers.append(b)

    # Propagate blockers from authorization gate
    for b in auth_blockers:
        if b not in blockers:
            blockers.append(b)

    # Rule 1: Real execution readiness NOT_READY => package blocked
    if readiness_status == "NOT_READY":
        result["package_status"] = "BLOCKED"
        result["final_decision"]["decision"] = "DO_NOT_EXECUTE_REAL_ACTIONS"
        result["final_decision"]["reason"] = "Real execution readiness is NOT_READY"

    # Rule 2: Guarded no-op plan BLOCKED => package blocked
    elif noop_final_decision == "BLOCKED":
        result["package_status"] = "BLOCKED"
        result["final_decision"]["decision"] = "DO_NOT_EXECUTE_REAL_ACTIONS"
        result["final_decision"]["reason"] = "Guarded no-op plan is BLOCKED"

    # Rule 3: Product already exists => create/publish forbidden
    elif real_state_status == "ALREADY_EXISTS":
        result["package_status"] = "BLOCKED"
        result["final_decision"]["decision"] = "DO_NOT_EXECUTE_REAL_ACTIONS"
        result["final_decision"]["reason"] = "Product already exists on Ozon; duplicate creation blocked"

    # Rule 4: Future readiness for guarded create-card (but still no execution)
    elif readiness_status == "READY_FOR_GUARDED_CREATE_CARD":
        result["package_status"] = "READY_FOR_FUTURE_GUARDED_EXECUTION"
        result["final_decision"]["decision"] = "DO_NOT_EXECUTE_REAL_ACTIONS"
        result["final_decision"]["reason"] = "Card policy ready, but execution not authorized by this package"
        result["operator_view"]["next_allowed_system_action"] = "GUARDED_NOOP_PREVIEW_ONLY"
        what_is_ready.append("FUTURE_GUARDED_CREATE_CARD_READY")

    # Rule 5: Future readiness for guarded sellable release (but still no execution)
    elif readiness_status == "READY_FOR_GUARDED_SELLABLE_RELEASE":
        result["package_status"] = "READY_FOR_FUTURE_GUARDED_EXECUTION"
        result["final_decision"]["decision"] = "DO_NOT_EXECUTE_REAL_ACTIONS"
        result["final_decision"]["reason"] = "Sellable release conditions ready, but execution not authorized by this package"
        result["operator_view"]["next_allowed_system_action"] = "GUARDED_NOOP_PREVIEW_ONLY"
        what_is_ready.append("FUTURE_GUARDED_SELLABLE_READY")

    # Default: blocked if any blockers exist
    elif blockers:
        result["package_status"] = "BLOCKED"
        result["final_decision"]["decision"] = "DO_NOT_EXECUTE_REAL_ACTIONS"
        result["final_decision"]["reason"] = f"Blockers present: {len(blockers)} issues"

    # Even in READY state, execution is never authorized by this package
    result["final_decision"]["execution_allowed"] = False
    result["final_decision"]["real_write_allowed"] = False
    result["final_decision"]["ozon_api_allowed"] = False

    # Deduplicate blockers (stable order)
    seen_blockers = set()
    unique_blockers = []
    for b in blockers:
        if b not in seen_blockers:
            seen_blockers.add(b)
            unique_blockers.append(b)

    result["blockers"] = unique_blockers
    result["warnings"] = warnings
    result["operator_view"]["what_is_ready"] = what_is_ready
    result["operator_view"]["what_is_blocked"] = what_is_blocked

    # Safety flags - all False, never authorizes real writes
    result["safety"]["execution_allowed"] = False
    result["safety"]["ozon_api_allowed"] = False
    result["safety"]["real_write_allowed"] = False

    return result


def _summarize_preflight(snapshot: dict | None) -> dict:
    """Summarize preflight snapshot for inputs."""
    if not snapshot:
        return {"available": False}
    return {
        "available": True,
        "score": snapshot.get("score"),
        "quality_level": snapshot.get("quality_level"),
        "blockers_count": len(snapshot.get("blockers", [])),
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


def _summarize_guarded_noop_plan(plan: dict | None) -> dict:
    """Summarize guarded no-op plan for inputs."""
    if not plan:
        return {"available": False}
    return {
        "available": True,
        "final_decision": plan.get("final_decision"),
        "blockers_count": len(plan.get("blockers", [])),
        "reasons_count": len(plan.get("reasons", [])),
    }


def _summarize_real_execution_readiness(contract: dict | None) -> dict:
    """Summarize real execution readiness contract for inputs."""
    if not contract:
        return {"available": False}
    return {
        "available": True,
        "readiness_status": contract.get("readiness_status"),
        "execution_allowed": contract.get("execution_allowed", False),
        "blockers_count": len(contract.get("blockers", [])),
    }