# -*- coding: utf-8 -*-
"""Endpoint contract tests for the read-only collector review view model preview."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers.collection import router


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_collector_review_view_model_endpoint_returns_read_only_contract():
    response = _client().get("/api/collection/collector-review/view-model/preview")

    assert response.status_code == 200
    data = response.json()
    assert data["version"] == "collector_review_view_model_v1"
    assert data["read_only"] is True
    assert data["execution_allowed"] is False
    assert data["ozon_write_allowed"] is False
    assert data["db_write_allowed"] is False
    assert data["safety_flags"]["read_only"] is True
    assert data["safety_flags"]["execution_allowed"] is False
    assert data["safety_flags"]["ozon_write_allowed"] is False
    assert data["safety_flags"]["db_write_allowed"] is False
    assert data["pipeline_entry_allowed"] is False


def test_collector_review_view_model_endpoint_exposes_preview_blockers():
    response = _client().get("/api/collection/collector-review/view-model/preview")

    assert response.status_code == 200
    data = response.json()
    assert data["product_id"] == "preview"
    assert data["missing_fields"]
    assert data["blockers"]
    assert data["next_action"] == "resolve_blockers"
    assert data["quality_status"] == "blocked"


def test_collector_review_view_model_endpoint_does_not_expose_execute_actions():
    response = _client().get("/api/collection/collector-review/view-model/preview")

    assert response.status_code == 200
    payload = response.text.lower()
    for forbidden in (
        "publish_to_ozon",
        "update_stock",
        "update_price",
        "import",
        "reimport",
        "execute",
    ):
        assert forbidden not in payload


def test_endpoint_response_contains_latest_source_contract():
    response = _client().get("/api/collection/collector-review/view-model/preview")

    assert response.status_code == 200
    data = response.json()
    assert "latest_source_contract" in data
    source_contract = data["latest_source_contract"]
    assert source_contract["version"] == "collector_review_latest_source_contract_v1"


def test_endpoint_latest_source_contract_has_no_source_available_status():
    response = _client().get("/api/collection/collector-review/view-model/preview")

    assert response.status_code == 200
    data = response.json()
    source_contract = data["latest_source_contract"]
    assert source_contract["source_status"] == "NO_SOURCE_AVAILABLE"
    assert source_contract["fallback_mode"] == "PREVIEW_ONLY_OR_EMPTY"


def test_endpoint_latest_source_contract_disallows_reads():
    response = _client().get("/api/collection/collector-review/view-model/preview")

    assert response.status_code == 200
    data = response.json()
    source_contract = data["latest_source_contract"]
    assert source_contract["db_read_allowed"] is False
    assert source_contract["artifact_read_allowed"] is False
    assert source_contract["data_dir_read_allowed"] is False
    assert source_contract["execution_allowed"] is False
    assert source_contract["pipeline_entry_allowed"] is False
    assert source_contract["provider_calls_allowed"] is False


def test_endpoint_response_contains_source_resolver_plan():
    response = _client().get("/api/collection/collector-review/view-model/preview")

    assert response.status_code == 200
    data = response.json()
    assert "source_resolver_plan" in data
    resolver_plan = data["source_resolver_plan"]
    assert resolver_plan["version"] == "collector_review_source_resolver_plan_v1"
    assert resolver_plan["resolver_status"] == "PLANNED_ONLY"
    assert resolver_plan["read_only"] is True
    assert resolver_plan["execution_allowed"] is False
    assert resolver_plan["source_resolution_allowed"] is False
    assert resolver_plan["db_read_allowed"] is False
    assert resolver_plan["artifact_read_allowed"] is False
    assert resolver_plan["data_dir_read_allowed"] is False


def test_endpoint_source_resolver_plan_lists_forbidden_sources():
    response = _client().get("/api/collection/collector-review/view-model/preview")

    assert response.status_code == 200
    data = response.json()
    forbidden_sources = set(data["source_resolver_plan"]["forbidden_sources"])
    assert "data/operator_acceptance" in forbidden_sources
    assert "data/product_38_ozon_assets" in forbidden_sources
    assert ".env" in forbidden_sources
    assert "cookies" in forbidden_sources
    assert "tokens" in forbidden_sources
    assert "browser profile" in forbidden_sources
    assert "localStorage" in forbidden_sources
    assert "chrome_cdp_profile" in forbidden_sources


def test_endpoint_response_contains_source_allowlist_contract():
    response = _client().get("/api/collection/collector-review/view-model/preview")

    assert response.status_code == 200
    data = response.json()
    assert "source_allowlist_contract" in data
    allowlist_contract = data["source_allowlist_contract"]
    assert allowlist_contract["version"] == "collector_review_source_allowlist_contract_v1"
    assert allowlist_contract["read_only"] is True
    assert allowlist_contract["execution_allowed"] is False
    assert allowlist_contract["source_read_allowed"] is False
    assert allowlist_contract["db_read_allowed"] is False
    assert allowlist_contract["artifact_read_allowed"] is False
    assert allowlist_contract["data_dir_read_allowed"] is False
    assert allowlist_contract["allowlist_status"] == "DEFINED_BUT_NOT_ENABLED"
    assert allowlist_contract["allowed_source_kinds"] == []
    assert allowlist_contract["allowed_paths"] == []
    assert allowlist_contract["allowed_tables"] == []
    forbidden_sources = set(allowlist_contract["forbidden_sources"])
    for forbidden_source in (
        "data/operator_acceptance",
        "data/product_38_ozon_assets",
        ".env",
        "cookies",
        "tokens",
        "browser profile",
        "localStorage",
        "chrome_cdp_profile",
        "run_daily_ozon_workflow.py",
        "Ozon write APIs",
    ):
        assert forbidden_source in forbidden_sources


def test_endpoint_response_contains_source_resolver_dry_run_decision():
    response = _client().get("/api/collection/collector-review/view-model/preview")

    assert response.status_code == 200
    data = response.json()
    assert "source_resolver_dry_run_decision" in data
    decision = data["source_resolver_dry_run_decision"]
    assert decision["version"] == "collector_review_source_resolver_dry_run_decision_v1"
    assert decision["decision"] == "BLOCKED_WAITING_FOR_ALLOWLIST_ENABLEMENT"
    assert decision["source_resolution_allowed"] is False
    assert decision["would_read_sources"] == []
    assert decision["would_write"] is False
    assert decision["next_step"] == (
        "enable explicit readonly source allowlist before resolving latest source"
    )
    assert decision["allowlist_contract"] == data["source_allowlist_contract"]
