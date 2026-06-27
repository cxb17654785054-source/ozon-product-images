"""Product Real-State No-Op Contract.

Pure in-memory contract for deciding what the system would do when a product
already has real Ozon identifiers. This contract never authorizes real writes.

Core business rule:
If a product already has ozon_product_id and/or sku, the system must not
attempt duplicate real card creation. It should emit a no-op decision.
"""

from __future__ import annotations


def build_product_real_state_noop_contract(
    *,
    product_snapshot: dict | None = None,
    listing_release_policy_contract: dict | None = None,
    authorization_gate_snapshot: dict | None = None,
) -> dict:
    """Build a pure in-memory no-op contract for product real-state handling.

    This function is pure:
    - No DB reads
    - No filesystem reads/writes
    - No network calls
    - No Ozon calls
    - No env/secret/profile reads

    Args:
        product_snapshot: Product identity snapshot with ozon_product_id, sku, etc.
        listing_release_policy_contract: Release policy contract from B6.
        authorization_gate_snapshot: Authorization gate snapshot from B7.

    Returns:
        Contract dict with real-state status, actions, blockers, and safety flags.
    """
    blockers: list[str] = []
    warnings: list[str] = []

    # Extract product identity
    product_id = None
    offer_id = None
    ozon_product_id = None
    sku = None

    if product_snapshot:
        product_id = product_snapshot.get("product_id")
        offer_id = product_snapshot.get("offer_id")
        ozon_product_id = product_snapshot.get("ozon_product_id")
        sku = product_snapshot.get("sku")

    has_real_ozon_product = ozon_product_id is not None and ozon_product_id != ""
    has_real_sku = sku is not None and sku != ""

    # Determine real state status
    if product_id is None:
        real_state_status = "UNKNOWN"
        real_card_creation_action = "BLOCKED_UNKNOWN_STATE"
        blockers.append("REAL_PRODUCT_STATE_UNKNOWN")
    elif has_real_ozon_product or has_real_sku:
        real_state_status = "ALREADY_EXISTS"
        real_card_creation_action = "NO_OP_ALREADY_EXISTS"
        blockers.append("DUPLICATE_REAL_CARD_CREATION_BLOCKED")
        warnings.append(
            f"Product {product_id} already has real Ozon identifiers. "
            "Duplicate card creation is prevented."
        )
    else:
        real_state_status = "NOT_CREATED"
        # Check if card publish policy is satisfied
        card_publish_policy_satisfied = False
        if listing_release_policy_contract:
            card_publish_policy_satisfied = listing_release_policy_contract.get(
                "card_publish_policy_satisfied", False
            )

        if card_publish_policy_satisfied:
            real_card_creation_action = "READY_FOR_CREATE_CHECK"
        else:
            real_card_creation_action = "BLOCKED_CARD_POLICY_NOT_SATISFIED"
            blockers.append("CARD_PUBLISH_POLICY_NOT_SATISFIED")

    # Determine sellable release
    sellable_release_allowed = False
    if listing_release_policy_contract:
        sellable_release_policy_satisfied = listing_release_policy_contract.get(
            "sellable_release_policy_satisfied", False
        )
        if sellable_release_policy_satisfied:
            # Also check authorization gate if provided
            publish_allowed = True
            if authorization_gate_snapshot:
                publish_allowed = authorization_gate_snapshot.get("publish_allowed", False)
            sellable_release_allowed = publish_allowed

    if not sellable_release_allowed and real_state_status != "UNKNOWN":
        # Check if release policy blocker should be added
        if listing_release_policy_contract:
            sellable_satisfied = listing_release_policy_contract.get(
                "sellable_release_policy_satisfied", False
            )
            if not sellable_satisfied:
                if "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" not in blockers:
                    blockers.append("REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED")

    # Build contract
    contract = {
        "version": "product_real_state_noop_contract_v1",
        "product_identity": {
            "product_id": product_id,
            "offer_id": offer_id,
            "ozon_product_id": ozon_product_id,
            "sku": sku,
            "has_real_ozon_product": has_real_ozon_product,
            "has_real_sku": has_real_sku,
        },
        "real_state_status": real_state_status,
        "real_card_creation_action": real_card_creation_action,
        "duplicate_card_creation_allowed": False,
        "would_create_card": False,
        "would_publish": False,
        "would_update_stock": False,
        "would_update_price": False,
        "would_update_warehouse": False,
        "would_import_images": False,
        "sellable_release_allowed": sellable_release_allowed,
        "blockers": blockers,
        "warnings": warnings,
        "inputs": {
            "product_snapshot_summary": {
                "product_id": product_id,
                "has_ozon_product_id": has_real_ozon_product,
                "has_sku": has_real_sku,
            },
            "listing_release_policy_summary": {
                "policy_status": (
                    listing_release_policy_contract.get("policy_status")
                    if listing_release_policy_contract
                    else None
                ),
                "card_publish_policy_satisfied": (
                    listing_release_policy_contract.get("card_publish_policy_satisfied")
                    if listing_release_policy_contract
                    else None
                ),
                "sellable_release_policy_satisfied": (
                    listing_release_policy_contract.get("sellable_release_policy_satisfied")
                    if listing_release_policy_contract
                    else None
                ),
            },
            "authorization_gate_summary": {
                "authorization_status": (
                    authorization_gate_snapshot.get("authorization_status")
                    if authorization_gate_snapshot
                    else None
                ),
                "publish_allowed": (
                    authorization_gate_snapshot.get("publish_allowed")
                    if authorization_gate_snapshot
                    else None
                ),
            },
        },
        "safety": {
            "read_only": True,
            "ozon_api_allowed": False,
            "db_write_allowed": False,
            "provider_calls_allowed": False,
            "network_calls_allowed": False,
            "would_create_card": False,
            "would_publish": False,
            "would_update_stock": False,
            "would_update_price": False,
            "would_update_warehouse": False,
            "would_import_images": False,
        },
    }

    return contract
