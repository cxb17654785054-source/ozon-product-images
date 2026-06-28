# -*- coding: utf-8 -*-
"""Tests for C8 One-Click Read-Only Probe Plan.

Test coverage:
1. Product 38 identity correct: generate read_only_probe plan
2. product_id not 38: BLOCKED
3. offer_id mismatch: BLOCKED
4. ozon_product_id mismatch: BLOCKED
5. requested action UPDATE_PRICE: BLOCKED
6. requested action UPDATE_STOCK: BLOCKED
7. requested action IMPORT_IMAGES: BLOCKED
8. requested action CREATE_CARD: BLOCKED
9. requested action MAKE_SELLABLE: BLOCKED
10. allowed_read_methods: only read methods
11. forbidden_write_methods: must list write APIs
12. execution_allowed = false
13. real_write_allowed = false
14. write_api_allowed = false
15. credentials_print_allowed = false
16. no token/secret/cookie/localStorage/browser profile read
17. no real Ozon call (contract only)
"""
from __future__ import annotations

import pytest

from app.services.one_click_read_only_probe_plan import (
    build_one_click_read_only_probe_plan,
    VERSION,
    PROBE_STATUS_READY,
    PROBE_STATUS_PRODUCT_IDENTITY_MISMATCH,
    PROBE_STATUS_WRITE_ACTION_REQUESTED,
    PROBE_STATUS_NOT_AUTHORIZED,
    PRODUCT_38_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    ALLOWED_READ_METHODS,
    FORBIDDEN_WRITE_METHODS,
)


# === Test 1: Product 38 identity correct: generate read_only_probe plan ===

def test_product_38_identity_correct_probe_plan_ready():
    """Test Product 38 correct identity generates PROBE_PLAN_READY."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        probe_request={
            "mode": "read_only_probe",
            "requested_actions": [],
        },
    )

    assert result["version"] == VERSION
    assert result["mode"] == "read_only_probe"
    assert result["probe_status"] == PROBE_STATUS_READY
    assert result["execution_allowed"] is False
    assert result["read_only"] is True


# === Test 2: product_id not 38: BLOCKED ===

def test_product_id_not_38_blocked():
    """Test product_id not 38 results in PRODUCT_IDENTITY_MISMATCH."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": 999,  # Wrong product_id
            "offer_id": PRODUCT_38_OFFER_ID,
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    assert result["probe_status"] == PROBE_STATUS_PRODUCT_IDENTITY_MISMATCH
    assert result["execution_allowed"] is False
    assert "PRODUCT_ID_MISMATCH" in result["final_decision"]["reason"]


# === Test 3: offer_id mismatch: BLOCKED ===

def test_offer_id_mismatch_blocked():
    """Test offer_id mismatch results in PRODUCT_IDENTITY_MISMATCH."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": "WRONG-OFFER",  # Wrong offer_id
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    assert result["probe_status"] == PROBE_STATUS_PRODUCT_IDENTITY_MISMATCH
    assert result["execution_allowed"] is False
    assert "OFFER_ID_MISMATCH" in result["final_decision"]["reason"]


# === Test 4: ozon_product_id mismatch: BLOCKED ===

def test_ozon_product_id_mismatch_blocked():
    """Test ozon_product_id mismatch results in PRODUCT_IDENTITY_MISMATCH."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": 9999999999,  # Wrong ozon_product_id
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    assert result["probe_status"] == PROBE_STATUS_PRODUCT_IDENTITY_MISMATCH
    assert result["execution_allowed"] is False
    assert "OZON_PRODUCT_ID_MISMATCH" in result["final_decision"]["reason"]


# === Test 5: requested action UPDATE_PRICE: BLOCKED ===

def test_update_price_write_action_blocked():
    """Test requested UPDATE_PRICE results in WRITE_ACTION_REQUESTED."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        probe_request={
            "mode": "read_only_probe",
            "requested_actions": ["UPDATE_PRICE"],
        },
    )

    assert result["probe_status"] == PROBE_STATUS_WRITE_ACTION_REQUESTED
    assert result["execution_allowed"] is False
    assert "UPDATE_PRICE" in result["blocked_actions"]
    assert "WRITE_ACTIONS_REQUESTED" in result["final_decision"]["reason"]


# === Test 6: requested action UPDATE_STOCK: BLOCKED ===

def test_update_stock_write_action_blocked():
    """Test requested UPDATE_STOCK results in WRITE_ACTION_REQUESTED."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        probe_request={
            "mode": "read_only_probe",
            "requested_actions": ["UPDATE_STOCK"],
        },
    )

    assert result["probe_status"] == PROBE_STATUS_WRITE_ACTION_REQUESTED
    assert result["execution_allowed"] is False
    assert "UPDATE_STOCK" in result["blocked_actions"]


# === Test 7: requested action IMPORT_IMAGES: BLOCKED ===

def test_import_images_write_action_blocked():
    """Test requested IMPORT_IMAGES results in WRITE_ACTION_REQUESTED."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        probe_request={
            "mode": "read_only_probe",
            "requested_actions": ["IMPORT_IMAGES"],
        },
    )

    assert result["probe_status"] == PROBE_STATUS_WRITE_ACTION_REQUESTED
    assert result["execution_allowed"] is False
    assert "IMPORT_IMAGES" in result["blocked_actions"]


# === Test 8: requested action CREATE_CARD: BLOCKED ===

def test_create_card_write_action_blocked():
    """Test requested CREATE_CARD results in WRITE_ACTION_REQUESTED."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        probe_request={
            "mode": "read_only_probe",
            "requested_actions": ["CREATE_CARD"],
        },
    )

    assert result["probe_status"] == PROBE_STATUS_WRITE_ACTION_REQUESTED
    assert result["execution_allowed"] is False
    assert "CREATE_CARD" in result["blocked_actions"]


# === Test 9: requested action MAKE_SELLABLE: BLOCKED ===

def test_make_sellable_write_action_blocked():
    """Test requested MAKE_SELLABLE results in WRITE_ACTION_REQUESTED."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        probe_request={
            "mode": "read_only_probe",
            "requested_actions": ["MAKE_SELLABLE"],
        },
    )

    assert result["probe_status"] == PROBE_STATUS_WRITE_ACTION_REQUESTED
    assert result["execution_allowed"] is False
    assert "MAKE_SELLABLE" in result["blocked_actions"]


# === Test 10: allowed_read_methods: read-only effect methods ===

def test_allowed_read_methods_read_only_effect():
    """Test allowed_read_methods contains only read-only effect methods.

    Key distinction: HTTP method vs. write effect.
    Some Ozon "read" APIs use POST (e.g., /v3/product/info/list).
    These have read_only_effect=True, write_effect=False.
    """
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    assert result["allowed_read_methods"] == dict(ALLOWED_READ_METHODS)

    # Verify all have read_only_effect=True and write_effect=False
    for endpoint, info in result["allowed_read_methods"].items():
        assert info["read_only_effect"] is True
        assert info["write_effect"] is False
        assert "http_method" in info
        assert "purpose" in info


def test_allowed_read_methods_can_use_post():
    """Test that allowed_read_methods can include POST methods with read-only effect.

    Ozon Seller API uses POST for some read operations.
    HTTP method is not the criterion; write effect is.
    """
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    # /v3/product/info/list uses POST but is read-only effect
    assert "/v3/product/info/list" in result["allowed_read_methods"]
    info = result["allowed_read_methods"]["/v3/product/info/list"]
    assert info["http_method"] == "POST"
    assert info["read_only_effect"] is True
    assert info["write_effect"] is False


# === Test 11: forbidden_write_methods: must list write APIs ===

def test_forbidden_write_methods_list_write_apis():
    """Test forbidden_write_methods lists all write effect APIs."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    assert result["forbidden_write_methods"] == dict(FORBIDDEN_WRITE_METHODS)

    # Verify all have write_effect=True
    for endpoint, info in result["forbidden_write_methods"].items():
        assert info["write_effect"] is True
        assert info["read_only_effect"] is False
        assert "forbidden_reason" in info

    # Verify critical write methods are forbidden
    assert "/v3/product/import" in result["forbidden_write_methods"]
    assert "/v2/product/stocks/import" in result["forbidden_write_methods"]
    assert "/v2/product/price/update" in result["forbidden_write_methods"]
    assert "/v1/product/publish" in result["forbidden_write_methods"]


# === Test 12: execution_allowed = false ===

def test_execution_allowed_always_false():
    """Test execution_allowed is always False."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    assert result["execution_allowed"] is False
    assert result["final_decision"]["execution_allowed"] is False


# === Test 13: real_write_allowed = false ===

def test_real_write_allowed_always_false():
    """Test real_write_allowed is always False."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    assert result["real_write_allowed"] is False
    assert result["final_decision"]["real_write_allowed"] is False


# === Test 14: write_api_allowed = false ===

def test_write_api_allowed_always_false():
    """Test write_api_allowed is always False."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    assert result["write_api_allowed"] is False
    assert result["final_decision"]["write_api_allowed"] is False


# === Test 15: credentials_print_allowed = false ===

def test_credentials_print_allowed_always_false():
    """Test credentials_print_allowed is always False."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    assert result["credentials_print_allowed"] is False
    assert result["final_decision"]["credentials_print_allowed"] is False


# === Test 16: no token/secret/cookie/localStorage/browser profile read ===

def test_no_credential_read():
    """Test function does not read token/secret/cookie/localStorage/browser profile."""
    # This is a design contract test - the function is pure
    # It only reads the input dict and returns a new dict
    # No external credential read

    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    # Verify result is valid
    assert result["version"] == VERSION
    assert result["read_only"] is True

    # Safety flags should all be True
    assert result["safety"]["no_ozon_api_call"] is True
    assert result["safety"]["no_credentials_print"] is True


# === Test 17: no real Ozon call (contract only) ===

def test_contract_only_no_real_ozon_call():
    """Test function is contract/dry-run only, no real Ozon call."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    # Verify this is contract/dry-run layer
    assert result["final_decision"]["note"] == "C8_IS_CONTRACT_DRY_RUN_LAYER_NO_REAL_OZON_CALL"
    assert result["execution_allowed"] is False
    assert result["safety"]["no_ozon_api_call"] is True


# === Additional coverage tests ===

def test_sku_mismatch_blocked():
    """Test SKU mismatch results in PRODUCT_IDENTITY_MISMATCH."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "sku": 9999999999,  # Wrong SKU
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    assert result["probe_status"] == PROBE_STATUS_PRODUCT_IDENTITY_MISMATCH
    assert "SKU_MISMATCH" in result["final_decision"]["reason"]


def test_mode_mismatch_blocked():
    """Test mode mismatch results in NOT_AUTHORIZED."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
        },
        probe_request={
            "mode": "real_execution",  # Wrong mode
        },
    )

    assert result["probe_status"] == PROBE_STATUS_NOT_AUTHORIZED
    assert "MODE_MISMATCH" in result["final_decision"]["reason"]


def test_null_product_identity_snapshot_blocked():
    """Test null product_identity_snapshot results in NOT_AUTHORIZED."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot=None,
        probe_request={
            "mode": "read_only_probe",
        },
    )

    assert result["probe_status"] == PROBE_STATUS_NOT_AUTHORIZED
    assert result["execution_allowed"] is False


def test_multiple_write_actions_blocked():
    """Test multiple write actions results in WRITE_ACTION_REQUESTED."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
        },
        probe_request={
            "mode": "read_only_probe",
            "requested_actions": ["CREATE_CARD", "UPDATE_PRICE", "UPDATE_STOCK"],
        },
    )

    assert result["probe_status"] == PROBE_STATUS_WRITE_ACTION_REQUESTED
    assert len(result["blocked_actions"]) == 3
    assert "CREATE_CARD" in result["blocked_actions"]
    assert "UPDATE_PRICE" in result["blocked_actions"]
    assert "UPDATE_STOCK" in result["blocked_actions"]


def test_product_identity_preserved():
    """Test product identity is preserved in result."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        probe_request={
            "mode": "read_only_probe",
        },
    )

    assert result["product_identity"]["product_id"] == PRODUCT_38_ID
    assert result["product_identity"]["offer_id"] == PRODUCT_38_OFFER_ID
    assert result["product_identity"]["ozon_product_id"] == PRODUCT_38_OZON_PRODUCT_ID
    assert result["product_identity"]["sku"] == PRODUCT_38_SKU


def test_version_correct():
    """Test version is correct."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
        },
    )

    assert result["version"] == VERSION


def test_read_only_always_true():
    """Test read_only is always True."""
    result = build_one_click_read_only_probe_plan(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
        },
    )

    assert result["read_only"] is True