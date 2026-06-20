"""Check Product 38 Ozon product upload/update quota.

This tool calls only /v4/product/info/limit. It does not import products,
update stock, update prices, or touch warehouse/account settings.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.ozon_api import OzonAPIClient  # noqa: E402


PRODUCT_ID = 38
RUN_ID = "LP-38-20260620040821"
ENDPOINT = "/v4/product/info/limit"
RESULT_PATH = ROOT / "data" / "operator_acceptance" / "product_38_ozon_product_info_limit_check.json"


def _deep_find_first(data: Any, names: set[str]) -> Any:
    if isinstance(data, dict):
        for key, value in data.items():
            if key in names:
                return value
        for value in data.values():
            found = _deep_find_first(value, names)
            if found is not None:
                return found
    elif isinstance(data, list):
        for item in data:
            found = _deep_find_first(item, names)
            if found is not None:
                return found
    return None


def _deep_find_operation_limits(data: Any) -> Any:
    return _deep_find_first(data, {"operation_limits", "operationLimits", "limits"})


def _extract_remaining_create_limit(data: dict[str, Any]) -> Any:
    return _deep_find_first(
        data,
        {
            "remaining_create_limit",
            "remainingCreateLimit",
            "create_remaining",
            "createRemaining",
            "daily_create_remaining",
            "dailyCreateRemaining",
        },
    )


def _extract_remaining_update_limit(data: dict[str, Any]) -> Any:
    return _deep_find_first(
        data,
        {
            "remaining_update_limit",
            "remainingUpdateLimit",
            "update_remaining",
            "updateRemaining",
            "daily_update_remaining",
            "dailyUpdateRemaining",
        },
    )


def build_result(response: dict[str, Any]) -> dict[str, Any]:
    result = response.get("result") if isinstance(response.get("result"), dict) else response
    errors: list[Any] = []
    warnings: list[str] = []

    if response.get("error"):
        errors.append(response["error"])
    if response.get("details"):
        errors.append(response["details"])
    if response.get("code") or response.get("message"):
        errors.append({"code": response.get("code"), "message": response.get("message")})
    if response.get("status_code") is None:
        warnings.append("response_status_unavailable_from_client")

    message = str(response.get("message") or response.get("error") or "")
    rate_limited = response.get("code") == 8 or "rate limit" in message.lower()
    if rate_limited:
        warnings.append("ozon_rate_limit_detected")

    return {
        "product_id": PRODUCT_ID,
        "run_id": RUN_ID,
        "operation": "product_info_limit_check",
        "endpoint": ENDPOINT,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "ozon_write_performed": False,
        "stock_update_performed": False,
        "product_import_performed": False,
        "response_status": response.get("status_code"),
        "rate_limited": rate_limited,
        "raw_limit_summary": result,
        "remaining_create_limit": _extract_remaining_create_limit(result),
        "remaining_update_limit": _extract_remaining_update_limit(result),
        "operation_limits": _deep_find_operation_limits(result),
        "errors": errors,
        "warnings": warnings,
    }


async def main() -> int:
    client = OzonAPIClient()
    response = await client.get_product_info_limit()
    result = build_result(response if isinstance(response, dict) else {"raw_response": response})

    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not result["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
