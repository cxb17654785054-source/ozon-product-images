# -*- coding: utf-8 -*-
"""Tests for C8-C.3 Product Identity Resolver Contract v1.

Test coverage (no real Ozon calls):
1. Input validation
2. Authorization phrase validation
3. Endpoint validation
4. Payload validation for C8-C.3
5. Forbidden authorization phrases blocked
6. Forbidden payload fields blocked
7. Multiple offer_id blocked
8. Wrong offer_id blocked
9. Wrong limit blocked
10. Wrong visibility blocked
11. Product 38 lock validation
12. Output contract structure
13. No real Ozon calls
14. No credentials read
15. No write operations
16. New authorization phrase required
17. Old authorization phrases rejected
18. Generic resolver does NOT default to Product 38
19. Generic resolver blocks when identity fields missing
20. Product 38 anchor entry point works
21. Generic resolver accepts product A without mixing Product 38
"""
from __future__ import annotations

import pytest

from app.services.one_click_product_identity_resolver import (
    build_product_identity_resolver_contract,
    build_product_38_identity_resolver_contract,
    ProductIdentityResolverContract,
    VERSION,
    PRODUCT_38_LOCAL_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    REQUIRED_AUTHORIZATION_PHRASE,
    FORBIDDEN_AUTHORIZATION_PHRASES,
    FORBIDDEN_PAYLOAD_FIELDS,
    IDENTITY_STATUS_NOT_FOUND_ON_OZON,
    IDENTITY_STATUS_FOUND_BY_PRODUCT_ID,
    IDENTITY_STATUS_FOUND_BY_OFFER_ID,
    IDENTITY_STATUS_BLOCKED_BY_SAFETY_GATE,
    IDENTITY_STATUS_UNKNOWN_NEEDS_OPERATOR_CHECK,
)


def make_valid_c8c3_payload():
    """Create valid C8-C.3 payload."""
    return ProductIdentityResolverContract.build_c8c3_payload()


# === Test 1: Input validation ===

def test_input_validation_valid():
    """Test 1: Input validation with valid fields."""
    result = ProductIdentityResolverContract.validate_input(
        local_product_id=PRODUCT_38_LOCAL_ID,
        offer_id=PRODUCT_38_OFFER_ID,
        known_ozon_product_id=PRODUCT_38_OZON_PRODUCT_ID,
        known_sku=PRODUCT_38_SKU,
    )

    assert result["valid"] is True
    assert len(result["errors"]) == 0


def test_input_validation_invalid_local_product_id():
    """Test: Invalid local_product_id type."""
    result = ProductIdentityResolverContract.validate_input(
        local_product_id="not an int",
        offer_id=PRODUCT_38_OFFER_ID,
    )

    assert result["valid"] is False
    assert any("local_product_id" in e for e in result["errors"])


def test_input_validation_empty_offer_id():
    """Test: Empty offer_id."""
    result = ProductIdentityResolverContract.validate_input(
        local_product_id=PRODUCT_38_LOCAL_ID,
        offer_id="",
    )

    assert result["valid"] is False
    assert any("offer_id cannot be empty" in e for e in result["errors"])


# === Test 2: Authorization phrase validation ===

def test_authorization_phrase_valid():
    """Test 2: Authorization phrase validation with correct phrase."""
    result = ProductIdentityResolverContract.validate_authorization_phrase(
        REQUIRED_AUTHORIZATION_PHRASE
    )

    assert result["valid"] is True


def test_authorization_phrase_none():
    """Test: None authorization phrase."""
    result = ProductIdentityResolverContract.validate_authorization_phrase(None)

    assert result["valid"] is False
    assert "Authorization phrase required" in result["reason"]


# === Test 3-5: Forbidden authorization phrases ===

def test_forbidden_authorization_phrase_c8c1():
    """Test 3: Forbidden authorization phrase C8-C.1."""
    result = ProductIdentityResolverContract.validate_authorization_phrase(
        "授权执行 C8-C.1 product_id 只读探测"
    )

    assert result["valid"] is False
    assert "Forbidden authorization phrase" in result["reason"]


def test_forbidden_authorization_phrase_c8b():
    """Test 4: Forbidden authorization phrase C8-B."""
    result = ProductIdentityResolverContract.validate_authorization_phrase(
        "授权执行 C8-B 只读探测"
    )

    assert result["valid"] is False
    assert "Forbidden authorization phrase" in result["reason"]


def test_wrong_authorization_phrase():
    """Test 5: Wrong authorization phrase."""
    result = ProductIdentityResolverContract.validate_authorization_phrase(
        "wrong phrase"
    )

    assert result["valid"] is False
    assert "Authorization phrase mismatch" in result["reason"]


# === Test 6: Endpoint validation ===

def test_endpoint_validation():
    """Test 6: Endpoint must be /v3/product/list."""
    contract = build_product_identity_resolver_contract(
        endpoint="/v3/product/info/list",  # Wrong endpoint
        http_method=ALLOWED_METHOD,
        payload=make_valid_c8c3_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert contract["contract_status"] == "BLOCKED"
    assert "Endpoint not allowed" in contract["reason"]


# === Test 7-10: Payload validation ===

def test_payload_validation_valid():
    """Test 7: Payload validation with valid structure."""
    payload = make_valid_c8c3_payload()
    result = ProductIdentityResolverContract.validate_payload_for_c8c3(
        payload,
        expected_offer_id=PRODUCT_38_OFFER_ID,
    )

    assert result["valid"] is True
    assert len(result["errors"]) == 0


def test_payload_forbidden_fields():
    """Test 8: Forbidden payload fields blocked."""
    for field in FORBIDDEN_PAYLOAD_FIELDS:
        payload = make_valid_c8c3_payload()
        payload[field] = "some value"

        result = ProductIdentityResolverContract.validate_payload_for_c8c3(
            payload,
            expected_offer_id=PRODUCT_38_OFFER_ID,
        )

        assert result["valid"] is False
        assert any(field in e for e in result["errors"])


def test_payload_multiple_offer_id():
    """Test 9: Multiple offer_id blocked."""
    payload = {
        "limit": 1,
        "filter": {
            "offer_id": [PRODUCT_38_OFFER_ID, "OTHER"],
            "visibility": "ALL_WITHOUT_ARCHIVED",
        },
    }

    result = ProductIdentityResolverContract.validate_payload_for_c8c3(
        payload,
        expected_offer_id=PRODUCT_38_OFFER_ID,
    )

    assert result["valid"] is False
    assert any("exactly 1 item" in e for e in result["errors"])


def test_payload_wrong_offer_id():
    """Test 10: Wrong offer_id blocked."""
    payload = {
        "limit": 1,
        "filter": {
            "offer_id": ["WRONG"],
            "visibility": "ALL_WITHOUT_ARCHIVED",
        },
    }

    result = ProductIdentityResolverContract.validate_payload_for_c8c3(
        payload,
        expected_offer_id=PRODUCT_38_OFFER_ID,
    )

    assert result["valid"] is False
    assert any(PRODUCT_38_OFFER_ID in e for e in result["errors"])


def test_payload_wrong_limit():
    """Test: Wrong limit blocked."""
    payload = {
        "limit": 10,  # Wrong limit
        "filter": {
            "offer_id": [PRODUCT_38_OFFER_ID],
            "visibility": "ALL_WITHOUT_ARCHIVED",
        },
    }

    result = ProductIdentityResolverContract.validate_payload_for_c8c3(
        payload,
        expected_offer_id=PRODUCT_38_OFFER_ID,
    )

    assert result["valid"] is False
    assert any("limit must be 1" in e for e in result["errors"])


def test_payload_wrong_visibility():
    """Test: Wrong visibility blocked."""
    payload = {
        "limit": 1,
        "filter": {
            "offer_id": [PRODUCT_38_OFFER_ID],
            "visibility": "VISIBLE",  # Wrong visibility
        },
    }

    result = ProductIdentityResolverContract.validate_payload_for_c8c3(
        payload,
        expected_offer_id=PRODUCT_38_OFFER_ID,
    )

    assert result["valid"] is False
    assert any("ALL_WITHOUT_ARCHIVED" in e for e in result["errors"])


# === Test 11: Product 38 lock ===

def test_product_38_lock_valid():
    """Test 11: Product 38 lock validation."""
    contract = build_product_identity_resolver_contract(
        local_product_id=PRODUCT_38_LOCAL_ID,
        offer_id=PRODUCT_38_OFFER_ID,
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_c8c3_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert contract["product_38_locked"] is True


def test_product_38_lock_invalid():
    """Test: Product 38 lock invalid (for generic resolver, non-Product-38 is allowed)."""
    contract = build_product_identity_resolver_contract(
        local_product_id=999,
        offer_id="WRONG",
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={
            "limit": 1,
            "filter": {
                "offer_id": ["WRONG"],
                "visibility": "ALL_WITHOUT_ARCHIVED",
            },
        },
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    # Should be VALID (generic resolver allows any product)
    assert contract["contract_status"] == "VALID"
    # But Product 38 locked should be False
    assert contract["product_38_locked"] is False


# === Test 12: Output contract structure ===

def test_output_contract_structure():
    """Test 12: Output contract structure."""
    output = ProductIdentityResolverContract.build_output_contract(
        identity_status=IDENTITY_STATUS_NOT_FOUND_ON_OZON,
        offer_id=PRODUCT_38_OFFER_ID,
    )

    assert "identity_status" in output
    assert "matched_by" in output
    assert "ozon_product_id" in output
    assert "sku" in output
    assert "offer_id" in output
    assert "visible" in output
    assert "has_stock" in output
    assert "archived" in output
    assert "confidence" in output
    assert "next_action" in output
    assert "blockers" in output
    assert "warnings" in output
    assert output["raw_response_persisted"] is False
    assert output["write_calls_made"] is False


# === Test 13-15: Safety confirmations ===

def test_no_real_ozon_calls():
    """Test 13: No real Ozon calls."""
    contract = build_product_38_identity_resolver_contract(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert contract["safety_confirmations"]["no_real_ozon_call"] is True


def test_no_credentials_read():
    """Test 14: No credentials read."""
    contract = build_product_38_identity_resolver_contract(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert contract["safety_confirmations"]["no_credentials_read"] is True


def test_no_write_operations():
    """Test 15: No write operations."""
    contract = build_product_38_identity_resolver_contract(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert contract["safety_confirmations"]["no_write_operations"] is True


# === Test 16-17: Authorization phrase requirements ===

def test_new_authorization_phrase_required():
    """Test 16: New authorization phrase required (C8-C.4)."""
    assert REQUIRED_AUTHORIZATION_PHRASE == "授权执行 C8-C.4 Product 38 offer_id 真实只读身份探测"


def test_old_authorization_phrases_in_forbidden_list():
    """Test 17: Old authorization phrases in forbidden list."""
    assert "授权执行 C8-C.3 商品身份解析 offer_id 只读探测" in FORBIDDEN_AUTHORIZATION_PHRASES
    assert "授权执行 C8-C.1 product_id 只读探测" in FORBIDDEN_AUTHORIZATION_PHRASES
    assert "授权执行 C8-B 只读探测" in FORBIDDEN_AUTHORIZATION_PHRASES


# === Additional tests ===

def test_constants_correct():
    """Test: Constants are correct."""
    assert PRODUCT_38_LOCAL_ID == 38
    assert PRODUCT_38_OFFER_ID == "PLATFORM-38"
    assert PRODUCT_38_OZON_PRODUCT_ID == 5178756010
    assert PRODUCT_38_SKU == 4805980873
    assert ALLOWED_ENDPOINT == "/v3/product/list"
    assert ALLOWED_METHOD == "POST"


def test_build_c8c3_payload():
    """Test: Build C8-C.3 payload."""
    payload = ProductIdentityResolverContract.build_c8c3_payload()

    assert payload["limit"] == 1
    assert payload["filter"]["offer_id"] == [PRODUCT_38_OFFER_ID]
    assert payload["filter"]["visibility"] == "ALL_WITHOUT_ARCHIVED"


def test_execution_allowed_false():
    """Test: execution_allowed is False."""
    contract = build_product_38_identity_resolver_contract(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert contract["execution_allowed"] is False


def test_version_defined():
    """Test: Version is defined."""
    assert VERSION is not None
    assert "identity_resolver" in VERSION


def test_contract_status_valid():
    """Test: Contract status VALID when all checks pass (Product 38 entry)."""
    contract = build_product_38_identity_resolver_contract(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert contract["contract_status"] == "VALID"


def test_contract_status_blocked():
    """Test: Contract status BLOCKED when checks fail."""
    contract = build_product_identity_resolver_contract(
        endpoint="/wrong",
        http_method=ALLOWED_METHOD,
        payload=make_valid_c8c3_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert contract["contract_status"] == "BLOCKED"


def test_next_probe_endpoint():
    """Test: Next probe endpoint is provided."""
    contract = build_product_38_identity_resolver_contract(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert contract["next_probe_endpoint"] == ALLOWED_ENDPOINT


def test_next_probe_payload():
    """Test: Next probe payload is provided."""
    contract = build_product_38_identity_resolver_contract(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert "next_probe_payload" in contract
    assert contract["next_probe_payload"]["limit"] == 1


def test_http_method_not_post():
    """Test: HTTP method not POST blocked."""
    contract = build_product_38_identity_resolver_contract(
        endpoint=ALLOWED_ENDPOINT,
        http_method="GET",
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert contract["contract_status"] == "BLOCKED"
    assert "HTTP method not allowed" in contract["reason"]


def test_payload_not_dict():
    """Test: Payload not dict blocked."""
    result = ProductIdentityResolverContract.validate_payload_for_c8c3(
        "not a dict",
        expected_offer_id="TEST",
    )

    assert result["valid"] is False
    assert "Payload must be dict" in result["errors"][0]


def test_filter_not_dict():
    """Test: Filter not dict blocked."""
    payload = {
        "limit": 1,
        "filter": "not a dict",
    }

    result = ProductIdentityResolverContract.validate_payload_for_c8c3(
        payload,
        expected_offer_id="TEST",
    )

    assert result["valid"] is False
    assert any("filter must be dict" in e for e in result["errors"])


def test_output_contract_blockers():
    """Test: Output contract blockers field."""
    output = ProductIdentityResolverContract.build_output_contract(
        identity_status=IDENTITY_STATUS_BLOCKED_BY_SAFETY_GATE,
        blockers=["test blocker"],
    )

    assert "test blocker" in output["blockers"]


def test_output_contract_warnings():
    """Test: Output contract warnings field."""
    output = ProductIdentityResolverContract.build_output_contract(
        identity_status=IDENTITY_STATUS_UNKNOWN_NEEDS_OPERATOR_CHECK,
        warnings=["test warning"],
    )

    assert "test warning" in output["warnings"]


# === Test 18-21: Generic resolver vs Product 38 anchor ===

def test_generic_resolver_no_input_blocked():
    """Test 18: Generic resolver does NOT default to Product 38 when no input."""
    contract = build_product_identity_resolver_contract(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_c8c3_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    # Should be BLOCKED because local_product_id and offer_id are required
    assert contract["contract_status"] == "BLOCKED"
    assert "local_product_id is required" in contract["reason"] or "offer_id is required" in contract["reason"]


def test_generic_resolver_missing_local_product_id_blocked():
    """Test: Generic resolver blocks when local_product_id missing."""
    contract = build_product_identity_resolver_contract(
        offer_id="PRODUCT-A",
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={
            "limit": 1,
            "filter": {
                "offer_id": ["PRODUCT-A"],
                "visibility": "ALL_WITHOUT_ARCHIVED",
            },
        },
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert contract["contract_status"] == "BLOCKED"
    assert "local_product_id is required" in contract["reason"]


def test_generic_resolver_missing_offer_id_blocked():
    """Test: Generic resolver blocks when offer_id missing."""
    contract = build_product_identity_resolver_contract(
        local_product_id=100,
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={
            "limit": 1,
            "filter": {
                "offer_id": ["PRODUCT-100"],
                "visibility": "ALL_WITHOUT_ARCHIVED",
            },
        },
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert contract["contract_status"] == "BLOCKED"
    assert "offer_id is required" in contract["reason"]


def test_generic_resolver_product_a_no_product_38_mixing():
    """Test 19: Generic resolver accepts product A without mixing Product 38."""
    contract = build_product_identity_resolver_contract(
        local_product_id=100,
        offer_id="PRODUCT-A",
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={
            "limit": 1,
            "filter": {
                "offer_id": ["PRODUCT-A"],
                "visibility": "ALL_WITHOUT_ARCHIVED",
            },
        },
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    # Should be VALID (not blocked)
    assert contract["contract_status"] == "VALID"

    # Should NOT have Product 38 locked
    assert contract["product_38_locked"] is False

    # Input should be exactly what we provided, no Product 38 mixing
    assert contract["input_validation"]["input_summary"]["local_product_id"] == 100
    assert contract["input_validation"]["input_summary"]["offer_id"] == "PRODUCT-A"

    # Output should have our offer_id, not Product 38
    assert contract["output_contract"]["offer_id"] == "PRODUCT-A"


def test_product_38_anchor_entry_point():
    """Test 20: Product 38 anchor entry point works."""
    contract = build_product_38_identity_resolver_contract(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    # Should be VALID
    assert contract["contract_status"] == "VALID"

    # Should have Product 38 locked
    assert contract["product_38_locked"] is True

    # Input should match Product 38
    assert contract["input_validation"]["input_summary"]["local_product_id"] == PRODUCT_38_LOCAL_ID
    assert contract["input_validation"]["input_summary"]["offer_id"] == PRODUCT_38_OFFER_ID

    # Output should have Product 38 offer_id
    assert contract["output_contract"]["offer_id"] == PRODUCT_38_OFFER_ID


def test_product_38_anchor_with_known_ids():
    """Test: Product 38 anchor with known IDs."""
    contract = build_product_38_identity_resolver_contract(
        known_ozon_product_id=PRODUCT_38_OZON_PRODUCT_ID,
        known_sku=PRODUCT_38_SKU,
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    # Should be VALID
    assert contract["contract_status"] == "VALID"

    # Should have Product 38 identity
    assert contract["input_validation"]["input_summary"]["known_ozon_product_id"] == PRODUCT_38_OZON_PRODUCT_ID
    assert contract["input_validation"]["input_summary"]["known_sku"] == PRODUCT_38_SKU


def test_c8c4_authorization_phrase_unchanged():
    """Test 4 (recheck): C8-C.4 authorization phrase unchanged."""
    assert REQUIRED_AUTHORIZATION_PHRASE == "授权执行 C8-C.4 Product 38 offer_id 真实只读身份探测"


def test_old_authorization_phrases_still_blocked():
    """Test 5 (recheck): Old authorization phrases still blocked."""
    # C8-C.3 phrase blocked (newly added to forbidden list)
    result_c8c3 = ProductIdentityResolverContract.validate_authorization_phrase(
        "授权执行 C8-C.3 商品身份解析 offer_id 只读探测"
    )
    assert result_c8c3["valid"] is False
    assert "Forbidden authorization phrase" in result_c8c3["reason"]

    # C8-C.1 phrase blocked
    result_c8c1 = ProductIdentityResolverContract.validate_authorization_phrase(
        "授权执行 C8-C.1 product_id 只读探测"
    )
    assert result_c8c1["valid"] is False
    assert "Forbidden authorization phrase" in result_c8c1["reason"]

    # C8-B phrase blocked
    result_c8b = ProductIdentityResolverContract.validate_authorization_phrase(
        "授权执行 C8-B 只读探测"
    )
    assert result_c8b["valid"] is False
    assert "Forbidden authorization phrase" in result_c8b["reason"]


def test_forbidden_payload_fields_still_blocked():
    """Test 6 (recheck): Forbidden payload fields still blocked."""
    for field in FORBIDDEN_PAYLOAD_FIELDS:
        payload = {
            "limit": 1,
            "filter": {
                "offer_id": ["TEST"],
                "visibility": "ALL_WITHOUT_ARCHIVED",
            },
        }
        payload[field] = "some value"

        result = ProductIdentityResolverContract.validate_payload_for_c8c3(
            payload,
            expected_offer_id="TEST",
        )

        assert result["valid"] is False
        assert any(field in e for e in result["errors"])