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
