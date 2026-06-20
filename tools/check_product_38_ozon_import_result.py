# -*- coding: utf-8 -*-
"""Check the single Product 38 Ozon import result for task_id 4879450823."""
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

TASK_ID = 4879450823
EXPECTED_OFFER_ID = "PLATFORM-38"
ENDPOINT = "v1/product/import/info"
OUTPUT_PATH = PROJECT_ROOT / "data" / "operator_acceptance" / "product_38_ozon_import_result.json"


def _as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _lower_text(value: Any) -> str:
    return str(value or "").strip().lower()


def _extract_items(raw: dict[str, Any]) -> list[dict[str, Any]]:
    result = raw.get("result")
    if isinstance(result, dict):
        return [item for item in _as_list(result.get("items")) if isinstance(item, dict)]
    return [item for item in _as_list(raw.get("items")) if isinstance(item, dict)]


def _extract_errors(raw: dict[str, Any], items: list[dict[str, Any]]) -> list[Any]:
    errors: list[Any] = []
    for key in ("errors", "details"):
        value = raw.get(key)
        if isinstance(value, list):
            errors.extend(value)
        elif isinstance(value, dict):
            nested_errors = value.get("errors")
            if isinstance(nested_errors, list):
                errors.extend(nested_errors)
            elif value:
                errors.append(value)
    if raw.get("error"):
        errors.append(raw["error"])
    for item in items:
        item_errors = item.get("errors")
        if isinstance(item_errors, list):
            errors.extend(error for error in item_errors if not _is_warning(error))
    return errors


def _extract_warnings(raw: dict[str, Any], items: list[dict[str, Any]]) -> list[Any]:
    warnings: list[Any] = []
    value = raw.get("warnings")
    if isinstance(value, list):
        warnings.extend(value)
    for item in items:
        item_errors = item.get("errors")
        if isinstance(item_errors, list):
            warnings.extend(error for error in item_errors if _is_warning(error))
        item_warnings = item.get("warnings")
        if isinstance(item_warnings, list):
            warnings.extend(item_warnings)
    return warnings


def _is_warning(value: Any) -> bool:
    return isinstance(value, dict) and _lower_text(value.get("level")) == "warning"


def _find_product_item(items: list[dict[str, Any]]) -> dict[str, Any] | None:
    for item in items:
        if item.get("offer_id") == EXPECTED_OFFER_ID:
            return item
    return items[0] if len(items) == 1 else None


def summarize_import_result(raw: dict[str, Any]) -> dict[str, Any]:
    items = _extract_items(raw)
    item = _find_product_item(items) or {}
    errors = _extract_errors(raw, items)
    warnings = _extract_warnings(raw, items)

    status = (
        raw.get("status")
        or (raw.get("result") if isinstance(raw.get("result"), str) else None)
        or item.get("status")
        or item.get("state")
    )
    status_text = _lower_text(status)
    message_text = " ".join(
        _lower_text(value)
        for value in (raw.get("message"), raw.get("error"), raw.get("description"))
    )
    response_status = raw.get("status_code") or raw.get("response_status")
    rate_limited = response_status == 429 or raw.get("code") == 8 or "rate limit" in message_text
    pending = any(token in status_text for token in ("pending", "progress", "processing", "queued"))
    failed = bool(errors) or any(token in status_text for token in ("failed", "error", "rejected"))
    success = bool(item) and not failed and not pending and (
        bool(item.get("product_id") or item.get("ozon_product_id"))
        or any(token in status_text for token in ("imported", "success", "created", "updated", "processed"))
    )

    ozon_product_id = item.get("product_id") or item.get("ozon_product_id")
    return {
        "task_id": TASK_ID,
        "endpoint": ENDPOINT,
        "response_status": response_status,
        "rate_limited": rate_limited,
        "status": status,
        "result": raw.get("result"),
        "pending": pending,
        "success": success,
        "failed": failed,
        "items": items,
        "errors": errors,
        "warnings": warnings,
        "offer_id": item.get("offer_id") or EXPECTED_OFFER_ID,
        "ozon_product_id": ozon_product_id,
        "product_id": ozon_product_id,
        "is_created": bool(success and ozon_product_id),
        "is_updated": bool(success and not ozon_product_id and "updated" in status_text),
        "item_errors": [
            error for error in _as_list(item.get("errors")) if not _is_warning(error)
        ],
        "item_warnings": [
            error for error in _as_list(item.get("errors")) if _is_warning(error)
        ]
        + _as_list(item.get("warnings")),
        "import_status_raw_summary": {
            "top_level_keys": sorted(raw.keys()),
            "item_count": len(items),
            "matched_offer_id": item.get("offer_id"),
            "raw_code": raw.get("code"),
            "raw_message": raw.get("message"),
        },
        "raw": raw,
        "safety": {
            "product_import_performed": False,
            "stock_update_performed": False,
            "stock_endpoint_called": False,
            "stock_quantity_set": 0,
        },
    }


async def check_import_result() -> dict[str, Any]:
    client = OzonAPIClient()
    raw = await client._post(ENDPOINT, {"task_id": TASK_ID}, retries=1)
    return summarize_import_result(raw if isinstance(raw, dict) else {"result": raw})


def main() -> int:
    result = asyncio.run(check_import_result())
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\nResult saved to: {OUTPUT_PATH}")
    return 0 if not result.get("rate_limited") else 1


if __name__ == "__main__":
    raise SystemExit(main())
