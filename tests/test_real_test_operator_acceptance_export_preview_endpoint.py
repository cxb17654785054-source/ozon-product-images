# -*- coding: utf-8 -*-
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import listing_preflight
from app.routers.listing_preflight import router


ENDPOINT = "/api/listing-preflight/real-test/operator-acceptance/export-preview"


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_endpoint_returns_record_only_acceptance_export_preview():
    response = _client().get(ENDPOINT)

    assert response.status_code == 200
    payload = response.json()
    assert payload["version"] == "real_test_operator_acceptance_export_v1"
    assert payload["mode"] == "record_only"
    assert payload["read_only"] is True
    assert payload["execution_allowed"] is False
    assert payload["ozon_api_allowed"] is False
    assert payload["would_publish"] is False
    assert payload["would_import_images"] is False
    assert payload["would_update_price"] is False
    assert payload["would_update_stock"] is False
    assert payload["final_decision"]["real_test_authorization_allowed"] is False
    assert payload["final_decision"]["execution_allowed"] is False
    assert payload["final_decision"]["ozon_api_allowed"] is False


def test_endpoint_is_get_only_and_does_not_use_db_dependency(monkeypatch):
    def fail_get_db():
        raise AssertionError("DB dependency must not be used by preview endpoint")

    monkeypatch.setattr(listing_preflight, "get_db", fail_get_db)

    assert _client().get(ENDPOINT).status_code == 200
    assert _client().post(ENDPOINT).status_code == 405


def test_endpoint_manifest_is_would_create_only_and_does_not_write_export_files(tmp_path):
    before = set(tmp_path.iterdir())

    response = _client().get(ENDPOINT)

    assert response.status_code == 200
    payload = response.json()
    manifest = payload["export_manifest"]
    assert manifest["record_only"] is True
    assert manifest["files_would_be_created"]
    assert manifest["files_created"] == []
    assert set(tmp_path.iterdir()) == before
    manifest_text = str(manifest).replace("\\", "/")
    assert "data/operator_acceptance" not in manifest_text
    assert "data/product_38_ozon_assets" not in manifest_text


def test_endpoint_source_block_does_not_read_forbidden_data_or_write_state():
    source = Path(listing_preflight.__file__).read_text(encoding="utf-8")
    start = source.index("def _build_real_test_operator_acceptance_export_preview_job")
    end = source.index('@router.get("/candidate-queue/repair-plan/latest")')
    preview_block = source[start:end]

    forbidden_tokens = [
        "Path(",
        "open(",
        "read_text(",
        "write_text(",
        "mkdir(",
        "get_db",
        "Depends(",
        "OPERATOR_ACCEPTANCE",
        "data/operator_acceptance",
        "data/product_38_ozon_assets",
        "run_daily_ozon_workflow",
    ]
    for token in forbidden_tokens:
        assert token not in preview_block


def test_batch_real_test_policy_remains_forbidden_in_preview_response():
    response = _client().get(ENDPOINT)

    assert response.status_code == 200
    payload = response.json()
    batch_policy = payload["sections"]["batch_policy"]
    assert batch_policy["batch_real_test_allowed"] is False
    assert batch_policy["batch_real_test_status"] == "FORBIDDEN"
    assert payload["final_decision"].get("batch_real_test_allowed", False) is False
