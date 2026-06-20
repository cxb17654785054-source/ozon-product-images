# -*- coding: utf-8 -*-
"""Verify the already-created Product 38 Ozon card without importing or stocking."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.ozon_api import OzonAPIClient  # noqa: E402

LOCAL_PRODUCT_ID = 38
OFFER_ID = "PLATFORM-38"
OZON_PRODUCT_ID = 5178756010
ENDPOINT = "v3/product/info/list"
OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "operator_acceptance"
    / "product_38_ozon_created_card_verification.json"
)


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _lower_text(value: Any) -> str:
    return str(value or "").strip().lower()


def _extract_items(raw: dict[str, Any]) -> list[dict[str, Any]]:
    candidates = [
        raw.get("items"),
        _as_dict(raw.get("result")).get("items"),
        _as_dict(raw.get("result")).get("products"),
        raw.get("products"),
    ]
    for value in candidates:
        items = [item for item in _as_list(value) if isinstance(item, dict)]
        if items:
            return items
    return []


def _find_card(items: list[dict[str, Any]]) -> dict[str, Any] | None:
    for item in items:
        if item.get("id") == OZON_PRODUCT_ID or item.get("product_id") == OZON_PRODUCT_ID:
            return item
        if str(item.get("offer_id") or "") == OFFER_ID:
            return item
    return items[0] if len(items) == 1 else None


def _collect_messages(item: dict[str, Any], keys: tuple[str, ...]) -> list[Any]:
    messages: list[Any] = []
    for key in keys:
        value = item.get(key)
        if isinstance(value, list):
            messages.extend(value)
        elif value:
            messages.append(value)
    return messages


def _image_messages(messages: list[Any]) -> list[Any]:
    image_tokens = ("image", "images", "picture", "pictures", "pic", "pics", "photo", "photos")
    result: list[Any] = []
    for message in messages:
        text = _lower_text(message)
        if any(token in text for token in image_tokens):
            result.append(message)
    return result


def _is_warning_message(message: Any) -> bool:
    if not isinstance(message, dict):
        return False
    level = _lower_text(message.get("level"))
    return "warning" in level


def _first_present(item: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return None


def _price(item: dict[str, Any]) -> Any:
    price = _first_present(item, ("price", "marketing_price", "old_price", "min_price"))
    if price is not None:
        return price
    price_info = _as_dict(item.get("price_info"))
    return _first_present(price_info, ("price", "marketing_price", "old_price", "min_price"))


def _status_value(card: dict[str, Any], key: str) -> Any:
    direct = card.get(key)
    if direct not in (None, ""):
        return direct
    statuses = _as_dict(card.get("statuses"))
    return statuses.get(key)


def summarize_created_card(raw: dict[str, Any]) -> dict[str, Any]:
    items = _extract_items(raw)
    card = _find_card(items) or {}
    response_status = raw.get("status_code") or raw.get("response_status")
    top_level_errors = []
    for key in ("errors", "details"):
        value = raw.get(key)
        if isinstance(value, list):
            top_level_errors.extend(value)
        elif value:
            top_level_errors.append(value)
    if raw.get("error"):
        top_level_errors.append(raw["error"])

    item_error_messages = _collect_messages(card, ("errors", "validation_errors", "reasons"))
    validation_errors = top_level_errors + [
        message for message in item_error_messages if not _is_warning_message(message)
    ]
    validation_warnings = _collect_messages(card, ("warnings", "validation_warnings")) + [
        message for message in item_error_messages if _is_warning_message(message)
    ]
    image_warnings = _image_messages(validation_warnings + validation_errors)

    message_text = " ".join(
        _lower_text(value)
        for value in (raw.get("message"), raw.get("error"), raw.get("description"))
    )
    rate_limited = response_status == 429 or raw.get("code") == 8 or "rate limit" in message_text
    visibility = _lower_text(_first_present(card, ("visibility", "visible")))
    status = _first_present(card, ("status", "state", "status_name"))
    archived = (
        bool(card.get("archived"))
        or bool(card.get("is_archived"))
        or bool(card.get("is_autoarchived"))
        or visibility == "archived"
    )
    visible = (
        bool(card.get("visible"))
        if isinstance(card.get("visible"), bool)
        else visibility in ("visible", "all", "visible_on_ozon")
    )

    return {
        "local_product_id": LOCAL_PRODUCT_ID,
        "endpoint": ENDPOINT,
        "query": {"product_id": [OZON_PRODUCT_ID], "offer_id": OFFER_ID},
        "response_status": response_status,
        "rate_limited": rate_limited,
        "offer_id": card.get("offer_id") or OFFER_ID,
        "ozon_product_id": card.get("id") or card.get("product_id") or OZON_PRODUCT_ID,
        "card_exists": bool(card),
        "visible": visible,
        "archived": archived,
        "status": status or _status_value(card, "state"),
        "moderation_status": _first_present(
            card, ("moderation_status", "status_moderate", "moderate_status")
        )
        or _status_value(card, "status_moderate"),
        "validation_errors": validation_errors,
        "validation_warnings": validation_warnings,
        "image_warnings": image_warnings,
        "title": _first_present(card, ("name", "title")),
        "price": _price(card),
        "description_category_id": _first_present(card, ("description_category_id",)),
        "type_id": _first_present(card, ("type_id",)),
        "raw_summary": {
            "top_level_keys": sorted(raw.keys()),
            "item_count": len(items),
            "matched_item_keys": sorted(card.keys()) if card else [],
            "raw_code": raw.get("code"),
            "raw_message": raw.get("message"),
        },
        "safety": {
            "product_import_performed": False,
            "stock_update_performed": False,
            "stock_endpoint_called": False,
            "stock_quantity_set": 0,
        },
    }


async def check_created_card() -> dict[str, Any]:
    client = OzonAPIClient()
    raw = await client._post(ENDPOINT, {"product_id": [OZON_PRODUCT_ID]}, retries=1)
    return summarize_created_card(raw if isinstance(raw, dict) else {"result": raw})


def main() -> int:
    result = asyncio.run(check_created_card())
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\nResult saved to: {OUTPUT_PATH}")
    return 1 if result.get("rate_limited") else 0


if __name__ == "__main__":
    raise SystemExit(main())
