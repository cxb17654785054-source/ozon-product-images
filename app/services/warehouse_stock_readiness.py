# -*- coding: utf-8 -*-
"""Warehouse/Stock readiness contract builder.

This module provides a pure function builder for generating warehouse/stock
readiness contracts. It is intentionally read-only and safe:
- Only accepts input snapshots
- No .env reads
- No secret reads
- No DB reads/writes
- No Ozon API calls
- No file writes

The contract determines:
1. can_publish_card: Whether a product card can be published (quality+image passed)
   - Does NOT require warehouse_ready
   - Does NOT require stock_ready
   - stock=0 is allowed

2. can_make_sellable: Whether a product can be made sellable (available for purchase)
   - Requires warehouse_ready=True
   - Requires stock_ready=True (stock > 0)
   - Requires release_policy allowing sellable release

Key principle: Card publishing and stock/sellable are decoupled.
"""
from __future__ import annotations


def build_warehouse_stock_readiness_contract(
    product_snapshot: dict | None = None,
    warehouse_config_snapshot: dict | None = None,
    stock_snapshot: dict | None = None,
    release_policy_snapshot: dict | None = None,
) -> dict:
    """Build warehouse/stock readiness contract from input snapshots.

    This function is pure: it only reads the input snapshots and generates
    a contract dict. No external calls, no DB, no .env, no secrets.

    Args:
        product_snapshot: Product data snapshot (optional).
            - ozon_product_id_exists: bool (whether product exists on Ozon)
        warehouse_config_snapshot: Warehouse config snapshot (optional).
            - warehouse_id: int | None (Ozon warehouse ID)
        stock_snapshot: Stock data snapshot (optional).
            - stock: int (available stock quantity, default 0)
        release_policy_snapshot: Release policy snapshot (optional).
            - sellable_release_allowed: bool (whether sellable release is allowed)

    Returns:
        Contract dict with:
            - version: Contract version string
            - read_only: Always True
            - warehouse_ready: Whether warehouse is ready
            - stock_ready: Whether stock is ready
            - warehouse_id: Warehouse ID (or None)
            - stock: Stock quantity
            - can_publish_card: Whether card can be published
            - can_make_sellable: Whether product can be made sellable
            - blockers: List of blocker codes
            - warnings: List of warning codes
            - details: Additional details dict
            - safety: Safety flags dict (all False by design)
    """
    # Extract warehouse info
    warehouse_id = None
    if warehouse_config_snapshot:
        warehouse_id = warehouse_config_snapshot.get("warehouse_id")
        if warehouse_id is not None:
            # Validate warehouse_id is positive integer
            if isinstance(warehouse_id, bool):
                warehouse_id = None
            elif isinstance(warehouse_id, int):
                if warehouse_id <= 0:
                    warehouse_id = None
            elif isinstance(warehouse_id, float):
                if warehouse_id <= 0 or not warehouse_id.is_integer():
                    warehouse_id = None
                else:
                    # Convert valid float to int
                    warehouse_id = int(warehouse_id)
            elif isinstance(warehouse_id, str):
                try:
                    warehouse_id_int = int(warehouse_id)
                    if warehouse_id_int > 0:
                        warehouse_id = warehouse_id_int
                    else:
                        warehouse_id = None
                except (ValueError, TypeError):
                    warehouse_id = None
            else:
                warehouse_id = None

    warehouse_ready = warehouse_id is not None and isinstance(warehouse_id, int) and warehouse_id > 0

    # Extract stock info
    stock = 0
    if stock_snapshot:
        stock = stock_snapshot.get("stock", 0)
        if stock is None:
            stock = 0
        try:
            stock = int(stock)
            if stock < 0:
                stock = 0
        except (ValueError, TypeError):
            stock = 0

    stock_ready = stock > 0

    # Extract product info
    ozon_product_id_exists = False
    if product_snapshot:
        ozon_product_id_exists = product_snapshot.get("ozon_product_id_exists", False)

    # Extract release policy
    sellable_release_allowed = False
    if release_policy_snapshot:
        sellable_release_allowed = release_policy_snapshot.get("sellable_release_allowed", False)

    # Build blockers
    blockers = []

    if not warehouse_ready:
        blockers.append("WAREHOUSE_ID_MISSING")

    if not stock_ready:
        blockers.append("STOCK_NOT_READY")

    # Determine can_publish_card
    # Rule: Quality and image gates passed -> can_publish_card=True
    # stock=0 is allowed for card publishing
    # warehouse not ready is allowed for card publishing
    can_publish_card = True

    # Determine can_make_sellable
    # Rule: Must have warehouse_ready, stock_ready, stock>0, and release policy
    can_make_sellable = False
    sellable_blockers = []

    if warehouse_ready and stock_ready and stock > 0:
        if sellable_release_allowed:
            can_make_sellable = True
        else:
            sellable_blockers.append("SELLABLE_RELEASE_POLICY_NOT_ALLOWED")

    # Add sellable blockers to main blockers if relevant
    # Only add sellable blockers if warehouse and stock conditions are met
    if warehouse_ready and stock_ready and stock > 0 and not sellable_release_allowed:
        blockers.extend(sellable_blockers)

    # Build warnings
    warnings = []

    if stock == 0 and can_publish_card:
        warnings.append("STOCK_ZERO_CARD_PUBLISHABLE")

    # Build details
    details = {
        "warehouse_source": "snapshot",
        "stock_source": "snapshot",
        "ozon_product_id_exists": ozon_product_id_exists,
        "stock_zero_allows_card_publish": True,
    }

    # Build safety flags (all False by design)
    safety = {
        "ozon_api_allowed": False,
        "stock_write_allowed": False,
        "warehouse_write_allowed": False,
        "db_write_allowed": False,
    }

    return {
        "version": "warehouse_stock_readiness_contract_v1",
        "read_only": True,
        "warehouse_ready": warehouse_ready,
        "stock_ready": stock_ready,
        "warehouse_id": warehouse_id,
        "stock": stock,
        "can_publish_card": can_publish_card,
        "can_make_sellable": can_make_sellable,
        "blockers": blockers,
        "warnings": warnings,
        "details": details,
        "safety": safety,
    }