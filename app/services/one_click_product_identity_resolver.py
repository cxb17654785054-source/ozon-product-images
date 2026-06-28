# -*- coding: utf-8 -*-
"""C8-C.4 Product Identity Resolver Contract v2.

Generic product identity resolver contract for Ozon product identity resolution.
This module defines the contract and dry-run logic, not actual Ozon calls.

Design goal: Establish reusable Ozon product identity resolution pipeline
for all products, not just Product 38.

Core principles:
- Contract-based: Input/output fields explicitly defined
- Dry-run: No real Ozon calls in this module
- Product 38 locked: Current execution safety anchor
- Single endpoint: Only /v3/product/list allowed for C8-C.4
- Read-only: All write flags False
- Authorization gated: New authorization phrase required (C8-C.4)
- Transport guard: Transport injection pattern

Identity status types:
- NOT_FOUND_ON_OZON: Product not found on Ozon
- FOUND_BY_PRODUCT_ID: Found by product_id match
- FOUND_BY_OFFER_ID: Found by offer_id match
- FOUND_BUT_ID_MISMATCH: Found but ozon_product_id mismatch
- FOUND_BUT_SKU_MISMATCH: Found but sku mismatch
- FOUND_BUT_ARCHIVED: Found but archived state
- DUPLICATE_OFFER_ID: Multiple products with same offer_id
- UNKNOWN_NEEDS_OPERATOR_CHECK: Cannot resolve, needs manual review
- BLOCKED_BY_SAFETY_GATE: Blocked by safety constraints

This module NEVER:
- Calls Ozon API (contract + dry-run only)
- Reads credentials
- Performs write operations
- Saves raw response
"""
from __future__ import annotations

from typing import Any

VERSION = "product_identity_resolver_contract_v1"

# Product 38 locked identity (safety anchor for current execution)
PRODUCT_38_LOCAL_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873

# Allowed endpoint for C8-C.4
ALLOWED_ENDPOINT = "/v3/product/list"
ALLOWED_METHOD = "POST"

# Required authorization phrase for C8-C.4 (real read probe)
REQUIRED_AUTHORIZATION_PHRASE = "授权执行 C8-C.4 Product 38 offer_id 真实只读身份探测"

# Forbidden old authorization phrases (C8-B, C8-C.1, C8-C.3)
FORBIDDEN_AUTHORIZATION_PHRASES = [
    "授权执行 C8-C.3 商品身份解析 offer_id 只读探测",
    "授权执行 C8-C.1 product_id 只读探测",
    "授权执行 C8-B 只读探测",
]

# Identity status types
IDENTITY_STATUS_NOT_FOUND_ON_OZON = "NOT_FOUND_ON_OZON"
IDENTITY_STATUS_FOUND_BY_PRODUCT_ID = "FOUND_BY_PRODUCT_ID"
IDENTITY_STATUS_FOUND_BY_OFFER_ID = "FOUND_BY_OFFER_ID"
IDENTITY_STATUS_FOUND_BUT_ID_MISMATCH = "FOUND_BUT_ID_MISMATCH"
IDENTITY_STATUS_FOUND_BUT_SKU_MISMATCH = "FOUND_BUT_SKU_MISMATCH"
IDENTITY_STATUS_FOUND_BUT_ARCHIVED = "FOUND_BUT_ARCHIVED"
IDENTITY_STATUS_DUPLICATE_OFFER_ID = "DUPLICATE_OFFER_ID"
IDENTITY_STATUS_UNKNOWN_NEEDS_OPERATOR_CHECK = "UNKNOWN_NEEDS_OPERATOR_CHECK"
IDENTITY_STATUS_BLOCKED_BY_SAFETY_GATE = "BLOCKED_BY_SAFETY_GATE"

# Forbidden payload fields
FORBIDDEN_PAYLOAD_FIELDS = {
    "stock",
    "price",
    "warehouse",
    "image",
    "images",
    "publish",
}

# Required payload structure for C8-C.3
REQUIRED_PAYLOAD_STRUCTURE = {
    "limit": 1,
    "filter": {
        "offer_id": [PRODUCT_38_OFFER_ID],
        "visibility": "ALL_WITHOUT_ARCHIVED",
    },
}


class ProductIdentityResolverContract:
    """
    Contract for product identity resolution.

    Defines input/output fields and validation rules.
    Does NOT perform real Ozon calls.
    """

    @staticmethod
    def validate_input(
        local_product_id: int,
        offer_id: str,
        known_ozon_product_id: int | None = None,
        known_sku: int | None = None,
    ) -> dict[str, Any]:
        """
        Validate input fields.

        Args:
            local_product_id: Local product ID
            offer_id: Offer ID (SKU编码)
            known_ozon_product_id: Known Ozon product ID (optional)
            known_sku: Known SKU (optional)

        Returns:
            Validation result dict with:
            - valid: True/False
            - errors: List of validation errors
            - input_summary: Input fields summary
        """
        errors = []

        # Check local_product_id
        if not isinstance(local_product_id, int):
            errors.append(f"local_product_id must be int, got {type(local_product_id).__name__}")

        # Check offer_id
        if not isinstance(offer_id, str):
            errors.append(f"offer_id must be str, got {type(offer_id).__name__}")

        if not offer_id:
            errors.append("offer_id cannot be empty")

        # Check known_ozon_product_id (optional)
        if known_ozon_product_id is not None:
            if not isinstance(known_ozon_product_id, int):
                errors.append(f"known_ozon_product_id must be int, got {type(known_ozon_product_id).__name__}")

        # Check known_sku (optional)
        if known_sku is not None:
            if not isinstance(known_sku, int):
                errors.append(f"known_sku must be int, got {type(known_sku).__name__}")

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "input_summary": {
                "local_product_id": local_product_id,
                "offer_id": offer_id,
                "known_ozon_product_id": known_ozon_product_id,
                "known_sku": known_sku,
            },
        }

    @staticmethod
    def validate_authorization_phrase(authorization_phrase: str | None) -> dict[str, Any]:
        """
        Validate authorization phrase.

        Args:
            authorization_phrase: Authorization phrase string

        Returns:
            Validation result dict with:
            - valid: True/False
            - reason: Reason for validation result
        """
        if authorization_phrase is None:
            return {
                "valid": False,
                "reason": "Authorization phrase required",
            }

        if authorization_phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
            return {
                "valid": False,
                "reason": f"Forbidden authorization phrase: '{authorization_phrase}'",
            }

        if authorization_phrase != REQUIRED_AUTHORIZATION_PHRASE:
            return {
                "valid": False,
                "reason": f"Authorization phrase mismatch: expected '{REQUIRED_AUTHORIZATION_PHRASE}'",
            }

        return {
            "valid": True,
            "reason": "Authorization phrase valid",
        }

    @staticmethod
    def validate_payload_for_c8c3(
        payload: dict[str, Any],
        expected_offer_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Validate payload for C8-C.3 endpoint.

        Strict validation for /v3/product/list endpoint.

        Args:
            payload: Payload dict
            expected_offer_id: Expected offer_id in filter (optional, for generic validation)

        Returns:
            Validation result dict with:
            - valid: True/False
            - errors: List of validation errors
            - payload_summary: Payload structure summary
        """
        errors = []

        if not isinstance(payload, dict):
            return {
                "valid": False,
                "errors": [f"Payload must be dict, got {type(payload).__name__}"],
                "payload_summary": None,
            }

        # Check limit
        limit = payload.get("limit")
        if limit != 1:
            errors.append(f"limit must be 1, got {limit}")

        # Check filter exists
        filter_obj = payload.get("filter")
        if not isinstance(filter_obj, dict):
            errors.append(f"filter must be dict, got {type(filter_obj).__name__}")
            return {
                "valid": False,
                "errors": errors,
                "payload_summary": None,
            }

        # Check offer_id in filter
        offer_id_list = filter_obj.get("offer_id")
        if not isinstance(offer_id_list, list):
            errors.append(f"filter.offer_id must be list, got {type(offer_id_list).__name__}")
        elif len(offer_id_list) != 1:
            errors.append(f"filter.offer_id must contain exactly 1 item, got {len(offer_id_list)}")
        elif expected_offer_id is not None and offer_id_list[0] != expected_offer_id:
            errors.append(f"filter.offer_id must be ['{expected_offer_id}'], got {offer_id_list}")

        # Check visibility
        visibility = filter_obj.get("visibility")
        if visibility != "ALL_WITHOUT_ARCHIVED":
            errors.append(f"visibility must be 'ALL_WITHOUT_ARCHIVED', got '{visibility}'")

        # Check forbidden fields
        for field in FORBIDDEN_PAYLOAD_FIELDS:
            if field in payload:
                errors.append(f"Forbidden field in payload: {field}")
            if field in filter_obj:
                errors.append(f"Forbidden field in filter: {field}")

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "payload_summary": {
                "limit": limit,
                "filter_offer_id": offer_id_list if isinstance(offer_id_list, list) else None,
                "filter_visibility": visibility,
            },
        }

    @staticmethod
    def build_c8c3_payload() -> dict[str, Any]:
        """
        Build valid C8-C.3 payload for Product 38.

        Returns:
            Valid payload dict for /v3/product/list
        """
        return {
            "limit": 1,
            "filter": {
                "offer_id": [PRODUCT_38_OFFER_ID],
                "visibility": "ALL_WITHOUT_ARCHIVED",
            },
        }

    @staticmethod
    def build_output_contract(
        identity_status: str,
        matched_by: str | None = None,
        ozon_product_id: int | None = None,
        sku: int | None = None,
        offer_id: str | None = None,
        visible: str = "unknown",
        has_stock: str = "unknown",
        archived: str = "unknown",
        confidence: str = "unknown",
        next_action: str | None = None,
        blockers: list[str] | None = None,
        warnings: list[str] | None = None,
    ) -> dict[str, Any]:
        """
        Build output contract for identity resolution result.

        Args:
            identity_status: Identity status type
            matched_by: How identity was matched (optional)
            ozon_product_id: Ozon product ID (optional)
            sku: SKU (optional)
            offer_id: Offer ID (optional)
            visible: Visible status
            has_stock: Has stock status
            archived: Archived status
            confidence: Confidence level
            next_action: Next action recommendation (optional)
            blockers: Blockers list (optional)
            warnings: Warnings list (optional)

        Returns:
            Output contract dict
        """
        return {
            "identity_status": identity_status,
            "matched_by": matched_by,
            "ozon_product_id": ozon_product_id,
            "sku": sku,
            "offer_id": offer_id,
            "visible": visible,
            "has_stock": has_stock,
            "archived": archived,
            "confidence": confidence,
            "next_action": next_action,
            "blockers": blockers or [],
            "warnings": warnings or [],
            "raw_response_persisted": False,
            "write_calls_made": False,
        }


def build_product_identity_resolver_contract(
    local_product_id: int | None = None,
    offer_id: str | None = None,
    known_ozon_product_id: int | None = None,
    known_sku: int | None = None,
    authorization_phrase: str | None = None,
    endpoint: str | None = None,
    http_method: str | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build product identity resolver contract for dry-run.

    Generic entry point - does NOT default to Product 38.
    If identity fields are missing, returns BLOCKED status.

    Pure function: No Ozon API calls, no credentials read, no write operations.

    Args:
        local_product_id: Local product ID (required)
        offer_id: Offer ID (required)
        known_ozon_product_id: Known Ozon product ID (optional)
        known_sku: Known SKU (optional)
        authorization_phrase: Authorization phrase
        endpoint: Endpoint string
        http_method: HTTP method
        payload: Payload dict

    Returns:
        Contract dict with:
        - version: Contract version
        - contract_status: VALID / BLOCKED
        - execution_allowed: False (dry-run only)
        - input_validation: Input validation result
        - authorization_validation: Authorization validation result
        - endpoint_validation: Endpoint validation result
        - payload_validation: Payload validation result
        - product_38_locked: Product 38 safety lock status
        - output_contract: Output contract structure
        - safety_confirmations: Safety flags
    """
    # Default output contract for blocked state
    def make_blocked_contract(reason: str) -> dict[str, Any]:
        return {
            "version": VERSION,
            "contract_status": "BLOCKED",
            "execution_allowed": False,
            "input_validation": None,
            "authorization_validation": None,
            "endpoint_validation": None,
            "payload_validation": None,
            "product_38_locked": False,
            "output_contract": ProductIdentityResolverContract.build_output_contract(
                identity_status=IDENTITY_STATUS_BLOCKED_BY_SAFETY_GATE,
                blockers=[reason],
            ),
            "safety_confirmations": {
                "no_real_ozon_call": True,
                "no_credentials_read": True,
                "no_write_operations": True,
                "no_raw_response_save": True,
                "execution_gated": True,
            },
            "reason": reason,
        }

    # Validate endpoint
    if endpoint != ALLOWED_ENDPOINT:
        return make_blocked_contract(
            f"Endpoint not allowed: only {ALLOWED_ENDPOINT} is permitted for C8-C.3"
        )

    # Validate http_method
    if http_method != ALLOWED_METHOD:
        return make_blocked_contract(
            f"HTTP method not allowed: only {ALLOWED_METHOD} is permitted"
        )

    # Validate authorization phrase
    auth_validation = ProductIdentityResolverContract.validate_authorization_phrase(authorization_phrase)
    if not auth_validation["valid"]:
        return make_blocked_contract(auth_validation["reason"])

    # Require explicit identity fields - do NOT default to Product 38
    if local_product_id is None:
        return make_blocked_contract(
            "local_product_id is required for identity resolution"
        )

    if offer_id is None:
        return make_blocked_contract(
            "offer_id is required for identity resolution"
        )

    # Validate input with provided values
    input_validation = ProductIdentityResolverContract.validate_input(
        local_product_id=local_product_id,
        offer_id=offer_id,
        known_ozon_product_id=known_ozon_product_id,
        known_sku=known_sku,
    )

    if not input_validation["valid"]:
        return make_blocked_contract(f"Input validation failed: {input_validation['errors']}")

    # Validate payload (generic - does not hardcode Product 38)
    payload_validation = ProductIdentityResolverContract.validate_payload_for_c8c3(
        payload or {},
        expected_offer_id=offer_id,
    )
    if not payload_validation["valid"]:
        return make_blocked_contract(f"Payload validation failed: {payload_validation['errors']}")

    # Check Product 38 lock (only if explicitly Product 38)
    product_38_locked = (
        local_product_id == PRODUCT_38_LOCAL_ID
        and offer_id == PRODUCT_38_OFFER_ID
    )

    # All validations passed
    return {
        "version": VERSION,
        "contract_status": "VALID",
        "execution_allowed": False,  # Dry-run only
        "input_validation": input_validation,
        "authorization_validation": auth_validation,
        "endpoint_validation": {
            "endpoint": endpoint,
            "http_method": http_method,
            "valid": True,
        },
        "payload_validation": payload_validation,
        "product_38_locked": product_38_locked,
        "output_contract": ProductIdentityResolverContract.build_output_contract(
            identity_status=IDENTITY_STATUS_UNKNOWN_NEEDS_OPERATOR_CHECK,
            offer_id=offer_id,
            next_action="Ready for real read probe execution (requires transport injection)",
            warnings=["This is dry-run contract only, no real Ozon call"],
        ),
        "safety_confirmations": {
            "no_real_ozon_call": True,
            "no_credentials_read": True,
            "no_write_operations": True,
            "no_raw_response_save": True,
            "execution_gated": True,
            "product_38_locked": product_38_locked,
            "authorization_phrase_valid": True,
            "endpoint_valid": True,
            "payload_valid": True,
        },
        "next_probe_endpoint": endpoint,
        "next_probe_payload": payload,
        "required_authorization_phrase": REQUIRED_AUTHORIZATION_PHRASE,
        "reason": "Contract validated for dry-run, ready for real execution with transport injection",
    }


def build_product_38_identity_resolver_contract(
    known_ozon_product_id: int | None = None,
    known_sku: int | None = None,
    authorization_phrase: str | None = None,
    endpoint: str | None = None,
    http_method: str | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build Product 38 specific identity resolver contract.

    This is a convenience function that explicitly uses Product 38 anchor.
    Use this for Product 38 operations where the anchor is intentional.

    Args:
        known_ozon_product_id: Known Ozon product ID (optional, defaults to Product 38)
        known_sku: Known SKU (optional, defaults to Product 38)
        authorization_phrase: Authorization phrase
        endpoint: Endpoint string
        http_method: HTTP method
        payload: Payload dict (will be built if not provided)

    Returns:
        Contract dict with Product 38 identity locked
    """
    return build_product_identity_resolver_contract(
        local_product_id=PRODUCT_38_LOCAL_ID,
        offer_id=PRODUCT_38_OFFER_ID,
        known_ozon_product_id=known_ozon_product_id or PRODUCT_38_OZON_PRODUCT_ID,
        known_sku=known_sku or PRODUCT_38_SKU,
        authorization_phrase=authorization_phrase,
        endpoint=endpoint,
        http_method=http_method,
        payload=payload or ProductIdentityResolverContract.build_c8c3_payload(),
    )