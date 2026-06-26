# -*- coding: utf-8 -*-
"""Endpoint contract tests for the read-only product queue view model preview."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers.listing_preflight import router


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_product_queue_view_model_endpoint_returns_read_only_contract():
    response = _client().get("/api/listing-preflight/candidate-queue/view-model/latest")

    assert response.status_code == 200
    data = response.json()
    assert data["version"] == "product_queue_view_model_v1"
    assert data["read_only"] is True
    assert data["execution_allowed"] is False
    assert data["ozon_write_allowed"] is False
    assert data["db_write_allowed"] is False
    assert data["safety_flags"]["read_only"] is True
    assert data["safety_flags"]["execution_allowed"] is False
    assert data["safety_flags"]["ozon_write_allowed"] is False
    assert data["safety_flags"]["db_write_allowed"] is False


def test_product_queue_view_model_endpoint_exposes_forbidden_write_actions():
    response = _client().get("/api/listing-preflight/candidate-queue/view-model/latest")

    assert response.status_code == 200
    forbidden_actions = response.json()["forbidden_actions"]
    assert "publish_to_ozon" in forbidden_actions
    assert "update_stock" in forbidden_actions
    assert "update_price" in forbidden_actions


def test_product_queue_view_model_endpoint_exposes_product_38_stock_only_anchor():
    response = _client().get("/api/listing-preflight/candidate-queue/view-model/latest")

    assert response.status_code == 200
    data = response.json()
    assert data["summary"]["total"] == 1
    item = data["items"][0]
    assert item["product_id"] == 38
    assert item["offer_id"] == "PLATFORM-38"
    assert item["ozon_product_id"] == "5178756010"
    assert item["sku"] == "4805980873"
    assert item["status"] == "READY_FOR_STOCK_ONLY"
    assert item["real_stock_publish_allowed"] is True
    assert "stock=1" in item["readiness_note"]
    assert item["read_only"] is True
    assert item["execution_allowed"] is False


def test_product_38_stock_publish_endpoint_executes_single_guarded_action(monkeypatch):
    """P3.1: Product 38 stock publish now blocked by authorization gate.

    This test was updated to reflect P3.1 authorization guard integration.
    The endpoint is now BLOCKED because Product 38 authorization_status=BLOCKED.
    """
    calls = []

    async def fake_execute_product_38_min_stock_v2(*, warehouse_id, execute):
        calls.append({"warehouse_id": warehouse_id, "execute": execute})
        return {
            "ozon_write_performed": True,
            "ozon_response": {"result": [{"product_id": 5178756010, "errors": []}]},
            "safety": {
                "only_product_38": True,
                "only_offer_id_platform_38": True,
                "only_stock_1": True,
                "product_create_performed": False,
                "image_import_performed": False,
                "price_update_performed": False,
                "batch_performed": False,
            },
        }

    monkeypatch.setattr(
        "app.routers.listing_preflight.execute_product_38_min_stock_v2",
        fake_execute_product_38_min_stock_v2,
    )

    response = _client().post(
        "/api/listing-preflight/product-38/execute-stock-publish",
        json={"product_id": 38, "offer_id": "PLATFORM-38", "warehouse_id": 123456},
    )

    # P3.1: Now expects 409 because authorization gate is BLOCKED
    assert response.status_code == 409
    data = response.json()
    assert data["detail"]["code"] == "ozon_write_not_authorized"
    assert "REAL_WRITE_AUTHORIZATION_REQUIRED" in data["detail"]["blockers"]
    assert "STOCK_OR_WAREHOUSE_NOT_READY" in data["detail"]["blockers"]
    assert data["detail"]["ozon_api_called"] is False
    # No calls to execute function because authorization blocked
    assert calls == []


def test_product_38_stock_publish_endpoint_can_execute_with_authorization(monkeypatch):
    """P3.1: Product 38 stock publish can execute if authorization is provided.

    This is a future-state test showing what happens when Product 38
    authorization_status becomes READY (all blockers resolved).
    """
    calls = []

    async def fake_execute_product_38_min_stock_v2(*, warehouse_id, execute):
        calls.append({"warehouse_id": warehouse_id, "execute": execute})
        return {
            "ozon_write_performed": True,
            "ozon_response": {"result": [{"product_id": 5178756010, "errors": []}]},
            "safety": {
                "only_product_38": True,
                "only_offer_id_platform_38": True,
                "only_stock_1": True,
                "product_create_performed": False,
                "image_import_performed": False,
                "price_update_performed": False,
                "batch_performed": False,
            },
        }

    monkeypatch.setattr(
        "app.routers.listing_preflight.execute_product_38_min_stock_v2",
        fake_execute_product_38_min_stock_v2,
    )

    # Mock the authorization guard to allow write
    def mock_assert_authorized(**kwargs):
        return {
            "authorized": True,
            "action": kwargs.get("action"),
            "product_id": kwargs.get("product_id"),
            "blockers": [],
        }

    monkeypatch.setattr(
        "app.routers.listing_preflight.assert_ozon_write_authorized",
        mock_assert_authorized,
    )

    response = _client().post(
        "/api/listing-preflight/product-38/execute-stock-publish",
        json={"product_id": 38, "offer_id": "PLATFORM-38", "warehouse_id": 123456},
    )

    # With READY authorization gate, should succeed
    assert response.status_code == 200
    data = response.json()
    assert calls == [{"warehouse_id": 123456, "execute": True}]
    assert data["version"] == "product_38_real_stock_publish_result_v1"
    assert data["execution_mode"] == "real_ozon_stock_publish"
    assert data["status"] == "SUCCESS"
    assert data["warehouse_id"] == 123456
    assert data["stock"] == 1
    assert data["ozon_api_called"] is True
    assert data["price_changed"] is False
    assert data["product_recreated"] is False
    assert data["images_reimported"] is False
    assert data["batch_performed"] is False


def test_product_38_stock_publish_endpoint_rejects_other_products(monkeypatch):
    calls = []

    async def fake_execute_product_38_min_stock_v2(*, warehouse_id, execute):
        calls.append({"warehouse_id": warehouse_id, "execute": execute})
        return {}

    monkeypatch.setattr(
        "app.routers.listing_preflight.execute_product_38_min_stock_v2",
        fake_execute_product_38_min_stock_v2,
    )

    response = _client().post(
        "/api/listing-preflight/product-38/execute-stock-publish",
        json={"product_id": 39, "offer_id": "PLATFORM-38", "warehouse_id": 123456},
    )

    assert response.status_code == 403
    assert calls == []


def test_product_38_stock_publish_endpoint_rejects_wrong_offer_id(monkeypatch):
    calls = []

    async def fake_execute_product_38_min_stock_v2(*, warehouse_id, execute):
        calls.append({"warehouse_id": warehouse_id, "execute": execute})
        return {}

    monkeypatch.setattr(
        "app.routers.listing_preflight.execute_product_38_min_stock_v2",
        fake_execute_product_38_min_stock_v2,
    )

    response = _client().post(
        "/api/listing-preflight/product-38/execute-stock-publish",
        json={"product_id": 38, "offer_id": "PLATFORM-39", "warehouse_id": 123456},
    )

    assert response.status_code == 403
    assert calls == []


def test_product_38_stock_publish_endpoint_rejects_invalid_warehouse_id():
    response = _client().post(
        "/api/listing-preflight/product-38/execute-stock-publish",
        json={"product_id": 38, "offer_id": "PLATFORM-38", "warehouse_id": 0},
    )

    assert response.status_code == 422
