# -*- coding: utf-8 -*-
"""C14: Transport Payload Builder for One-Click Listing.

This module builds transport payloads from product data, preflight report,
and orchestrator result. It is intentionally safe:

- No real Ozon API calls
- No DB writes
- No credential reads
- No image downloads
- No batch operations (single product only)

The builder generates payloads for each transport:
1. CREATE_CARD -> items for v3/product/import
2. IMPORT_IMAGES -> product_id + images for v1/product/pictures/import
3. UPDATE_PRICE -> offer_id + price for v1/product/import/prices
4. UPDATE_STOCK -> items for /v2/products/stocks

Key principle: Generate payloads, don't execute them.
Missing data = MISSING_INPUT or BLOCKED, not fake READY.
"""
from __future__ import annotations

import json
from typing import Any

VERSION = "one_click_transport_payloads_v1"

# Payload readiness codes
PAYLOAD_READINESS_READY = "READY"
PAYLOAD_READINESS_NO_OP = "NO_OP"
PAYLOAD_READINESS_BLOCKED = "BLOCKED"
PAYLOAD_READINESS_MISSING_INPUT = "MISSING_INPUT"

# Action order (must match other modules)
ACTION_ORDER = (
    "CREATE_CARD",
    "IMPORT_IMAGES",
    "UPDATE_PRICE",
    "UPDATE_STOCK",
)


def build_one_click_transport_payloads(
    product_id: int,
    product_data: dict[str, Any] | None = None,
    preflight_report: dict[str, Any] | None = None,
    orchestrator_result: dict[str, Any] | None = None,
    action_plan: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build transport payloads for one-click listing.

    This function generates payloads for each transport based on available data.
    It does NOT execute any transport or call any API.

    SAFETY: This function NEVER:
    - Calls real Ozon API
    - Writes to DB
    - Reads credentials
    - Downloads images
    - Executes any transport

    Args:
        product_id: Local product ID (required)
        product_data: Product data dict with fields:
            - offer_id: Ozon offer ID
            - ozon_product_id: Ozon product ID (if exists)
            - sku: Ozon SKU
            - name / title_ru_seo: Product name
            - ozon_category_id: Ozon category ID
            - sell_price_rub: Price in RUB
            - images: JSON string of image URLs or list
            - main_image: Primary image URL
            - warehouse_id: Warehouse ID
            - stock: Stock quantity
            - rich_description: Product description

        preflight_report: Pre-built preflight report (optional)
        orchestrator_result: Dry-run orchestrator result (optional)
        action_plan: C1 action plan (optional, used for NO_OP detection)

    Returns:
        Transport payloads dict with:
            - version: Payload builder version
            - product_id: Product ID
            - payloads: Dict of action -> payload dict or None
            - payload_readiness: Dict of action -> readiness status
            - missing_inputs: List of missing input descriptions
            - forbidden_fields_removed: List of removed forbidden fields
            - safety: Safety flags
    """
    product_data = product_data or {}
    missing_inputs: list[str] = []
    forbidden_fields_removed: list[str] = []

    # Extract product identity
    offer_id = product_data.get("offer_id") or product_data.get("offerId")
    ozon_product_id = product_data.get("ozon_product_id")
    sku = product_data.get("sku")

    # Extract action statuses from action_plan if available
    action_statuses = {}
    if action_plan:
        for action in action_plan.get("actions", []):
            action_statuses[action.get("action")] = action.get("status")

    # Also try to extract from orchestrator_result
    if orchestrator_result:
        action_plan_from_orch = orchestrator_result.get("action_plan", {})
        for action in action_plan_from_orch.get("actions", []):
            if action.get("action") not in action_statuses:
                action_statuses[action.get("action")] = action.get("status")

    # Build payloads for each action
    payloads: dict[str, dict[str, Any] | None] = {}
    payload_readiness: dict[str, str] = {}
    image_selection: dict[str, Any] = {}

    # --- 1. CREATE_CARD ---
    create_card_result = _build_create_card_payload(
        product_data=product_data,
        ozon_product_id=ozon_product_id,
        action_status=action_statuses.get("CREATE_CARD"),
        missing_inputs=missing_inputs,
        forbidden_fields_removed=forbidden_fields_removed,
    )
    payloads["CREATE_CARD"] = create_card_result["payload"]
    payload_readiness["CREATE_CARD"] = create_card_result["readiness"]

    # --- 2. IMPORT_IMAGES ---
    import_images_result = _build_import_images_payload(
        product_data=product_data,
        ozon_product_id=ozon_product_id,
        offer_id=offer_id,
        action_status=action_statuses.get("IMPORT_IMAGES"),
        missing_inputs=missing_inputs,
        forbidden_fields_removed=forbidden_fields_removed,
    )
    payloads["IMPORT_IMAGES"] = import_images_result["payload"]
    payload_readiness["IMPORT_IMAGES"] = import_images_result["readiness"]
    if import_images_result.get("image_selection"):
        image_selection["IMPORT_IMAGES"] = import_images_result["image_selection"]

    # --- 3. UPDATE_PRICE ---
    update_price_result = _build_update_price_payload(
        product_data=product_data,
        offer_id=offer_id,
        ozon_product_id=ozon_product_id,
        action_status=action_statuses.get("UPDATE_PRICE"),
        missing_inputs=missing_inputs,
        forbidden_fields_removed=forbidden_fields_removed,
    )
    payloads["UPDATE_PRICE"] = update_price_result["payload"]
    payload_readiness["UPDATE_PRICE"] = update_price_result["readiness"]

    # --- 4. UPDATE_STOCK ---
    update_stock_result = _build_update_stock_payload(
        product_data=product_data,
        offer_id=offer_id,
        ozon_product_id=ozon_product_id,
        action_status=action_statuses.get("UPDATE_STOCK"),
        missing_inputs=missing_inputs,
        forbidden_fields_removed=forbidden_fields_removed,
    )
    payloads["UPDATE_STOCK"] = update_stock_result["payload"]
    payload_readiness["UPDATE_STOCK"] = update_stock_result["readiness"]

    # Track warehouse_source for UPDATE_STOCK
    warehouse_source = update_stock_result.get("warehouse_source", "MISSING")

    return {
        "version": VERSION,
        "product_id": product_id,
        "payloads": payloads,
        "payload_readiness": payload_readiness,
        "warehouse_source": warehouse_source,
        "image_selection": image_selection,
        "missing_inputs": missing_inputs,
        "forbidden_fields_removed": forbidden_fields_removed,
        "safety": {
            "no_ozon_api_call": True,
            "no_db_write": True,
            "no_credential_read": True,
            "no_image_download": True,
        },
    }


def _build_create_card_payload(
    product_data: dict[str, Any],
    ozon_product_id: int | None,
    action_status: str | None,
    missing_inputs: list[str],
    forbidden_fields_removed: list[str],
) -> dict[str, Any]:
    """Build CREATE_CARD payload.

    CREATE_CARD uses v3/product/import API.

    REQUIRED fields for Ozon v3/product/import:
    - description_category_id (NOT category_id!)
    - type_id
    - offer_id
    - name

    Ozon error "description_category_is_empty" indicates the payload
    used category_id instead of description_category_id.

    Field mapping:
    - description_category_id: extracted from:
        1. product_data["description_category_id"] (preferred)
        2. product_data["ozon_category_id"] (legacy alias)
        3. product_data["category_id"] (legacy alias)
    - type_id: extracted from ozon_type_id / type_id / _type_id

    Missing description_category_id will BLOCK preview - no default/fake values.
    Missing type_id will BLOCK preview - required for Ozon product creation.

    Forbidden fields (belong to other transports):
    - stock, warehouse_id (UPDATE_STOCK)
    - price, old_price (UPDATE_PRICE)
    - images, primary_image (IMPORT_IMAGES)
    """
    # If product already exists on Ozon, this is NO_OP
    if ozon_product_id is not None and ozon_product_id > 0:
        return {"payload": None, "readiness": PAYLOAD_READINESS_NO_OP}

    # If action plan says NO_OP, respect that
    if action_status == "NO_OP":
        return {"payload": None, "readiness": PAYLOAD_READINESS_NO_OP}

    # If action plan says BLOCKED, respect that
    if action_status == "BLOCKED":
        return {"payload": None, "readiness": PAYLOAD_READINESS_BLOCKED}

    # Extract required fields
    offer_id = product_data.get("offer_id") or product_data.get("offerId")
    name = product_data.get("name") or product_data.get("title_ru_seo") or product_data.get("title")

    # Extract description_category_id (REQUIRED for Ozon v3/product/import)
    # Priority: description_category_id > ozon_category_id > category_id
    # Ozon API field name is "description_category_id", NOT "category_id"
    description_category_id = (
        product_data.get("description_category_id") or
        product_data.get("ozon_category_id") or
        product_data.get("category_id")
    )

    # Extract type_id (required for Ozon product creation)
    # Priority: ozon_type_id > type_id > _type_id
    type_id = (
        product_data.get("ozon_type_id") or
        product_data.get("type_id") or
        product_data.get("_type_id")
    )

    # Check for missing required fields
    if not offer_id:
        missing_inputs.append("CREATE_CARD: offer_id missing")
    if not name:
        missing_inputs.append("CREATE_CARD: name/title missing")
    if not description_category_id:
        missing_inputs.append("CREATE_CARD: description_category_id missing (required for Ozon v3/product/import)")
    if not type_id or (isinstance(type_id, int) and type_id <= 0):
        missing_inputs.append("CREATE_CARD: type_id missing (required for Ozon product creation)")

    if not offer_id or not name or not description_category_id:
        return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT}

    # type_id is REQUIRED - block preview if missing
    if not type_id or (isinstance(type_id, int) and type_id <= 0):
        return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT}

    # Build payload - single item only
    # IMPORTANT: Use "description_category_id" field name for Ozon API
    # NOT "category_id" (legacy field causes Ozon error "description_category_is_empty")
    # REQUIRED fields for Ozon v3/product/import:
    # - offer_id, name, description_category_id, type_id
    # - weight, weight_unit, depth, height, width, dimension_unit (dimension_unit defaults to mm)
    # - vat (defaults to 0)
    # - price (string format)
    # Reference: https://github.com/a-ulianov/OzonAPI - ProductImportItem schema
    item: dict[str, Any] = {
        "offer_id": offer_id,
        "name": name,
        "description_category_id": description_category_id,
        "type_id": type_id,
        "vat": "0",  # Required - default to 0 (no VAT)
    }

    # Add dimensions and weight (REQUIRED for Ozon API)
    # Default dimensions: 100mm x 100mm x 100mm, weight: 100g
    weight = product_data.get("weight") or product_data.get("weight_g") or 100
    depth = product_data.get("depth") or product_data.get("length_cm") or 10  # cm -> mm
    height = product_data.get("height") or product_data.get("height_cm") or 10
    width = product_data.get("width") or product_data.get("width_cm") or 10
    
    # Convert cm to mm if needed (Ozon dimension_unit defaults to mm)
    dimension_unit = product_data.get("dimension_unit") or "cm"
    weight_unit = product_data.get("weight_unit") or "g"
    
    if dimension_unit == "cm":
        depth = int(depth * 10) if depth else 100
        height = int(height * 10) if height else 100
        width = int(width * 10) if width else 100
        dimension_unit = "mm"
    
    item["weight"] = int(weight) if weight else 100
    item["weight_unit"] = weight_unit
    item["depth"] = int(depth) if depth else 100
    item["height"] = int(height) if height else 100
    item["width"] = int(width) if width else 100
    item["dimension_unit"] = dimension_unit

    # Add optional fields (but NOT forbidden fields)
    description = product_data.get("rich_description") or product_data.get("description")
    if description:
        item["description"] = description

    # Handle attributes (Phase 2.19)
    # Attributes must come from product_data input, NOT hardcoded defaults
    # Ozon API requires attributes in format: [{"id": 85, "values": [{"value": "Brand Name"}]}, ...]
    # Reference: https://github.com/a-ulianov/OzonAPI - ProductAttribute schema
    attributes = product_data.get("attributes")
    if attributes and isinstance(attributes, dict):
        # Build attributes list for Ozon API
        # Correct format: {"id": attr_id, "values": [{"value": attr_value}]}
        attr_list = []
        for attr_id, attr_value in attributes.items():
            if attr_value is not None and attr_value != "":
                attr_list.append({
                    "id": int(attr_id),
                    "values": [{"value": str(attr_value)}],
                })
        if attr_list:
            item["attributes"] = attr_list

    # Check for forbidden fields and remove them
    # These fields belong to other transports and MUST NOT appear in CREATE_CARD payload
    forbidden_fields = ["stock", "warehouse_id", "price", "old_price", "images", "primary_image"]
    for ff in forbidden_fields:
        if product_data.get(ff) is not None:
            forbidden_fields_removed.append(f"CREATE_CARD: {ff} removed (belongs to other transport)")

    # Also check for legacy category_id field that should not be in final payload
    # (we use description_category_id instead)
    if product_data.get("category_id") is not None and "category_id" not in forbidden_fields:
        forbidden_fields_removed.append("CREATE_CARD: category_id is mapped to description_category_id in payload")

    return {
        "payload": {"items": [item]},
        "readiness": PAYLOAD_READINESS_READY,
    }


def _build_import_images_payload(
    product_data: dict[str, Any],
    ozon_product_id: int | None,
    offer_id: str | None,
    action_status: str | None,
    missing_inputs: list[str],
    forbidden_fields_removed: list[str],
) -> dict[str, Any]:
    """Build IMPORT_IMAGES payload.

    IMPORT_IMAGES uses v1/product/pictures/import API.
    Required: product_id (ozon_product_id) AND images list

    Forbidden fields:
    - stock, warehouse_id (UPDATE_STOCK)
    - price, old_price (UPDATE_PRICE)
    """
    # If action plan says NO_OP, respect that
    if action_status == "NO_OP":
        return {"payload": None, "readiness": PAYLOAD_READINESS_NO_OP}

    # If action plan says BLOCKED, respect that
    if action_status == "BLOCKED":
        return {"payload": None, "readiness": PAYLOAD_READINESS_BLOCKED}

    # Extract images
    images_raw = product_data.get("images") or product_data.get("all_images")
    images: list[str] = []

    if isinstance(images_raw, str):
        try:
            images = json.loads(images_raw)
        except (json.JSONDecodeError, TypeError):
            images = []
    elif isinstance(images_raw, list):
        images = images_raw

    # Also check primary_image / main_image
    main_image = product_data.get("main_image") or product_data.get("primary_image")
    selected_candidate = None

    if not images and not main_image:
        selected_candidate = select_system_image_candidate(product_data)
        if selected_candidate:
            main_image = selected_candidate["url"]

    # Need ozon_product_id for import
    if not ozon_product_id or ozon_product_id <= 0:
        # For new products, we'd need offer_id instead
        if not offer_id:
            missing_inputs.append("IMPORT_IMAGES: ozon_product_id or offer_id missing")
            return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT}

    # Check for images
    if not images and not main_image:
        missing_inputs.append("IMPORT_IMAGES: images missing")
        return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT}

    # Build images list
    final_images = images if images else ([main_image] if main_image else [])

    if not final_images:
        missing_inputs.append("IMPORT_IMAGES: no valid images")
        return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT}

    # Build payload
    payload: dict[str, Any] = {}

    if ozon_product_id and ozon_product_id > 0:
        payload["product_id"] = ozon_product_id
    elif offer_id:
        payload["offer_id"] = offer_id

    payload["images"] = final_images

    # Check for forbidden fields
    forbidden_fields = ["stock", "warehouse_id", "price", "old_price"]
    for ff in forbidden_fields:
        if product_data.get(ff) is not None:
            forbidden_fields_removed.append(f"IMPORT_IMAGES: {ff} removed (belongs to other transport)")

    result = {
        "payload": payload,
        "readiness": PAYLOAD_READINESS_READY,
    }
    if selected_candidate:
        result["image_selection"] = selected_candidate["metadata"]
    return result


def select_system_image_candidate(product_data: dict[str, Any]) -> dict[str, Any] | None:
    """Select one trusted system-ranked image candidate without downloading it."""
    candidates_raw = (
        product_data.get("image_candidates")
        or product_data.get("one_click_image_candidates")
    )
    if not isinstance(candidates_raw, list) or not candidates_raw:
        return None

    trusted_by_batch = product_data.get("image_candidates_system_ranked") is True
    usable_candidates: list[dict[str, Any]] = []

    for index, candidate in enumerate(candidates_raw):
        if isinstance(candidate, str):
            url = candidate
            source = "image_candidates"
            rank = None
            confidence = None
        elif isinstance(candidate, dict):
            url = candidate.get("url") or candidate.get("image_url") or candidate.get("raw_url")
            source = candidate.get("source") or "image_candidates"
            rank = candidate.get("rank")
            confidence = candidate.get("confidence")
            if _is_candidate_known_failed(candidate):
                continue
        else:
            continue

        if not isinstance(url, str) or not url.startswith(("https://", "http://")):
            continue

        confidence_value = _numeric_or_none(confidence)
        rank_value = _numeric_or_none(rank)
        if not trusted_by_batch and confidence_value is None:
            continue

        usable_candidates.append({
            "url": url,
            "source": source,
            "rank": rank_value,
            "confidence": confidence_value,
            "index": index,
        })

    if not usable_candidates:
        return None

    selected = sorted(
        usable_candidates,
        key=lambda item: (
            -(item["confidence"] if item["confidence"] is not None else -1.0),
            item["rank"] if item["rank"] is not None else 1_000_000,
            item["index"],
        ),
    )[0]

    metadata = {
        "selection_policy": "SYSTEM_RANKED_CANDIDATE",
        "selected_index": selected["index"],
        "selected_url": selected["url"],
        "source": selected["source"],
    }
    if selected["confidence"] is not None:
        metadata["confidence"] = selected["confidence"]
    if selected["rank"] is not None:
        metadata["rank"] = selected["rank"]

    return {
        "url": selected["url"],
        "metadata": metadata,
    }


def _is_candidate_known_failed(candidate: dict[str, Any]) -> bool:
    """Return True when prior system evidence says this image must not be retried."""
    if candidate.get("usable") is False:
        return True

    failed_values = {
        "FAILED",
        "REJECTED",
        "INVALID",
        "OZON_VALIDATION_FAILED",
        "VALIDATION_ERROR",
        "NOT_APPLIED",
    }
    status_fields = (
        "status",
        "last_status",
        "last_import_status",
        "ozon_status",
        "ozon_error_code",
        "validation_status",
    )
    for field in status_fields:
        value = candidate.get(field)
        if isinstance(value, str) and value.strip().upper() in failed_values:
            return True

    return False


def _numeric_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _build_update_price_payload(
    product_data: dict[str, Any],
    offer_id: str | None,
    ozon_product_id: int | None,
    action_status: str | None,
    missing_inputs: list[str],
    forbidden_fields_removed: list[str],
) -> dict[str, Any]:
    """Build UPDATE_PRICE payload.

    UPDATE_PRICE uses v1/product/import/prices API.
    Required: offer_id or product_id, AND price > 0

    Forbidden fields:
    - stock, warehouse_id (UPDATE_STOCK)
    - images (IMPORT_IMAGES)
    - category_id, name, description (CREATE_CARD)
    """
    # If action plan says NO_OP, respect that
    if action_status == "NO_OP":
        return {"payload": None, "readiness": PAYLOAD_READINESS_NO_OP}

    # If action plan says BLOCKED, respect that
    if action_status == "BLOCKED":
        return {"payload": None, "readiness": PAYLOAD_READINESS_BLOCKED}

    # Extract price
    price = product_data.get("sell_price_rub") or product_data.get("price")

    # Validate price
    if price is None:
        missing_inputs.append("UPDATE_PRICE: price missing")
        return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT}

    try:
        price_float = float(price)
    except (TypeError, ValueError):
        missing_inputs.append("UPDATE_PRICE: price is not a valid number")
        return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT}

    if price_float <= 0:
        missing_inputs.append("UPDATE_PRICE: price must be > 0")
        return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT}

    # Need offer_id or ozon_product_id
    if not offer_id and not ozon_product_id:
        missing_inputs.append("UPDATE_PRICE: offer_id or ozon_product_id missing")
        return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT}

    # Build payload
    payload: dict[str, Any] = {"price": price_float}

    if offer_id:
        payload["offer_id"] = offer_id
    if ozon_product_id:
        payload["product_id"] = ozon_product_id

    # Check for old_price
    old_price = product_data.get("old_price_rub") or product_data.get("old_price")
    if old_price:
        try:
            payload["old_price"] = float(old_price)
        except (TypeError, ValueError):
            pass  # Ignore invalid old_price

    # Check for forbidden fields
    forbidden_fields = ["stock", "warehouse_id", "images", "category_id", "name", "description"]
    for ff in forbidden_fields:
        if product_data.get(ff) is not None:
            forbidden_fields_removed.append(f"UPDATE_PRICE: {ff} removed (belongs to other transport)")

    return {
        "payload": payload,
        "readiness": PAYLOAD_READINESS_READY,
    }


def _build_update_stock_payload(
    product_data: dict[str, Any],
    offer_id: str | None,
    ozon_product_id: int | None,
    action_status: str | None,
    missing_inputs: list[str],
    forbidden_fields_removed: list[str],
    warehouse_source: str | None = None,
) -> dict[str, Any]:
    """Build UPDATE_STOCK payload.

    UPDATE_STOCK uses /v2/products/stocks API.
    Required: offer_id or product_id, warehouse_id, stock > 0

    Forbidden fields:
    - price, old_price (UPDATE_PRICE)
    - images (IMPORT_IMAGES)
    - category_id, name, description (CREATE_CARD)

    IMPORTANT: warehouse_id is REQUIRED. Cannot guess.

    Warehouse source tracking:
    - TEST_INJECTED: warehouse_id provided via test injection
    - REAL_EVIDENCE: warehouse_id from real Ozon warehouse evidence (requires explicit flag)
    - MISSING: no warehouse_id
    """
    # If action plan says NO_OP, respect that
    if action_status == "NO_OP":
        return {"payload": None, "readiness": PAYLOAD_READINESS_NO_OP, "warehouse_source": "NO_OP"}

    # If action plan says BLOCKED, respect that
    if action_status == "BLOCKED":
        return {"payload": None, "readiness": PAYLOAD_READINESS_BLOCKED, "warehouse_source": "BLOCKED"}

    # Extract warehouse_id - THIS IS REQUIRED
    warehouse_id = product_data.get("warehouse_id")

    # Determine warehouse_source
    # REAL_EVIDENCE requires explicit flag in product_data
    is_real_evidence = product_data.get("warehouse_is_real_evidence", False)

    if warehouse_id:
        if is_real_evidence:
            warehouse_source = "REAL_EVIDENCE"
        else:
            warehouse_source = "TEST_INJECTED"
    else:
        warehouse_source = "MISSING"

    # Extract stock
    stock = product_data.get("stock")
    if stock is None:
        stock = 0

    # Validate warehouse_id - MUST be present
    if not warehouse_id:
        missing_inputs.append("UPDATE_STOCK: warehouse_id missing (REQUIRED, cannot guess)")
        return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT, "warehouse_source": warehouse_source}

    # Validate stock
    try:
        stock_int = int(stock)
    except (TypeError, ValueError):
        missing_inputs.append("UPDATE_STOCK: stock is not a valid integer")
        return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT, "warehouse_source": warehouse_source}

    if stock_int <= 0:
        missing_inputs.append("UPDATE_STOCK: stock must be > 0")
        return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT, "warehouse_source": warehouse_source}

    # Need offer_id or ozon_product_id
    if not offer_id and not ozon_product_id:
        missing_inputs.append("UPDATE_STOCK: offer_id or ozon_product_id missing")
        return {"payload": None, "readiness": PAYLOAD_READINESS_MISSING_INPUT, "warehouse_source": warehouse_source}

    # Build payload - single item only
    item: dict[str, Any] = {
        "stock": stock_int,
        "warehouse_id": int(warehouse_id),
    }

    if offer_id:
        item["offer_id"] = offer_id
    if ozon_product_id:
        item["product_id"] = ozon_product_id

    # Check for forbidden fields
    forbidden_fields = ["price", "old_price", "images", "category_id", "name", "description"]
    for ff in forbidden_fields:
        if product_data.get(ff) is not None:
            forbidden_fields_removed.append(f"UPDATE_STOCK: {ff} removed (belongs to other transport)")

    return {
        "payload": {"items": [item]},
        "readiness": PAYLOAD_READINESS_READY,
        "warehouse_source": warehouse_source,
    }


# Product 38 helper for testing
PRODUCT_38_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010


def build_product_38_payloads(
    warehouse_id: int | None = None,
    stock: int | None = None,
) -> dict[str, Any]:
    """Build payloads for Product 38 (known test product).

    Product 38 has:
    - ozon_product_id = 5178756010 (already exists on Ozon)
    - offer_id = PLATFORM-38
    - CREATE_CARD should be NO_OP

    IMPORTANT: warehouse_id here is TEST_INJECTED, not real Ozon evidence.
    Do NOT confuse test injection with real warehouse data.

    Args:
        warehouse_id: Warehouse ID (TEST_INJECTED, not real evidence)
        stock: Stock quantity (if provided)

    Returns:
        Transport payloads for Product 38
    """
    product_data = {
        "product_id": PRODUCT_38_ID,
        "offer_id": PRODUCT_38_OFFER_ID,
        "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
        "name": "Product 38 Test Item",
        "title_ru_seo": "Тестовый товар Product 38",
        "rich_description": "Описание тестового товара для Product 38",
        "ozon_category_id": 17028968,
        "sell_price_rub": 1990.0,
        "images": '["https://example.com/image1.jpg"]',
        "main_image": "https://example.com/image1.jpg",
        # warehouse_id is NOT set by default - must be explicitly provided
        # This ensures UPDATE_STOCK is BLOCKED/MISSING_INPUT by default
    }

    # Test injection - NOT real Ozon warehouse evidence
    if warehouse_id is not None:
        product_data["warehouse_id"] = warehouse_id
        # Note: warehouse_is_real_evidence is False by default
        # This will result in warehouse_source=TEST_INJECTED
    if stock is not None:
        product_data["stock"] = stock

    return build_one_click_transport_payloads(
        product_id=PRODUCT_38_ID,
        product_data=product_data,
    )
