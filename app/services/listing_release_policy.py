# -*- coding: utf-8 -*-
"""Listing release policy contract builder.

This module provides a pure function builder for generating listing release policy
contracts. It separates card publishing from sellable release:

1. Card publish policy: Can publish product card when quality + image gates pass.
   - Does NOT require stock > 0
   - Does NOT require warehouse_id
   - stock=0 is allowed for card publishing

2. Sellable release policy: Can make product sellable (available for purchase).
   - Requires card publish policy satisfied
   - Requires warehouse_ready=True
   - Requires stock_ready=True (stock > 0)
   - Requires release policy allowing sellable release

Key principle: No manual authorization semantics.
All blockers are automatic, derived from policy state.

Safety guarantees:
- Pure function: No external calls
- No DB reads/writes
- No .env reads
- No secret reads
- No Ozon API calls
- No provider calls
- No file reads/writes
"""
from __future__ import annotations


def build_listing_release_policy_contract(
    *,
    preflight_snapshot: dict | None = None,
    image_gate_snapshot: dict | None = None,
    warehouse_stock_readiness_contract: dict | None = None,
    execution_policy_snapshot: dict | None = None,
) -> dict:
    """Build listing release policy contract from input snapshots.

    Pure function: No external calls, no DB, no .env, no secrets.
    Only reads input snapshots and generates policy contract dict.

    Args:
        preflight_snapshot: Preflight quality report snapshot (optional).
            Expected keys:
            - score: int (quality score)
            - quality_level: str ("HIGH", "MEDIUM", "LOW", etc.)
            - blockers: list[str] (preflight blockers)
            - ready_for_high_quality_submit: bool

        image_gate_snapshot: Image quality gate snapshot (optional).
            Expected keys:
            - image_quality_gate_failed: bool
            - blockers: list[str] (image blockers, e.g. IMAGE_QUALITY_GATE_NOT_PASSED)

        warehouse_stock_readiness_contract: Warehouse/stock readiness contract (optional).
            Expected keys:
            - can_publish_card: bool
            - can_make_sellable: bool
            - warehouse_ready: bool
            - stock_ready: bool
            - blockers: list[str]

        execution_policy_snapshot: Execution policy snapshot (optional).
            Expected keys:
            - sellable_release_allowed: bool

    Returns:
        Policy contract dict with:
            - version: Contract version string
            - policy_status: "BLOCKED" | "CARD_PUBLISH_READY" | "SELLABLE_RELEASE_READY"
            - card_publish_policy_satisfied: bool
            - sellable_release_policy_satisfied: bool
            - quality_policy_satisfied: bool
            - image_policy_satisfied: bool
            - warehouse_stock_policy_satisfied: bool
            - can_publish_card: bool
            - can_make_sellable: bool
            - blockers: list[str]
            - warnings: list[str]
            - inputs: dict (summaries of input snapshots)
            - safety: dict (all write/provider flags False by design)
    """
    blockers = []
    warnings = []

    # --- Quality policy ---
    quality_policy_satisfied = False
    quality_details = {}

    if preflight_snapshot:
        score = preflight_snapshot.get("score", 0)
        quality_level = preflight_snapshot.get("quality_level", "")
        preflight_blockers = preflight_snapshot.get("blockers", [])
        ready_for_high_quality_submit = preflight_snapshot.get("ready_for_high_quality_submit", False)

        quality_details = {
            "score": score,
            "quality_level": quality_level,
            "preflight_blockers_count": len(preflight_blockers),
            "ready_for_high_quality_submit": ready_for_high_quality_submit,
        }

        # Quality policy satisfied when:
        # - score >= 100 (project uses 100 as perfect score)
        # - quality_level == "HIGH"
        # - no preflight blockers
        # - ready_for_high_quality_submit == True
        quality_policy_satisfied = (
            score >= 100
            and quality_level == "HIGH"
            and len(preflight_blockers) == 0
            and ready_for_high_quality_submit is True
        )

    if not quality_policy_satisfied:
        blockers.append("QUALITY_POLICY_NOT_SATISFIED")

    # --- Image policy ---
    image_policy_satisfied = False
    image_details = {}

    if image_gate_snapshot:
        image_quality_gate_failed = image_gate_snapshot.get("image_quality_gate_failed", False)
        image_blockers = image_gate_snapshot.get("blockers", [])

        image_details = {
            "image_quality_gate_failed": image_quality_gate_failed,
            "image_blockers_count": len(image_blockers),
            "has_image_human_review_required": "IMAGE_HUMAN_REVIEW_REQUIRED" in image_blockers,
            "has_image_quality_gate_not_passed": "IMAGE_QUALITY_GATE_NOT_PASSED" in image_blockers,
        }

        # Image policy satisfied when:
        # - image_quality_gate_failed == False
        # - no IMAGE_HUMAN_REVIEW_REQUIRED blocker
        # - no IMAGE_QUALITY_GATE_NOT_PASSED blocker
        image_policy_satisfied = (
            image_quality_gate_failed is False
            and "IMAGE_HUMAN_REVIEW_REQUIRED" not in image_blockers
            and "IMAGE_QUALITY_GATE_NOT_PASSED" not in image_blockers
        )

    if not image_policy_satisfied:
        blockers.append("IMAGE_POLICY_NOT_SATISFIED")

    # --- Warehouse/stock policy ---
    warehouse_stock_policy_satisfied = False
    can_publish_card_from_warehouse = True  # Default: card publish allowed
    can_make_sellable_from_warehouse = False  # Default: sellable blocked
    warehouse_stock_details = {}

    if warehouse_stock_readiness_contract:
        warehouse_ready = warehouse_stock_readiness_contract.get("warehouse_ready", False)
        stock_ready = warehouse_stock_readiness_contract.get("stock_ready", False)
        warehouse_stock_blockers = warehouse_stock_readiness_contract.get("blockers", [])
        can_publish_card_from_warehouse = warehouse_stock_readiness_contract.get("can_publish_card", True)
        can_make_sellable_from_warehouse = warehouse_stock_readiness_contract.get("can_make_sellable", False)

        warehouse_stock_details = {
            "warehouse_ready": warehouse_ready,
            "stock_ready": stock_ready,
            "warehouse_stock_blockers": warehouse_stock_blockers,
            "can_publish_card": can_publish_card_from_warehouse,
            "can_make_sellable": can_make_sellable_from_warehouse,
        }

        # Warehouse/stock policy for sellable release:
        # Requires warehouse_ready and stock_ready
        warehouse_stock_policy_satisfied = warehouse_ready and stock_ready

    # --- Execution policy ---
    sellable_release_allowed = False
    execution_details = {}

    if execution_policy_snapshot:
        sellable_release_allowed = execution_policy_snapshot.get("sellable_release_allowed", False)
        execution_details = {
            "sellable_release_allowed": sellable_release_allowed,
        }

    # Also check warehouse_stock_readiness_contract for sellable_release_allowed
    if warehouse_stock_readiness_contract:
        # Some systems embed sellable_release_allowed in the warehouse contract
        # Prefer explicit execution_policy_snapshot if both present
        if not execution_policy_snapshot:
            sellable_release_allowed = warehouse_stock_readiness_contract.get(
                "can_make_sellable", False
            )

    # --- Card publish policy ---
    # Satisfied when:
    # - quality policy satisfied
    # - image policy satisfied
    # - warehouse readiness contract has can_publish_card=True
    # Does NOT require stock > 0
    # Does NOT require warehouse_id
    card_publish_policy_satisfied = (
        quality_policy_satisfied
        and image_policy_satisfied
        and can_publish_card_from_warehouse
    )

    # --- Sellable release policy ---
    # Satisfied only when:
    # - card publish policy satisfied
    # - warehouse_stock_policy_satisfied (warehouse_ready + stock_ready)
    # - sellable_release_allowed
    sellable_release_policy_satisfied = (
        card_publish_policy_satisfied
        and warehouse_stock_policy_satisfied
        and sellable_release_allowed
    )

    if card_publish_policy_satisfied and not warehouse_stock_policy_satisfied:
        blockers.append("SELLABLE_RELEASE_WAREHOUSE_STOCK_NOT_READY")

    if not sellable_release_policy_satisfied:
        blockers.append("REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED")

    # --- Determine policy_status ---
    if sellable_release_policy_satisfied:
        policy_status = "SELLABLE_RELEASE_READY"
    elif card_publish_policy_satisfied:
        policy_status = "CARD_PUBLISH_READY"
    else:
        policy_status = "BLOCKED"

    # --- Warnings ---
    if card_publish_policy_satisfied and not sellable_release_policy_satisfied:
        warnings.append("CARD_PUBLISH_READY_BUT_SELLABLE_RELEASE_BLOCKED")

    if warehouse_stock_readiness_contract:
        stock = warehouse_stock_readiness_contract.get("stock", 0)
        if stock == 0 and card_publish_policy_satisfied:
            warnings.append("STOCK_ZERO_CARD_PUBLISHABLE")

    # --- Build inputs summary ---
    inputs = {
        "preflight": quality_details if preflight_snapshot else {"source": "missing"},
        "image_gate": image_details if image_gate_snapshot else {"source": "missing"},
        "warehouse_stock_readiness": warehouse_stock_details if warehouse_stock_readiness_contract else {"source": "missing"},
        "execution_policy": execution_details if execution_policy_snapshot else {"source": "missing"},
    }

    # --- Safety flags (all False by design) ---
    safety = {
        "read_only": True,
        "ozon_api_allowed": False,
        "would_publish": False,
        "would_update_stock": False,
        "would_update_price": False,
        "would_write_db": False,
        "provider_calls_allowed": False,
    }

    # --- Final can_publish_card and can_make_sellable ---
    # These are the effective results combining all policies
    can_publish_card = card_publish_policy_satisfied
    can_make_sellable = sellable_release_policy_satisfied

    return {
        "version": "listing_release_policy_contract_v1",
        "policy_status": policy_status,
        "card_publish_policy_satisfied": card_publish_policy_satisfied,
        "sellable_release_policy_satisfied": sellable_release_policy_satisfied,
        "quality_policy_satisfied": quality_policy_satisfied,
        "image_policy_satisfied": image_policy_satisfied,
        "warehouse_stock_policy_satisfied": warehouse_stock_policy_satisfied,
        "can_publish_card": can_publish_card,
        "can_make_sellable": can_make_sellable,
        "blockers": blockers,
        "warnings": warnings,
        "inputs": inputs,
        "safety": safety,
    }