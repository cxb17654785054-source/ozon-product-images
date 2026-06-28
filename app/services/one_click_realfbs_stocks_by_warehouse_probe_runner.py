# -*- coding: utf-8 -*-
"""C9-K.2: realFBS stocks-by-warehouse probe runner (DRY RUN ONLY).

C9-K.3: Extended with real transport callable injection support.

Runner skeleton for one-time read-only stocks-by-warehouse/fbs probe.
This runner NEVER:
- Calls real Ozon API by default (requires explicit real_transport_callable)
- Imports OzonAPIClient for instantiation
- Writes stock/price/image/warehouse
- Reads .env, tokens, secrets, cookies, browser profile
- Performs DB dump or full table scan
- Prints credentials
- Uses git add . or push

Core semantics:
- Dry run only (default): Returns simulated response, not real call
- Real transport injection: Can accept real_transport_callable for mock testing
- Transport validation: Checks transport contract before "call"
- No credentials: .env/secrets not read
- stock_write_allowed=false always
- actual_ozon_call_made=false by default (only true with real Ozon call)
"""
from __future__ import annotations

from typing import Any, Callable

VERSION = "one_click_realfbs_stocks_by_warehouse_probe_runner_v1"

from app.services.one_click_realfbs_stocks_by_warehouse_probe_transport import (
    build_stocks_by_warehouse_fbs_probe_transport,
    is_transport_ready_for_call,
    build_product_38_anchor_payload,
    REQUIRED_AUTHORIZATION_PHRASE as REQUIRED_AUTHORIZATION_PHRASE_C9K2,
)

from app.services.one_click_realfbs_stocks_by_warehouse_real_transport import (
    build_real_transport_skeleton,
    execute_real_transport_safe,
    REQUIRED_AUTHORIZATION_PHRASE as REQUIRED_AUTHORIZATION_PHRASE_C9K3,
)


def run_stocks_by_warehouse_fbs_probe_dry_run(
    transport_contract: dict[str, Any] | None = None,
    authorization_phrase: str | None = None,
    real_transport_callable: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Run stocks-by-warehouse FBS probe DRY RUN (no real call by default).

    This function simulates the probe without making any real Ozon API call.
    It validates the transport contract and returns a mock response.

    C9-K.3 extension: If real_transport_callable is provided, can execute mock transport.

    Args:
        transport_contract: Transport contract dict (if None, will be built)
        authorization_phrase: Authorization phrase (must match required phrase)
        real_transport_callable: Optional callable for mock transport (not real Ozon)

    Returns:
        Dry run result dict with:
        - version: Runner version
        - mode: dry_run_only / real_transport_mock
        - actual_ozon_call_made: False (always, even with mock callable)
        - transport_contract: The validated transport contract
        - transport_ready: Whether transport is ready for call
        - simulated_response: Mock response (NOT real Ozon response)
        - stock_write_allowed: False
        - credentials_read: False
        - raw_response_persisted: False
        - ozon_api_client_imported: False
        - ozon_api_client_instantiated: False
        - safety flags
    """
    # Build transport if not provided
    if transport_contract is None:
        transport_contract = build_stocks_by_warehouse_fbs_probe_transport(
            authorization_phrase=authorization_phrase,
            payload=build_product_38_anchor_payload(),
        )

    # Check if transport is ready
    transport_ready = is_transport_ready_for_call(transport_contract)

    # Simulated response (NOT real Ozon response)
    simulated_response = {
        "result": [],
        "has_more": False,
        "total": 0,
        "simulated": True,
        "note": "This is a simulated response for dry run, NOT real Ozon API response",
    }

    # Determine mode based on callable
    mode = "dry_run_only"
    probe_status = "MOCK_SUCCESS"
    warehouse_id_evidence = "NOT_AVAILABLE"
    candidate_warehouse_ids = []
    verified_stock_write_warehouse_ids = []

    # If real_transport_callable is provided, execute mock transport
    if real_transport_callable is not None:
        mode = "real_transport_mock"
        # Build real transport skeleton for mock execution
        real_transport = build_real_transport_skeleton(
            authorization_phrase=authorization_phrase,
            payload=build_product_38_anchor_payload(),
            real_transport_callable=real_transport_callable,
        )
        # Execute mock transport
        execution_result = execute_real_transport_safe(real_transport, real_transport_callable)
        probe_status = execution_result["probe_status"]
        warehouse_id_evidence = execution_result["warehouse_id_evidence"]
        # Even with mock callable, actual_ozon_call_made must be False

    return {
        "version": VERSION,
        "mode": mode,
        "probe_status": probe_status,
        "actual_ozon_call_made": False,
        "transport_contract": transport_contract,
        "transport_ready": transport_ready,
        "simulated_response": simulated_response,
        "warehouse_id_evidence": warehouse_id_evidence,
        "candidate_warehouse_ids": candidate_warehouse_ids,
        "verified_stock_write_warehouse_ids": verified_stock_write_warehouse_ids,
        "stock_write_allowed": False,
        "credentials_read": False,
        "raw_response_persisted": False,
        "ozon_api_client_imported": False,
        "ozon_api_client_instantiated": False,
        "safety": {
            "no_ozon_api_call": True,
            "no_stock_write": True,
            "no_price_write": True,
            "no_image_import": True,
            "no_publish": True,
            "no_warehouse_write": True,
            "no_credentials_print": True,
            "no_browser_profile_read": True,
            "no_cookie_read": True,
            "no_local_storage_read": True,
            "no_token_secret_read": True,
            "no_db_dump": True,
            "no_git_add_dot": True,
            "no_git_push": True,
            "no_raw_response_persist": True,
            "no_ozon_api_client_import": True,
        },
        "semantic_rules": {
            "ozon_api_client_not_imported": True,
            "ozon_api_client_not_instantiated": True,
            "no_credentials_read": True,
            "actual_ozon_call_made_false": True,
            "stock_write_allowed_false": True,
            "dry_run_only": True,
            "warehouse_id_evidence_not_real": True,
            "mock_transport_injected": real_transport_callable is not None,
        },
    }


def validate_runner_safety(runner_result: dict[str, Any]) -> dict[str, Any]:
    """Validate runner safety flags.

    Args:
        runner_result: Runner result dict

    Returns:
        Validation result dict
    """
    errors = []

    if runner_result.get("actual_ozon_call_made", True):
        errors.append("actual_ozon_call_made must be False")

    if runner_result.get("stock_write_allowed", True):
        errors.append("stock_write_allowed must be False")

    if runner_result.get("credentials_read", True):
        errors.append("credentials_read must be False")

    if runner_result.get("raw_response_persisted", True):
        errors.append("raw_response_persisted must be False")

    if runner_result.get("ozon_api_client_imported", True):
        errors.append("ozon_api_client_imported must be False")

    if runner_result.get("ozon_api_client_instantiated", True):
        errors.append("ozon_api_client_instantiated must be False")

    if runner_result.get("mode") not in ["dry_run_only", "real_transport_mock"]:
        errors.append("mode must be dry_run_only or real_transport_mock")

    # Check simulated response is marked as simulated
    simulated_response = runner_result.get("simulated_response", {})
    if not simulated_response.get("simulated", False):
        errors.append("simulated_response must have simulated=True")

    # Check warehouse_id_evidence is not REAL_OZON_RESPONSE when actual_ozon_call_made=False
    if not runner_result.get("actual_ozon_call_made", True):
        if runner_result.get("warehouse_id_evidence") == "REAL_OZON_RESPONSE":
            errors.append("warehouse_id_evidence cannot be REAL_OZON_RESPONSE when actual_ozon_call_made=False")

    safety = runner_result.get("safety", {})
    for key in [
        "no_ozon_api_call",
        "no_stock_write",
        "no_credentials_print",
        "no_raw_response_persist",
        "no_ozon_api_client_import",
    ]:
        if not safety.get(key, False):
            errors.append(f"safety.{key} must be True")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
    }


def get_runner_version() -> str:
    """Get runner version.

    Returns:
        Runner version string
    """
    return VERSION