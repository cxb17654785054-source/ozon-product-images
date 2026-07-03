# -*- coding: utf-8 -*-
"""One-Click Snapshot Aggregator for C1 Action Plan.

This module aggregates all required snapshots for C1 one_click_listing_action_plan
from a single product_id input. It is intentionally read-only and safe:

- No DB reads (requires pre-fetched product data as input)
- No Ozon API calls
- No real execution
- No credential reads
- No file writes

The aggregator collects:
1. product_identity_snapshot
2. preflight_snapshot
3. product_real_state_snapshot
4. warehouse_stock_readiness_snapshot
5. listing_release_policy_snapshot
6. pricing_snapshot
7. image_readiness_snapshot
8. authorization_snapshot

Key principle: Missing evidence should return UNKNOWN/BLOCKED, not fake READY.
"""
from __future__ import annotations

from typing import Any

from app.services.one_click_transport_payload_builder import select_system_image_candidate


VERSION = "one_click_snapshot_aggregator_v1"


def build_product_identity_snapshot(
    product_id: int | None = None,
    offer_id: str | None = None,
    ozon_product_id: int | None = None,
    sku: int | None = None,
    product_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build product identity snapshot from available data.

    Args:
        product_id: Local product ID
        offer_id: Ozon offer ID
        ozon_product_id: Ozon product ID (if exists)
        sku: Ozon SKU
        product_data: Optional product data dict with any of the above

    Returns:
        Product identity snapshot dict
    """
    if product_data:
        product_id = product_id or product_data.get("product_id") or product_data.get("id")
        offer_id = offer_id or product_data.get("offer_id") or product_data.get("offerId")
        ozon_product_id = ozon_product_id or product_data.get("ozon_product_id")
        sku = sku or product_data.get("sku")

    # Phase 2.22: Include name/title and category fields for action plan
    name = product_data.get("name") if product_data else None
    title_ru_seo = product_data.get("title_ru_seo") if product_data else None
    title = product_data.get("title") if product_data else None
    description_category_id = product_data.get("description_category_id") if product_data else None
    ozon_category_id = product_data.get("ozon_category_id") if product_data else None
    category_id = product_data.get("category_id") if product_data else None

    return {
        "product_id": product_id,
        "offer_id": offer_id,
        "ozon_product_id": ozon_product_id,
        "sku": sku,
        "name": name,
        "title_ru_seo": title_ru_seo,
        "title": title,
        "description_category_id": description_category_id,
        "ozon_category_id": ozon_category_id,
        "category_id": category_id,
    }


def build_preflight_snapshot(
    product_data: dict[str, Any] | None = None,
    preflight_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build preflight snapshot from product data or preflight report.

    Args:
        product_data: Product data dict with quality fields
        preflight_report: Pre-built preflight report

    Returns:
        Preflight snapshot dict with quality gate info
    """
    if preflight_report:
        return {
            "score": preflight_report.get("score", 0),
            "quality_level": preflight_report.get("quality_level", "UNKNOWN"),
            "ready_for_high_quality_submit": preflight_report.get("ready_for_high_quality_submit", False),
            "blockers": preflight_report.get("blockers", []),
            "has_cyrillic_title": preflight_report.get("has_cyrillic_title"),
            "has_cyrillic_description": preflight_report.get("has_cyrillic_description"),
            "has_valid_category": preflight_report.get("has_valid_category"),
            "has_images": preflight_report.get("has_images"),
        }

    if not product_data:
        return {
            "score": 0,
            "quality_level": "UNKNOWN",
            "ready_for_high_quality_submit": False,
            "blockers": ["PREFLIGHT_REPORT_MISSING"],
        }

    # Infer from product data
    score = 0
    blockers = []

    # Check title
    has_title = bool(product_data.get("title_ru_seo") or product_data.get("name"))
    if not has_title:
        blockers.append("TITLE_MISSING")

    # Check category
    has_category = bool(product_data.get("ozon_category_id"))
    if not has_category:
        blockers.append("CATEGORY_MISSING")

    # Check images
    images = product_data.get("images") or product_data.get("all_images")
    has_images = bool(images)
    if not has_images:
        blockers.append("IMAGES_MISSING")

    # Check price
    sell_price_rub = _float_or_none(product_data.get("sell_price_rub"))
    has_price = bool(sell_price_rub is not None and sell_price_rub > 0)
    if not has_price:
        blockers.append("PRICE_MISSING")

    # Calculate basic score
    if has_title:
        score += 20
    if has_category:
        score += 20
    if has_images:
        score += 20
    if has_price:
        score += 20
    if product_data.get("rich_description"):
        score += 20

    ready_for_high_quality_submit = score >= 90 and len(blockers) == 0

    return {
        "score": score,
        "quality_level": "HIGH" if ready_for_high_quality_submit else "MEDIUM" if score >= 60 else "LOW",
        "ready_for_high_quality_submit": ready_for_high_quality_submit,
        "blockers": blockers,
        "has_cyrillic_title": bool(product_data.get("title_ru_seo")),
        "has_cyrillic_description": bool(product_data.get("rich_description")),
        "has_valid_category": has_category,
        "has_images": has_images,
    }


def build_product_real_state_snapshot(
    product_data: dict[str, Any] | None = None,
    ozon_product_id: int | None = None,
    sku: int | None = None,
    product_real_state_archive: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build product real state snapshot.

    Determines if product already exists on Ozon.
    Uses trusted identity sources in priority order:
    1. product_real_state_archive (from real Ozon probe) - TRUSTED
    2. product_data ozon_product_id/sku - DB/fixture data
    3. Explicit ozon_product_id/sku parameters - caller provided

    Args:
        product_data: Product data with ozon_product_id/sku
        ozon_product_id: Ozon product ID (if known)
        sku: Ozon SKU (if known)
        product_real_state_archive: Archive from real Ozon probe (trusted)

    Returns:
        Product real state snapshot dict with:
        - real_state_status: "ALREADY_EXISTS" | "NOT_CREATED"
        - has_real_ozon_product: bool
        - has_real_sku: bool
        - ozon_product_id: int | None
        - sku: int | None
        - identity_source: "REAL_STATE_ARCHIVE" | "DB" | "CALLER" | "MISSING"
        - evidence_status: "TRUSTED" | "UNVERIFIED" | "MISSING"
    """
    # Priority 1: Real state archive (from real Ozon probe) - TRUSTED
    if not product_real_state_archive and product_data:
        product_real_state_archive = product_data.get("one_click_state_probe")

    if product_real_state_archive:
        archive_status = product_real_state_archive.get("identity_status")
        product_found = product_real_state_archive.get("product_found", False)
        identity_matched = product_real_state_archive.get("identity_matched", False)

        if product_found and identity_matched:
            # Trusted evidence from real Ozon probe
            return {
                "real_state_status": "ALREADY_EXISTS",
                "has_real_ozon_product": True,
                "has_real_sku": product_real_state_archive.get("remote_sku") is not None,
                "ozon_product_id": product_real_state_archive.get("ozon_product_id"),
                "sku": product_real_state_archive.get("remote_sku"),
                "identity_source": "REAL_STATE_ARCHIVE",
                "evidence_status": "TRUSTED",
            }
        if product_found and not identity_matched:
            return {
                "real_state_status": "IDENTITY_CONFLICT",
                "has_real_ozon_product": False,
                "has_real_sku": False,
                "ozon_product_id": product_real_state_archive.get("ozon_product_id"),
                "sku": product_real_state_archive.get("remote_sku"),
                "identity_source": "REAL_STATE_ARCHIVE",
                "evidence_status": "CONFLICTED",
            }
        if archive_status == "NOT_FOUND" or not product_found:
            return {
                "real_state_status": "NOT_CREATED",
                "has_real_ozon_product": False,
                "has_real_sku": False,
                "ozon_product_id": None,
                "sku": None,
                "identity_source": "REAL_STATE_ARCHIVE",
                "evidence_status": "TRUSTED",
            }

    # Priority 2: Product data (DB or fixture)
    if product_data:
        ozon_product_id = ozon_product_id or product_data.get("ozon_product_id")
        sku = sku or product_data.get("sku")

    has_real_ozon_product = ozon_product_id is not None and ozon_product_id > 0
    has_real_sku = sku is not None and sku > 0

    # Determine identity source and evidence status
    if has_real_ozon_product or has_real_sku:
        real_state_status = "ALREADY_EXISTS"
        # Determine source based on what was provided
        if product_data and (product_data.get("ozon_product_id") or product_data.get("sku")):
            identity_source = "DB"
        else:
            identity_source = "CALLER"
        evidence_status = "UNVERIFIED"  # Not from real probe, so unverified
    else:
        real_state_status = "NOT_CREATED"
        identity_source = "MISSING"
        evidence_status = "MISSING"

    return {
        "real_state_status": real_state_status,
        "has_real_ozon_product": has_real_ozon_product,
        "has_real_sku": has_real_sku,
        "ozon_product_id": ozon_product_id,
        "sku": sku,
        "identity_source": identity_source,
        "evidence_status": evidence_status,
    }


def build_warehouse_stock_readiness_snapshot(
    product_data: dict[str, Any] | None = None,
    warehouse_id: int | None = None,
    stock: int | None = None,
    warehouse_stock_contract: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build warehouse/stock readiness snapshot.

    Args:
        product_data: Product data with warehouse/stock info
        warehouse_id: Ozon warehouse ID
        stock: Stock quantity
        warehouse_stock_contract: Pre-built warehouse stock contract

    Returns:
        Warehouse stock readiness snapshot
    """
    if warehouse_stock_contract:
        return {
            "warehouse_ready": warehouse_stock_contract.get("warehouse_ready", False),
            "stock_ready": warehouse_stock_contract.get("stock_ready", False),
            "can_publish_card": warehouse_stock_contract.get("can_publish_card", True),
            "can_make_sellable": warehouse_stock_contract.get("can_make_sellable", False),
            "warehouse_id": warehouse_stock_contract.get("warehouse_id"),
            "stock": warehouse_stock_contract.get("stock", 0),
            "blockers": warehouse_stock_contract.get("blockers", []),
        }

    if product_data:
        warehouse_id = warehouse_id or product_data.get("warehouse_id")
        stock = stock if stock is not None else product_data.get("stock", 0)
        state_probe = product_data.get("one_click_state_probe") or {}
    else:
        state_probe = {}

    warehouse_id = _int_or_none(warehouse_id)
    stock = _int_or_none(stock)
    current_warehouse_id = _int_or_none(state_probe.get("warehouse_id"))
    current_stock = _int_or_none(state_probe.get("current_stock"))
    warehouse_ready = warehouse_id is not None and warehouse_id > 0
    stock_ready = stock is not None and stock > 0
    can_publish_card = True  # Card publish doesn't require warehouse/stock
    can_make_sellable = warehouse_ready and stock_ready
    stock_applied = (
        warehouse_ready
        and stock_ready
        and current_warehouse_id == warehouse_id
        and current_stock == stock
    )

    blockers = []
    if not warehouse_ready:
        blockers.append("WAREHOUSE_ID_MISSING")
    if not stock_ready:
        blockers.append("STOCK_NOT_READY")

    return {
        "warehouse_ready": warehouse_ready,
        "stock_ready": stock_ready,
        "can_publish_card": can_publish_card,
        "can_make_sellable": can_make_sellable,
        "warehouse_id": warehouse_id,
        "stock": stock or 0,
        "current_warehouse_id": current_warehouse_id,
        "current_stock": current_stock,
        "stock_applied": stock_applied,
        "blockers": blockers,
    }


def build_listing_release_policy_snapshot(
    product_data: dict[str, Any] | None = None,
    preflight_snapshot: dict[str, Any] | None = None,
    warehouse_stock_snapshot: dict[str, Any] | None = None,
    sellable_release_allowed: bool = False,
) -> dict[str, Any]:
    """Build listing release policy snapshot.

    Determines if card can be published and if product can be made sellable.

    Args:
        product_data: Product data
        preflight_snapshot: Preflight quality snapshot
        warehouse_stock_snapshot: Warehouse/stock readiness snapshot
        sellable_release_allowed: Whether sellable release is allowed by policy

    Returns:
        Listing release policy snapshot
    """
    # Card publish policy: for from-zero candidates, policy is satisfied if:
    # 1. Product has offer_id
    # 2. Product has name/title
    # 3. Product has category (description_category_id/ozon_category_id/category_id)
    # 4. Product has type_id
    # Preflight is for quality checks, not required for basic card creation

    # Existing Ozon cards do not need from-zero create-card fields again.
    has_existing_card = bool(product_data and (
        product_data.get("ozon_product_id") or product_data.get("sku")
    ))

    # Check basic card creation fields
    has_offer_id = bool(product_data and product_data.get("offer_id"))
    has_name = bool(product_data and (
        product_data.get("name") or
        product_data.get("title_ru_seo") or
        product_data.get("title")
    ))
    has_category = bool(product_data and (
        product_data.get("description_category_id") or
        product_data.get("ozon_category_id") or
        product_data.get("category_id")
    ))
    has_type_id = bool(product_data and (
        product_data.get("ozon_type_id") or
        product_data.get("type_id") or
        product_data.get("_type_id")
    ))

    # For from-zero candidates: card publish policy satisfied if all basic fields present
    card_publish_policy_satisfied = (
        has_existing_card
        or (has_offer_id and has_name and has_category and has_type_id)
    )

    # Sellable release policy: requires warehouse/stock + card publish
    warehouse_ready = False
    stock_ready = False
    if warehouse_stock_snapshot:
        warehouse_ready = warehouse_stock_snapshot.get("warehouse_ready", False)
        stock_ready = warehouse_stock_snapshot.get("stock_ready", False)

    sellable_release_policy_satisfied = (
        card_publish_policy_satisfied
        and warehouse_ready
        and stock_ready
        and sellable_release_allowed
    )

    return {
        "card_publish_policy_satisfied": card_publish_policy_satisfied,
        "sellable_release_policy_satisfied": sellable_release_policy_satisfied,
        "policy_status": "CARD_PUBLISH_READY" if card_publish_policy_satisfied else "BLOCKED",
        "sellable_release_allowed": sellable_release_allowed,
    }


def build_pricing_snapshot(
    product_data: dict[str, Any] | None = None,
    price: float | None = None,
    currency_code: str = "RUB",
) -> dict[str, Any]:
    """Build pricing snapshot.

    Args:
        product_data: Product data with price info
        price: Product price
        currency_code: Currency code

    Returns:
        Pricing snapshot
    """
    if product_data:
        price = price if price is not None else product_data.get("sell_price_rub")
        state_probe = product_data.get("one_click_state_probe") or {}
    else:
        state_probe = {}

    price = _float_or_none(price)
    current_price = _float_or_none(state_probe.get("current_price"))
    price_ready = price is not None and price > 0
    price_applied = (
        price_ready
        and current_price is not None
        and current_price == price
    )

    return {
        "price": price,
        "current_price": current_price,
        "currency_code": currency_code,
        "price_ready": price_ready,
        "price_applied": price_applied,
    }


def build_image_readiness_snapshot(
    product_data: dict[str, Any] | None = None,
    images: list[str] | None = None,
    main_image: str | None = None,
) -> dict[str, Any]:
    """Build image readiness snapshot.

    Args:
        product_data: Product data with image info
        images: List of image URLs
        main_image: Main/primary image URL

    Returns:
        Image readiness snapshot
    """
    if product_data:
        if images is None:
            import json
            images_str = product_data.get("images") or product_data.get("all_images") or "[]"
            try:
                images = json.loads(images_str) if isinstance(images_str, str) else images_str
            except (json.JSONDecodeError, TypeError):
                images = []
        if main_image is None:
            main_image = product_data.get("main_image")
        state_probe = product_data.get("one_click_state_probe") or {}
    else:
        state_probe = {}

    images_list = images or []
    has_images = len(images_list) > 0
    has_main_image = bool(main_image)
    selected_candidate = None

    if not has_images and not has_main_image and product_data:
        selected_candidate = select_system_image_candidate(product_data)
        if selected_candidate:
            images_list = [selected_candidate["url"]]
            main_image = selected_candidate["url"]
            has_images = True
            has_main_image = True

    images_ready = has_images and has_main_image

    images_imported = bool(state_probe.get("images_imported", False))

    snapshot = {
        "images_ready": images_ready,
        "main_image_ready": has_main_image,
        "images_imported": images_imported,
        "image_count": len(images_list),
        "images": images_list[:5] if images_list else [],  # Limit to first 5 for summary
        "main_image": main_image,
    }
    if selected_candidate:
        snapshot["image_selection"] = selected_candidate["metadata"]
    return snapshot


def build_authorization_snapshot(
    product_data: dict[str, Any] | None = None,
    authorization_gate: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build authorization snapshot for C1 action plan.

    By default, authorization is BLOCKED. Real authorization requires
    explicit operator confirmation.

    Args:
        product_data: Product data
        authorization_gate: Pre-built authorization gate

    Returns:
        Authorization snapshot
    """
    if authorization_gate:
        return {
            "publish_allowed": authorization_gate.get("publish_allowed", False),
            "authorization_status": authorization_gate.get("authorization_status", "BLOCKED"),
            "blockers": authorization_gate.get("blockers", []),
        }

    return {
        "publish_allowed": False,
        "authorization_status": "BLOCKED",
        "blockers": ["AUTHORIZATION_NOT_GRANTED"],
    }


def aggregate_one_click_snapshots(
    product_id: int,
    product_data: dict[str, Any] | None = None,
    preflight_report: dict[str, Any] | None = None,
    warehouse_stock_contract: dict[str, Any] | None = None,
    authorization_gate: dict[str, Any] | None = None,
    warehouse_id: int | None = None,
    stock: int | None = None,
    sellable_release_allowed: bool = False,
    product_real_state_archive: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate all snapshots required for C1 action plan.

    This is the main aggregator function that collects all required inputs
    from product_id and optional additional data.

    Args:
        product_id: Local product ID (required)
        product_data: Product data dict (from DB or API)
        preflight_report: Pre-built preflight report
        warehouse_stock_contract: Pre-built warehouse stock contract
        authorization_gate: Pre-built authorization gate
        warehouse_id: Warehouse ID (if known)
        stock: Stock quantity (if known)
        sellable_release_allowed: Whether sellable release is allowed
        product_real_state_archive: Archive from real Ozon probe (trusted identity)

    Returns:
        Aggregated snapshots dict with all C1 inputs
    """
    product_data = product_data or {}

    # Build individual snapshots
    product_identity_snapshot = build_product_identity_snapshot(
        product_id=product_id,
        product_data=product_data,
    )

    preflight_snapshot = build_preflight_snapshot(
        product_data=product_data,
        preflight_report=preflight_report,
    )

    product_real_state_snapshot = build_product_real_state_snapshot(
        product_data=product_data,
        product_real_state_archive=product_real_state_archive,
    )

    warehouse_stock_snapshot = build_warehouse_stock_readiness_snapshot(
        product_data=product_data,
        warehouse_id=warehouse_id,
        stock=stock,
        warehouse_stock_contract=warehouse_stock_contract,
    )

    listing_release_policy_snapshot = build_listing_release_policy_snapshot(
        product_data=product_data,
        preflight_snapshot=preflight_snapshot,
        warehouse_stock_snapshot=warehouse_stock_snapshot,
        sellable_release_allowed=sellable_release_allowed,
    )

    pricing_snapshot = build_pricing_snapshot(
        product_data=product_data,
    )

    image_readiness_snapshot = build_image_readiness_snapshot(
        product_data=product_data,
    )

    authorization_snapshot = build_authorization_snapshot(
        product_data=product_data,
        authorization_gate=authorization_gate,
    )

    return {
        "version": VERSION,
        "product_id": product_id,
        "product_identity_snapshot": product_identity_snapshot,
        "preflight_snapshot": preflight_snapshot,
        "product_real_state_snapshot": product_real_state_snapshot,
        "warehouse_stock_readiness_snapshot": warehouse_stock_snapshot,
        "listing_release_policy_snapshot": listing_release_policy_snapshot,
        "pricing_snapshot": pricing_snapshot,
        "image_readiness_snapshot": image_readiness_snapshot,
        "authorization_snapshot": authorization_snapshot,
    }


def _float_or_none(value: Any) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None
