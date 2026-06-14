# -*- coding: utf-8 -*-
"""Read-only Ozon Seller API connectivity gate for real guarded submits."""
from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import settings
from app.services.ozon_api import OzonAPIClient

READ_ONLY_ENDPOINT = "v1/seller/info"
DEFAULT_TRANSPORT_ORDER = ("powershell", "curl")
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _proxy_source() -> str:
    if settings.ozon_api_proxy.strip():
        return "OZON_API_PROXY"
    if os.environ.get("HTTPS_PROXY", "").strip():
        return "HTTPS_PROXY"
    if os.environ.get("HTTP_PROXY", "").strip():
        return "HTTP_PROXY"
    return "none"


def _proxy_configured() -> bool:
    return bool(
        settings.ozon_api_proxy.strip()
        or os.environ.get("HTTPS_PROXY", "").strip()
        or os.environ.get("HTTP_PROXY", "").strip()
    )


def _summarize_error(value: Any) -> str:
    if isinstance(value, dict):
        for key in ("details", "error", "message", "body_preview", "parse_error"):
            text = str(value.get(key) or "").strip()
            if text:
                return text[:240]
    return str(value or "")[:240]


def _classify_failure(result: dict) -> tuple[str, str]:
    error = str(result.get("error") or "").lower()
    details = str(result.get("details") or result.get("message") or "").lower()
    combined = f"{error} {details}"
    if "timeout" in combined:
        return "timeout", _summarize_error(result)
    if "tls" in combined or "ssl" in combined or "handshake" in combined:
        return "tls", _summarize_error(result)
    if "network" in combined or "connection" in combined or "curl" in combined:
        return "network", _summarize_error(result)
    if result.get("status_code"):
        return "http_error", _summarize_error(result)
    return "api_error", _summarize_error(result)


def _response_success(result: dict) -> bool:
    if not isinstance(result, dict) or result.get("error"):
        return False
    if "result" in result:
        return True
    return bool(result.get("company") or result.get("ratings") or result.get("subscription"))


def _contains_secret(value: Any, secrets: set[str]) -> bool:
    if isinstance(value, dict):
        return any(_contains_secret(child, secrets) for child in value.values())
    if isinstance(value, list):
        return any(_contains_secret(child, secrets) for child in value)
    text = str(value)
    return any(secret and secret in text for secret in secrets)


async def probe_ozon_read_only_connectivity(
    run_id: str,
    package_dir: Path,
    attempts: int = 5,
    transport_order: tuple[str, ...] = DEFAULT_TRANSPORT_ORDER,
    client_factory: Callable[[], OzonAPIClient] = OzonAPIClient,
    sleep_seconds: float = 0.0,
    report_name: str = "read_only_connectivity_gate_report.json",
) -> dict:
    """Probe only v1/seller/info and persist a stability report.

    Stable means one transport produced exactly attempts/attempts successful
    read-only responses. No write endpoint is called here.
    """
    original_transport = settings.ozon_api_transport
    package_dir.mkdir(parents=True, exist_ok=True)
    transport_reports = []
    selected_transport = None

    try:
        for transport in transport_order:
            settings.ozon_api_transport = transport
            attempt_reports = []
            for attempt_index in range(1, attempts + 1):
                client = client_factory()
                try:
                    result = await client.get_seller_info()
                except Exception as exc:  # noqa: BLE001 - report unexpected transport boundary failures.
                    result = {"error": type(exc).__name__, "details": str(exc)}

                success = _response_success(result)
                error_type = None
                error_summary = ""
                status = 200 if success else result.get("status_code")
                if not success:
                    error_type, error_summary = _classify_failure(result)

                attempt_reports.append({
                    "attempt": attempt_index,
                    "transport": transport,
                    "proxy_source": _proxy_source(),
                    "proxy_configured": _proxy_configured(),
                    "endpoint": READ_ONLY_ENDPOINT,
                    "http_status": status,
                    "success": success,
                    "error_type": error_type,
                    "error_summary": error_summary,
                })
                if sleep_seconds and attempt_index < attempts:
                    await asyncio.sleep(sleep_seconds)

            success_count = sum(1 for item in attempt_reports if item["success"])
            failure_count = attempts - success_count
            transport_report = {
                "transport": transport,
                "attempt_count": attempts,
                "success_count": success_count,
                "failure_count": failure_count,
                "stable": success_count == attempts,
                "attempts": attempt_reports,
            }
            transport_reports.append(transport_report)
            if transport_report["stable"]:
                selected_transport = transport
                break
    finally:
        settings.ozon_api_transport = original_transport

    stable = bool(selected_transport)
    report = {
        "success": stable,
        "stable": stable,
        "run_id": run_id,
        "endpoint": READ_ONLY_ENDPOINT,
        "required_consecutive_successes": attempts,
        "selected_transport": selected_transport,
        "transport_order": list(transport_order),
        "transport_reports": transport_reports,
        "attempt_count": sum(item["attempt_count"] for item in transport_reports),
        "success_count": sum(item["success_count"] for item in transport_reports),
        "failure_count": sum(item["failure_count"] for item in transport_reports),
        "api_key_in_command_line": False,
        "secret_leak_detected": False,
        "checked_at": _utc_now(),
        **SAFETY_FLAGS,
    }
    secrets = {settings.ozon_api_key, settings.ozon_client_id}
    report["secret_leak_detected"] = _contains_secret(report, secrets)
    if not stable:
        report["blocker"] = "read_only_transport_unstable"
        report["message"] = "Read-only Ozon Seller API connectivity did not reach the required 5/5 stability gate."

    report_path = package_dir / report_name
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
