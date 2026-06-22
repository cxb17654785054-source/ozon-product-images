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
    assert item["readiness_note"] == "已到上架后库存前状态，仓库未设置，本轮跳过库存"
    assert item["read_only"] is True
    assert item["execution_allowed"] is False
