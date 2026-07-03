# -*- coding: utf-8 -*-
"""Internal one-click read probe runner.

The runner is service-policy controlled: by default it performs no Ozon call.
When a caller supplies both policy allowance and an injected transport, it can
call the single read-only product-info endpoint and return a compact resume
summary for one-click planning.
"""
from __future__ import annotations

from typing import Any, Callable


VERSION = "one_click_state_probe_runner_v1"

ALLOWED_STATE_PROBE_ENDPOINT = "/v3/product/info/list"
ALLOWED_STATE_PROBE_METHOD = "POST"

TransportCallable = Callable[[str, str, dict[str, Any]], dict[str, Any]]


def run_one_click_state_probe(
    *,
    product_id: int,
    product_data: dict[str, Any] | None,
    read_probe_allowed: bool = False,
    transport: TransportCallable | None = None,
) -> dict[str, Any]:
    """Run the internal read probe when service policy allows it."""
    base_product_data = dict(product_data or {})

    if not read_probe_allowed:
        return _blocked_probe("PROBE_POLICY_BLOCKED", "READ_PROBE_NOT_ALLOWED")

    if transport is None:
        return _blocked_probe("PROBE_WAITING_FOR_TRANSPORT", "READ_PROBE_TRANSPORT_MISSING")

    payload = _build_probe_payload(base_product_data)
    if not payload:
        return _blocked_probe("PROBE_BLOCKED", "OFFER_ID_OR_OZON_PRODUCT_ID_REQUIRED")

    try:
        raw_response = transport(
            ALLOWED_STATE_PROBE_ENDPOINT,
            ALLOWED_STATE_PROBE_METHOD,
            payload,
        )
    except Exception as exc:
        return {
            **_blocked_probe("PROBE_CALL_FAILED", str(exc)),
            "no_ozon_api_call": False,
            "endpoints": [ALLOWED_STATE_PROBE_ENDPOINT],
        }

    normalized = _normalize_probe_response(raw_response, base_product_data)
    return {
        "version": VERSION,
        "probe_status": "PROBE_CALL_COMPLETED",
        "product_id": product_id,
        "product_found": normalized["product_found"],
        "identity_matched": normalized["identity_matched"],
        "identity_status": normalized["identity_status"],
        "ozon_product_id": normalized["ozon_product_id"],
        "remote_sku": normalized["remote_sku"],
        "offer_id": normalized["offer_id"],
        "images_imported": normalized["images_imported"],
        "current_price": normalized["current_price"],
        "warehouse_id": normalized["warehouse_id"],
        "current_stock": normalized["current_stock"],
        "sellable_status": normalized["sellable_status"],
        "visibility_details": normalized["visibility_details"],
        "no_ozon_api_call": False,
        "real_write_performed": False,
        "endpoints": [ALLOWED_STATE_PROBE_ENDPOINT],
    }


def _blocked_probe(status: str, reason: str) -> dict[str, Any]:
    return {
        "version": VERSION,
        "probe_status": status,
        "blocked_reason": reason,
        "product_found": False,
        "identity_matched": False,
        "no_ozon_api_call": True,
        "real_write_performed": False,
        "endpoints": [],
    }


def _build_probe_payload(product_data: dict[str, Any]) -> dict[str, list[Any]]:
    payload: dict[str, list[Any]] = {}
    offer_id = product_data.get("offer_id")
    ozon_product_id = product_data.get("ozon_product_id")

    if offer_id:
        payload["offer_id"] = [offer_id]
    if ozon_product_id:
        payload["product_id"] = [ozon_product_id]

    return payload


def _normalize_probe_response(
    raw_response: dict[str, Any],
    product_data: dict[str, Any],
) -> dict[str, Any]:
    item = _first_item(raw_response)
    expected_offer_id = product_data.get("offer_id")
    expected_ozon_product_id = product_data.get("ozon_product_id")

    if not item:
        return {
            "product_found": False,
            "identity_matched": False,
            "identity_status": "NOT_FOUND",
            "ozon_product_id": expected_ozon_product_id,
            "remote_sku": product_data.get("sku"),
            "offer_id": expected_offer_id,
            "images_imported": False,
            "current_price": None,
            "warehouse_id": None,
            "current_stock": None,
            "sellable_status": "UNKNOWN",
            "visibility_details": {},
        }

    remote_offer_id = item.get("offer_id") or expected_offer_id
    remote_ozon_product_id = item.get("id") or item.get("product_id") or expected_ozon_product_id
    remote_sku = item.get("sku")
    identity_matched = _identity_matches(
        expected_offer_id=expected_offer_id,
        expected_ozon_product_id=expected_ozon_product_id,
        remote_offer_id=remote_offer_id,
        remote_ozon_product_id=remote_ozon_product_id,
    )

    warehouse_id, current_stock = _extract_stock(
        item,
        target_warehouse_id=product_data.get("warehouse_id"),
    )
    return {
        "product_found": True,
        "identity_matched": identity_matched,
        "identity_status": "MATCHED" if identity_matched else "MISMATCHED",
        "ozon_product_id": remote_ozon_product_id,
        "remote_sku": remote_sku,
        "offer_id": remote_offer_id,
        "images_imported": _has_images(item),
        "current_price": _extract_price(item),
        "warehouse_id": warehouse_id,
        "current_stock": current_stock,
        "sellable_status": item.get("visibility") or item.get("status") or "UNKNOWN",
        "visibility_details": item.get("visibility_details") or {},
    }


def _first_item(raw_response: dict[str, Any]) -> dict[str, Any] | None:
    result = raw_response.get("result", {})
    items = result.get("items", []) if isinstance(result, dict) else []
    if isinstance(items, list) and items:
        first = items[0]
        return first if isinstance(first, dict) else None
    return None


def _identity_matches(
    *,
    expected_offer_id: Any,
    expected_ozon_product_id: Any,
    remote_offer_id: Any,
    remote_ozon_product_id: Any,
) -> bool:
    offer_matches = not expected_offer_id or remote_offer_id == expected_offer_id
    product_matches = (
        not expected_ozon_product_id
        or str(remote_ozon_product_id) == str(expected_ozon_product_id)
    )
    return bool(offer_matches and product_matches)


def _has_images(item: dict[str, Any]) -> bool:
    images = item.get("images") or item.get("pictures") or item.get("primary_image")
    if isinstance(images, list):
        return len(images) > 0
    return bool(images)


def _extract_price(item: dict[str, Any]) -> float | None:
    price_source = item.get("price") or item.get("marketing_price")
    if isinstance(price_source, dict):
        price_source = price_source.get("price") or price_source.get("marketing_price")
    try:
        return float(price_source) if price_source not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _extract_stock(
    item: dict[str, Any],
    *,
    target_warehouse_id: Any = None,
) -> tuple[int | None, int | None]:
    stocks = item.get("stocks")
    if not isinstance(stocks, list) or not stocks:
        return None, None

    target_warehouse_id_int = _int_or_none(target_warehouse_id)
    selected_stock = None
    if target_warehouse_id_int is not None:
        for stock_item in stocks:
            if not isinstance(stock_item, dict):
                continue
            if _int_or_none(stock_item.get("warehouse_id")) == target_warehouse_id_int:
                selected_stock = stock_item
                break

    if selected_stock is None:
        selected_stock = stocks[0] if isinstance(stocks[0], dict) else {}

    warehouse_id = selected_stock.get("warehouse_id")
    present = selected_stock.get("present")

    return _int_or_none(warehouse_id), _int_or_none(present)


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None
