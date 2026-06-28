# -*- coding: utf-8 -*-
"""C9-A Stock Write Readiness + Dry-Run Contract.

This module provides stock write readiness contract and dry-run payload preview.
It is intentionally safe and read-only:
- Only accepts input snapshots
- No .env reads
- No secret reads
- No DB reads/writes
- No Ozon API calls
- No file writes
- No real stock write

The contract determines:
1. Whether Product 38 stock write is ready for authorization
2. Dry-run payload preview for stock=1 write
3. Authorization gate for next step (C9-B)

Key principle: All safety flags default to False, real write requires authorization.

This module NEVER:
- Calls Ozon write API
- Reads credentials
- Performs real stock write
- Changes price
- Publishes product
- Imports images
- Saves raw response
"""
from __future__ import annotations

from typing import Any

VERSION = "one_click_stock_write_readiness_v1"

# Product 38 locked identity (safety anchor)
PRODUCT_38_LOCAL_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873

# Allowed stock value for C9
ALLOWED_STOCK_VALUE = 1

# Stock write endpoint (name only, no real call)
STOCK_WRITE_ENDPOINT_NAME = "/v2/products/stocks"

# Forbidden payload fields (security)
FORBIDDEN_PAYLOAD_FIELDS = {
    "price",
    "publish",
    "image",
    "images",
    "warehouse_id",  # warehouse must come from safe source, not payload
}

# Allowed warehouse_id sources (safe inputs only)
ALLOWED_WAREHOUSE_ID_SOURCES = {
    "manual_operator_input",  # Explicit manual input from operator
}

# Forbidden warehouse_id sources (unsafe inputs)
FORBIDDEN_WAREHOUSE_ID_SOURCES = {
    "env_file",
    "secret",
    "token",
    "cookie",
    "browser_profile",
    "local_storage",
    "chrome_cdp_profile",
    "db_scan",
    "auto_detected",
    "unknown",
    "missing",
    "invalid_type",
    "invalid_value",
}

# Status types
STATUS_READY_FOR_AUTHORIZED_STOCK_WRITE = "READY_FOR_AUTHORIZED_STOCK_WRITE"
STATUS_BLOCKED = "BLOCKED"

# Authorization phrase for C9-B (next step)
NEXT_AUTHORIZATION_PHRASE = "授权执行 C9-B Product 38 stock=1 真实库存写入"


class StockWriteReadinessContract:
    """
    Contract for stock write readiness and dry-run preview.

    Only builds dry-run contract, never performs real stock write.
    """

    @staticmethod
    def validate_product_identity(
        local_product_id: int,
        offer_id: str,
        ozon_product_id: int,
        known_local_sku: int,
    ) -> dict[str, Any]:
        """
        Validate product identity matches Product 38 locked anchor.

        Args:
            local_product_id: Local product ID
            offer_id: Offer ID
            ozon_product_id: Ozon product ID
            known_local_sku: Known local SKU

        Returns:
            Validation result dict with:
            - valid: True/False
            - errors: List of validation errors
            - warnings: List of warnings
            - identity_locked: True if all match Product 38
        """
        errors = []
        warnings = []

        # Check local_product_id
        if local_product_id != PRODUCT_38_LOCAL_ID:
            errors.append(
                f"local_product_id mismatch: expected {PRODUCT_38_LOCAL_ID}, got {local_product_id}"
            )

        # Check offer_id
        if offer_id != PRODUCT_38_OFFER_ID:
            errors.append(
                f"offer_id mismatch: expected '{PRODUCT_38_OFFER_ID}', got '{offer_id}'"
            )

        # Check ozon_product_id
        if ozon_product_id != PRODUCT_38_OZON_PRODUCT_ID:
            errors.append(
                f"ozon_product_id mismatch: expected {PRODUCT_38_OZON_PRODUCT_ID}, got {ozon_product_id}"
            )

        # Check sku
        if known_local_sku != PRODUCT_38_SKU:
            # SKU mismatch is a warning, not error (may still allow dry-run but block real write)
            warnings.append(
                f"SKU mismatch: expected {PRODUCT_38_SKU}, got {known_local_sku}. Real write blocked."
            )

        identity_locked = (
            local_product_id == PRODUCT_38_LOCAL_ID
            and offer_id == PRODUCT_38_OFFER_ID
            and ozon_product_id == PRODUCT_38_OZON_PRODUCT_ID
            # SKU mismatch is warning, not blocker for identity_locked
        )

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "identity_locked": identity_locked,
        }

    @staticmethod
    def validate_warehouse_id_source(
        warehouse_id_source: str | None,
    ) -> dict[str, Any]:
        """
        Validate warehouse_id_source is from allowed safe source.

        Args:
            warehouse_id_source: Source of warehouse_id

        Returns:
            Validation result dict with:
            - valid: True/False
            - errors: List of validation errors
            - source: The validated source
        """
        errors = []

        if warehouse_id_source is None:
            return {
                "valid": False,
                "errors": ["WAREHOUSE_ID_SOURCE_MISSING"],
                "source": "missing",
            }

        # Check forbidden sources
        if warehouse_id_source in FORBIDDEN_WAREHOUSE_ID_SOURCES:
            errors.append(f"WAREHOUSE_ID_SOURCE_FORBIDDEN: {warehouse_id_source}")
            return {
                "valid": False,
                "errors": errors,
                "source": warehouse_id_source,
            }

        # Check allowed sources
        if warehouse_id_source in ALLOWED_WAREHOUSE_ID_SOURCES:
            return {
                "valid": True,
                "errors": [],
                "source": warehouse_id_source,
            }

        # Unknown source - not allowed
        errors.append(f"WAREHOUSE_ID_SOURCE_NOT_ALLOWED: {warehouse_id_source}")
        return {
            "valid": False,
            "errors": errors,
            "source": warehouse_id_source,
        }

    @staticmethod
    def validate_warehouse_id(
        warehouse_id: int | None,
        warehouse_id_source: str | None = None,
    ) -> dict[str, Any]:
        """
        Validate warehouse_id is safe and valid, with source validation.

        Args:
            warehouse_id: Warehouse ID (must be positive integer from safe source)
            warehouse_id_source: Source of warehouse_id (must be from allowed sources)

        Returns:
            Validation result dict with:
            - valid: True/False
            - errors: List of validation errors
            - warehouse_ready: True if warehouse_id is valid
            - warehouse_id_source: Source description
        """
        errors = []

        # First validate source
        source_validation = StockWriteReadinessContract.validate_warehouse_id_source(
            warehouse_id_source
        )

        if not source_validation["valid"]:
            errors.extend(source_validation["errors"])

        # Then validate warehouse_id value
        if warehouse_id is None:
            errors.append("WAREHOUSE_ID_MISSING")
            return {
                "valid": False,
                "errors": errors,
                "warehouse_ready": False,
                "warehouse_id": None,
                "warehouse_id_source": warehouse_id_source or "missing",
            }

        # Check type
        if isinstance(warehouse_id, bool):
            errors.append(f"warehouse_id must be int, got bool")
            return {
                "valid": False,
                "errors": errors,
                "warehouse_ready": False,
                "warehouse_id": None,
                "warehouse_id_source": warehouse_id_source or "invalid_type",
            }

        # Convert to int if possible
        try:
            warehouse_id_int = int(warehouse_id)
            if warehouse_id_int <= 0:
                errors.append(f"warehouse_id must be positive integer, got {warehouse_id}")
                return {
                    "valid": False,
                    "errors": errors,
                    "warehouse_ready": False,
                    "warehouse_id": None,
                    "warehouse_id_source": warehouse_id_source or "invalid_value",
                }
        except (ValueError, TypeError):
            errors.append(f"warehouse_id must be integer, got {type(warehouse_id).__name__}")
            return {
                "valid": False,
                "errors": errors,
                "warehouse_ready": False,
                "warehouse_id": None,
                "warehouse_id_source": warehouse_id_source or "invalid_type",
            }

        # Both value and source must be valid
        valid = len(errors) == 0
        warehouse_ready = valid

        return {
            "valid": valid,
            "errors": errors,
            "warehouse_ready": warehouse_ready,
            "warehouse_id": warehouse_id_int,
            "warehouse_id_source": warehouse_id_source or "missing",
        }

    @staticmethod
    def validate_stock_value(stock: int) -> dict[str, Any]:
        """
        Validate stock value is exactly 1.

        Args:
            stock: Stock value (must be exactly 1 for C9)

        Returns:
            Validation result dict with:
            - valid: True/False
            - errors: List of validation errors
            - stock_ready: True if stock is valid
        """
        errors = []

        # Check type
        try:
            stock_int = int(stock)
        except (ValueError, TypeError):
            errors.append(f"stock must be integer, got {type(stock).__name__}")
            return {
                "valid": False,
                "errors": errors,
                "stock_ready": False,
                "stock": None,
            }

        # Check value
        if stock_int <= 0:
            errors.append(f"stock must be positive, got {stock_int}")
            return {
                "valid": False,
                "errors": errors,
                "stock_ready": False,
                "stock": stock_int,
            }

        if stock_int > ALLOWED_STOCK_VALUE:
            errors.append(f"stock must be exactly {ALLOWED_STOCK_VALUE}, got {stock_int}")
            return {
                "valid": False,
                "errors": errors,
                "stock_ready": False,
                "stock": stock_int,
            }

        if stock_int != ALLOWED_STOCK_VALUE:
            errors.append(f"stock must be exactly {ALLOWED_STOCK_VALUE}, got {stock_int}")
            return {
                "valid": False,
                "errors": errors,
                "stock_ready": False,
                "stock": stock_int,
            }

        return {
            "valid": True,
            "errors": [],
            "stock_ready": True,
            "stock": stock_int,
        }

    @staticmethod
    def validate_payload_for_stock_write(
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Validate stock write payload for safety.

        Args:
            payload: Payload dict

        Returns:
            Validation result dict with:
            - valid: True/False
            - errors: List of validation errors
            - warnings: List of warnings
            - payload_summary: Sanitized payload summary
        """
        errors = []
        warnings = []

        if not isinstance(payload, dict):
            return {
                "valid": False,
                "errors": [f"payload must be dict, got {type(payload).__name__}"],
                "warnings": [],
                "payload_summary": None,
            }

        # Check forbidden fields
        for field in FORBIDDEN_PAYLOAD_FIELDS:
            if field in payload:
                errors.append(f"Forbidden field in payload: {field}")

        # Check items structure
        items = payload.get("items")
        if not isinstance(items, list):
            errors.append(f"items must be list, got {type(items).__name__}")
        elif len(items) == 0:
            errors.append("items must contain at least 1 item")
        elif len(items) > 1:
            errors.append(f"items must contain exactly 1 item, got {len(items)}")
        else:
            # Validate single item
            item = items[0]
            if not isinstance(item, dict):
                errors.append(f"items[0] must be dict, got {type(item).__name__}")
            else:
                # Check item fields
                item_offer_id = item.get("offer_id")
                if item_offer_id != PRODUCT_38_OFFER_ID:
                    errors.append(
                        f"items[0].offer_id must be '{PRODUCT_38_OFFER_ID}', got '{item_offer_id}'"
                    )

                item_stock = item.get("stock")
                try:
                    stock_int = int(item_stock) if item_stock is not None else None
                    if stock_int != ALLOWED_STOCK_VALUE:
                        errors.append(
                            f"items[0].stock must be {ALLOWED_STOCK_VALUE}, got {item_stock}"
                        )
                except (ValueError, TypeError):
                    errors.append(f"items[0].stock must be int, got {type(item_stock).__name__}")

                # Check forbidden fields in item
                for field in FORBIDDEN_PAYLOAD_FIELDS:
                    if field in item:
                        errors.append(f"Forbidden field in items[0]: {field}")

        # Build sanitized summary (no sensitive data)
        payload_summary = None
        if isinstance(items, list) and len(items) == 1 and isinstance(items[0], dict):
            item = items[0]
            payload_summary = {
                "items_count": 1,
                "item_offer_id": item.get("offer_id"),
                "item_stock": item.get("stock"),
                "has_forbidden_fields": any(f in item for f in FORBIDDEN_PAYLOAD_FIELDS),
            }

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "payload_summary": payload_summary,
        }

    @staticmethod
    def build_stock_write_payload_preview(
        warehouse_id: int | None = None,
        stock: int = ALLOWED_STOCK_VALUE,
    ) -> dict[str, Any]:
        """
        Build dry-run payload preview for stock write.

        This is a preview only, never used for real API call.

        Args:
            warehouse_id: Warehouse ID (optional for preview)
            stock: Stock value (defaults to allowed value)

        Returns:
            Payload preview dict (sanitized)
        """
        return {
            "items": [
                {
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "stock": stock,
                }
            ],
        }

    @staticmethod
    def build_safety_flags() -> dict[str, Any]:
        """
        Build safety flags dict (all False by design).

        Returns:
            Safety flags dict
        """
        return {
            "execution_allowed": False,
            "real_write_allowed": False,
            "write_api_allowed": False,
            "stock_write_allowed": False,
            "price_write_allowed": False,
            "warehouse_write_allowed": False,
            "publish_allowed": False,
            "image_import_allowed": False,
            "raw_response_persisted": False,
            "credentials_print_allowed": False,
        }


def build_stock_write_readiness_contract(
    local_product_id: int = PRODUCT_38_LOCAL_ID,
    offer_id: str = PRODUCT_38_OFFER_ID,
    ozon_product_id: int = PRODUCT_38_OZON_PRODUCT_ID,
    known_local_sku: int = PRODUCT_38_SKU,
    warehouse_id: int | None = None,
    warehouse_id_source: str | None = None,
    stock: int = ALLOWED_STOCK_VALUE,
    authorization_phrase: str | None = None,
) -> dict[str, Any]:
    """
    Build stock write readiness contract for C9-A.

    Pure function: No Ozon API calls, no credentials read, no write operations.

    Args:
        local_product_id: Local product ID (defaults to Product 38)
        offer_id: Offer ID (defaults to Product 38)
        ozon_product_id: Ozon product ID (defaults to Product 38)
        known_local_sku: Known local SKU (defaults to Product 38)
        warehouse_id: Warehouse ID (optional, must be from safe source)
        warehouse_id_source: Source of warehouse_id (optional, for tracking)
        stock: Stock value (defaults to 1)
        authorization_phrase: Authorization phrase (optional, not validated here)

    Returns:
        Contract dict with:
        - version: Contract version
        - mode: dry_run
        - Product identity fields
        - warehouse_ready / stock_ready status
        - stock_write_endpoint: Endpoint name only
        - stock_write_payload_preview: Sanitized payload preview
        - safety flags (all False)
        - blockers / warnings
        - final_decision: READY_FOR_AUTHORIZED_STOCK_WRITE or BLOCKED
        - next_authorization_phrase: Phrase for C9-B
    """
    blockers = []
    warnings = []

    # Validate product identity
    identity_validation = StockWriteReadinessContract.validate_product_identity(
        local_product_id=local_product_id,
        offer_id=offer_id,
        ozon_product_id=ozon_product_id,
        known_local_sku=known_local_sku,
    )

    if not identity_validation["valid"]:
        blockers.extend(identity_validation["errors"])

    warnings.extend(identity_validation["warnings"])

    # Validate warehouse_id (with source)
    warehouse_validation = StockWriteReadinessContract.validate_warehouse_id(
        warehouse_id,
        warehouse_id_source,
    )

    if not warehouse_validation["valid"]:
        blockers.extend(warehouse_validation["errors"])

    warehouse_ready = warehouse_validation["warehouse_ready"]
    validated_warehouse_id = warehouse_validation["warehouse_id"]
    validated_warehouse_id_source = warehouse_validation["warehouse_id_source"]

    # Validate stock
    stock_validation = StockWriteReadinessContract.validate_stock_value(stock)

    if not stock_validation["valid"]:
        blockers.extend(stock_validation["errors"])

    stock_ready = stock_validation["stock_ready"]
    validated_stock = stock_validation["stock"]

    # Build payload preview
    payload_preview = StockWriteReadinessContract.build_stock_write_payload_preview(
        warehouse_id=validated_warehouse_id,
        stock=validated_stock or ALLOWED_STOCK_VALUE,
    )

    # Validate payload
    payload_validation = StockWriteReadinessContract.validate_payload_for_stock_write(
        payload_preview
    )

    if not payload_validation["valid"]:
        blockers.extend(payload_validation["errors"])

    # Determine sellable_ready_after_stock_write
    # Only true if all conditions met
    sellable_ready_after_stock_write = (
        warehouse_ready
        and stock_ready
        and identity_validation["valid"]
        and payload_validation["valid"]
    )

    # Determine final decision
    final_decision = STATUS_BLOCKED
    if len(blockers) == 0:
        final_decision = STATUS_READY_FOR_AUTHORIZED_STOCK_WRITE

    # Build safety flags
    safety = StockWriteReadinessContract.build_safety_flags()

    return {
        "version": VERSION,
        "mode": "dry_run",

        # Product identity
        "local_product_id": local_product_id,
        "offer_id": offer_id,
        "ozon_product_id": ozon_product_id,
        "known_local_sku": known_local_sku,

        # Identity validation
        "identity_locked": identity_validation["identity_locked"],
        "identity_errors": identity_validation["errors"],
        "identity_warnings": identity_validation["warnings"],

        # Warehouse status
        "warehouse_ready": warehouse_ready,
        "warehouse_id": validated_warehouse_id,
        "warehouse_id_source": validated_warehouse_id_source,

        # Stock status
        "stock_ready": stock_ready,
        "target_stock": validated_stock or ALLOWED_STOCK_VALUE,

        # Sellable status
        "sellable_ready_after_stock_write": sellable_ready_after_stock_write,

        # Endpoint and payload
        "stock_write_endpoint": STOCK_WRITE_ENDPOINT_NAME,
        "stock_write_payload_preview": payload_preview,
        "payload_validation": payload_validation,

        # Safety flags (all False)
        "real_stock_write_allowed": False,
        "write_api_allowed": False,
        "execution_allowed": False,
        "safety": safety,

        # Authorization gate
        "authorization_required": True,
        "next_authorization_phrase": NEXT_AUTHORIZATION_PHRASE,

        # Final decision
        "final_decision": final_decision,
        "blockers": blockers,
        "warnings": warnings,

        # Metadata
        "read_only": True,
        "no_real_ozon_call": True,
        "no_credentials_read": True,
        "no_raw_response_save": True,
    }


def build_product_38_stock_write_readiness_manual_warehouse(
    warehouse_id: int,
    stock: int = ALLOWED_STOCK_VALUE,
) -> dict[str, Any]:
    """
    Build Product 38 stock write readiness with explicit manual warehouse_id input.

    This is the recommended API for C9-A.1: explicitly passes manual operator input.

    Args:
        warehouse_id: Warehouse ID from manual operator input (must be positive integer)
        stock: Stock value (defaults to 1 as required by C9)

    Returns:
        Contract dict with Product 38 identity locked and manual warehouse source
    """
    return build_stock_write_readiness_contract(
        local_product_id=PRODUCT_38_LOCAL_ID,
        offer_id=PRODUCT_38_OFFER_ID,
        ozon_product_id=PRODUCT_38_OZON_PRODUCT_ID,
        known_local_sku=PRODUCT_38_SKU,
        warehouse_id=warehouse_id,
        warehouse_id_source="manual_operator_input",
        stock=stock,
    )