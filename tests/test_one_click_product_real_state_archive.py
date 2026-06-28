# -*- coding: utf-8 -*-
"""Tests for C8-D One-Click Product Real State Archive Contract.

Test coverage (no real Ozon calls, no raw response):
1. product_found=true + identity_matched=true + sku=None
2. offer_id=PLATFORM-38 + ozon_product_id=5178756010 match
3. sku=None does NOT trigger FOUND_BUT_SKU_MISMATCH
4. warehouse/stock not ready blocks write
5. raw_response_persisted=False enforced
6. All write flags False
7. product_found=false blocks write
8. ozon_product_id mismatch blocks write
"""
from __future__ import annotations

import pytest

from app.services.one_click_product_real_state_archive import (
    ProductRealStateArchiveContract,
    build_product_38_real_state_archive,
    VERSION,
    PRODUCT_38_LOCAL_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    IDENTITY_STATUS_FOUND_BY_OFFER_ID,
    IDENTITY_STATUS_FOUND_BY_PRODUCT_ID,
    IDENTITY_STATUS_NOT_FOUND_ON_OZON,
    IDENTITY_STATUS_FOUND_BUT_ID_MISMATCH,
    REMOTE_SKU_STATUS_NOT_RETURNED,
    REMOTE_SKU_STATUS_MATCHED,
    REMOTE_SKU_STATUS_MISMATCHED,
    WRITE_BLOCKER_WAITING_FOR_WAREHOUSE_STOCK,
)


def make_c8c4_success_summary():
    """Create C8-C.4 success summary (sku=None)."""
    return {
        "probe_status": "SUCCESS",
        "product_found": True,
        "identity_matched": True,
        "offer_id": PRODUCT_38_OFFER_ID,
        "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
        "sku": None,  # /v3/product/list may not return SKU
        "visible": "unknown",
        "has_stock": "unknown",
        "archived": "unknown",
        "read_only_effect": True,
        "write_effect": False,
        "raw_response_persisted": False,
        "write_calls_made": False,
        "reason": "Product 38 found and identity matched",
    }


def make_product_found_false_summary():
    """Create summary where product not found."""
    return {
        "probe_status": "SUCCESS",
        "product_found": False,
        "identity_matched": False,
        "offer_id": None,
        "ozon_product_id": None,
        "sku": None,
        "visible": "unknown",
        "has_stock": "unknown",
        "archived": "unknown",
        "read_only_effect": True,
        "write_effect": False,
        "raw_response_persisted": False,
        "write_calls_made": False,
        "reason": "No products found in response",
    }


def make_id_mismatch_summary():
    """Create summary where ozon_product_id mismatch."""
    return {
        "probe_status": "FAILED",
        "product_found": True,
        "identity_matched": False,
        "offer_id": PRODUCT_38_OFFER_ID,
        "ozon_product_id": 999,  # Wrong ozon_product_id
        "sku": None,
        "visible": "unknown",
        "has_stock": "unknown",
        "archived": "unknown",
        "read_only_effect": True,
        "write_effect": False,
        "raw_response_persisted": False,
        "write_calls_made": False,
        "reason": "Identity mismatch: expected ozon_product_id=5178756010, got 999",
    }


def make_sku_returned_summary():
    """Create summary where SKU is returned."""
    return {
        "probe_status": "SUCCESS",
        "product_found": True,
        "identity_matched": True,
        "offer_id": PRODUCT_38_OFFER_ID,
        "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
        "sku": PRODUCT_38_SKU,  # SKU returned and matched
        "visible": "true",
        "has_stock": "true",
        "archived": "false",
        "read_only_effect": True,
        "write_effect": False,
        "raw_response_persisted": False,
        "write_calls_made": False,
        "reason": "Product 38 found and identity matched, sku=4805980873",
    }


def make_sku_mismatched_summary():
    """Create summary where SKU is returned but mismatched."""
    return {
        "probe_status": "SUCCESS",
        "product_found": True,
        "identity_matched": True,
        "offer_id": PRODUCT_38_OFFER_ID,
        "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
        "sku": 999999,  # SKU returned but wrong
        "visible": "unknown",
        "has_stock": "unknown",
        "archived": "unknown",
        "read_only_effect": True,
        "write_effect": False,
        "raw_response_persisted": False,
        "write_calls_made": False,
        "reason": "Product 38 found and identity matched",
    }


# === Test 1: product_found=true + identity_matched=true + sku=None ===

def test_sku_none_not_mismatch():
    """Test 1: sku=None does NOT trigger SKU mismatch blocker."""
    archive = build_product_38_real_state_archive(make_c8c4_success_summary())

    assert archive["identity_status"] == IDENTITY_STATUS_FOUND_BY_OFFER_ID
    assert archive["remote_sku_status"] == REMOTE_SKU_STATUS_NOT_RETURNED
    assert archive["sku_identity_blocker"] is False
    assert archive["product_found"] is True
    assert archive["identity_matched"] is True


# === Test 2: offer_id + ozon_product_id match ===

def test_matched_by_offer_id_and_product_id():
    """Test 2: matched_by=OFFER_ID_AND_PRODUCT_ID when both match."""
    archive = build_product_38_real_state_archive(make_c8c4_success_summary())

    assert archive["matched_by"] == "OFFER_ID_AND_PRODUCT_ID"
    assert archive["offer_id"] == PRODUCT_38_OFFER_ID
    assert archive["ozon_product_id"] == PRODUCT_38_OZON_PRODUCT_ID


# === Test 3: sku=None does NOT trigger FOUND_BUT_SKU_MISMATCH ===

def test_sku_none_status():
    """Test 3: sku=None means NOT_RETURNED_BY_ENDPOINT, not mismatch."""
    archive = build_product_38_real_state_archive(make_c8c4_success_summary())

    # Should NOT have SKU mismatch status
    assert archive["remote_sku_status"] == REMOTE_SKU_STATUS_NOT_RETURNED
    # Should NOT trigger blocker
    assert archive["sku_identity_blocker"] is False


# === Test 4: warehouse/stock not ready blocks write ===

def test_warehouse_stock_blocks_write():
    """Test 4: warehouse/stock not ready blocks write."""
    archive = build_product_38_real_state_archive(make_c8c4_success_summary())

    assert archive["warehouse_ready"] is False
    assert archive["stock_ready"] is False
    assert archive["sellable_ready"] is False
    assert archive["write_allowed"] is False
    assert archive["next_write_step"] == WRITE_BLOCKER_WAITING_FOR_WAREHOUSE_STOCK


# === Test 5: raw_response_persisted=False enforced ===

def test_raw_response_not_persisted():
    """Test 5: raw_response_persisted=False enforced."""
    archive = build_product_38_real_state_archive(make_c8c4_success_summary())

    assert archive["raw_response_persisted"] is False
    # Check no raw_response field
    assert "raw_response" not in archive


# === Test 6: All write flags False ===

def test_all_write_flags_false():
    """Test 6: All write flags must be False."""
    archive = build_product_38_real_state_archive(make_c8c4_success_summary())

    write_flags = [
        "execution_allowed",
        "real_write_allowed",
        "write_api_allowed",
        "stock_write_allowed",
        "price_write_allowed",
        "warehouse_write_allowed",
        "publish_allowed",
        "image_import_allowed",
        "raw_response_persisted",
        "credentials_print_allowed",
    ]

    for flag in write_flags:
        assert archive[flag] is False, f"{flag} should be False"


# === Test 7: product_found=false blocks write ===

def test_product_not_found_blocks_write():
    """Test 7: product_found=false blocks write."""
    archive = build_product_38_real_state_archive(make_product_found_false_summary())

    assert archive["identity_status"] == IDENTITY_STATUS_NOT_FOUND_ON_OZON
    assert archive["product_found"] is False
    assert archive["identity_matched"] is False
    assert archive["matched_by"] is None
    assert archive["write_allowed"] is False


# === Test 8: ozon_product_id mismatch blocks write ===

def test_id_mismatch_blocks_write():
    """Test 8: ozon_product_id mismatch blocks write."""
    archive = build_product_38_real_state_archive(make_id_mismatch_summary())

    assert archive["identity_status"] == IDENTITY_STATUS_FOUND_BUT_ID_MISMATCH
    assert archive["product_found"] is True
    assert archive["identity_matched"] is False
    assert archive["matched_by"] is None
    assert archive["write_allowed"] is False


# === Test: SKU returned and matched ===

def test_sku_returned_matched():
    """Test: SKU returned and matched."""
    archive = build_product_38_real_state_archive(make_sku_returned_summary())

    assert archive["remote_sku"] == PRODUCT_38_SKU
    assert archive["remote_sku_status"] == REMOTE_SKU_STATUS_MATCHED
    assert archive["sku_identity_blocker"] is False


# === Test: SKU returned but mismatched ===

def test_sku_returned_mismatched():
    """Test: SKU returned but mismatched."""
    archive = build_product_38_real_state_archive(make_sku_mismatched_summary())

    assert archive["remote_sku"] == 999999
    assert archive["remote_sku_status"] == REMOTE_SKU_STATUS_MISMATCHED
    assert archive["sku_identity_blocker"] is True


# === Test: Validate archive contract ===

def test_validate_archive_contract():
    """Test: Validate archive contract."""
    archive = build_product_38_real_state_archive(make_c8c4_success_summary())
    result = ProductRealStateArchiveContract.validate_archive_contract(archive)

    assert result["valid"] is True
    assert len(result["errors"]) == 0
    assert result["safety_confirmations"]["no_raw_response"] is True
    assert result["safety_confirmations"]["all_write_flags_false"] is True


def test_validate_archive_contract_with_raw_response():
    """Test: Archive with raw_response fails validation."""
    archive = build_product_38_real_state_archive(make_c8c4_success_summary())
    archive["raw_response"] = {"some": "data"}  # Add forbidden field

    result = ProductRealStateArchiveContract.validate_archive_contract(archive)

    assert result["valid"] is False
    assert any("raw_response must not be present" in e for e in result["errors"])


def test_validate_archive_contract_with_write_flag_true():
    """Test: Archive with write_allowed=True fails validation."""
    archive = build_product_38_real_state_archive(make_c8c4_success_summary())
    archive["write_allowed"] = True  # Should be False

    result = ProductRealStateArchiveContract.validate_archive_contract(archive)

    assert result["valid"] is False
    assert any("write_allowed must be False" in e for e in result["errors"])


# === Test: Constants ===

def test_constants_correct():
    """Test: Constants are correct."""
    assert PRODUCT_38_LOCAL_ID == 38
    assert PRODUCT_38_OFFER_ID == "PLATFORM-38"
    assert PRODUCT_38_OZON_PRODUCT_ID == 5178756010
    assert PRODUCT_38_SKU == 4805980873
    assert VERSION == "one_click_product_real_state_archive_v1"


def test_status_types():
    """Test: Status types are correct."""
    assert IDENTITY_STATUS_FOUND_BY_OFFER_ID == "FOUND_BY_OFFER_ID"
    assert IDENTITY_STATUS_FOUND_BY_PRODUCT_ID == "FOUND_BY_PRODUCT_ID"
    assert IDENTITY_STATUS_NOT_FOUND_ON_OZON == "NOT_FOUND_ON_OZON"
    assert IDENTITY_STATUS_FOUND_BUT_ID_MISMATCH == "FOUND_BUT_ID_MISMATCH"
    assert REMOTE_SKU_STATUS_NOT_RETURNED == "NOT_RETURNED_BY_ENDPOINT"
    assert REMOTE_SKU_STATUS_MATCHED == "MATCHED"
    assert REMOTE_SKU_STATUS_MISMATCHED == "MISMATCHED"


# === Test: Archive fields complete ===

def test_archive_fields_complete():
    """Test: Archive has all required fields."""
    archive = build_product_38_real_state_archive(make_c8c4_success_summary())

    required_fields = [
        "version",
        "mode",
        "local_product_id",
        "offer_id",
        "known_local_sku",
        "ozon_product_id",
        "identity_status",
        "product_found",
        "identity_matched",
        "matched_by",
        "remote_sku",
        "remote_sku_status",
        "sku_identity_blocker",
        "visible",
        "has_stock",
        "archived",
        "warehouse_ready",
        "stock_ready",
        "sellable_ready",
        "write_allowed",
        "next_write_step",
        "execution_allowed",
        "real_write_allowed",
        "write_api_allowed",
        "stock_write_allowed",
        "price_write_allowed",
        "warehouse_write_allowed",
        "publish_allowed",
        "image_import_allowed",
        "raw_response_persisted",
        "credentials_print_allowed",
        "source_probe",
        "archive_reason",
    ]

    for field in required_fields:
        assert field in archive, f"Missing field: {field}"