# -*- coding: utf-8 -*-
"""Tests for the pure in-memory product queue view model."""
from __future__ import annotations

from app.services.product_queue_view_model import build_product_queue_view_model_v1


def test_empty_input_returns_stable_read_only_contract():
    view_model = build_product_queue_view_model_v1()

    assert view_model["version"] == "product_queue_view_model_v1"
    assert view_model["read_only"] is True
    assert view_model["execution_allowed"] is False
    assert view_model["ozon_write_allowed"] is False
    assert view_model["db_write_allowed"] is False
    assert "publish_to_ozon" in view_model["forbidden_actions"]
    assert "update_stock" in view_model["forbidden_actions"]
    assert "update_price" in view_model["forbidden_actions"]
    assert view_model["summary"] == {
        "total": 0,
        "blocked": 0,
        "can_continue": 0,
        "needs_review": 0,
        "needs_authorization": 0,
    }
    assert view_model["items"] == []


def test_safety_flags_are_locked_even_when_input_requests_write_access():
    view_model = build_product_queue_view_model_v1(
        safety_flags={
            "read_only": False,
            "execution_allowed": True,
            "ozon_write_allowed": True,
            "db_write_allowed": True,
        }
    )

    assert view_model["read_only"] is True
    assert view_model["execution_allowed"] is False
    assert view_model["ozon_write_allowed"] is False
    assert view_model["db_write_allowed"] is False
    assert view_model["safety_flags"]["read_only"] is True
    assert view_model["safety_flags"]["execution_allowed"] is False
    assert view_model["safety_flags"]["ozon_write_allowed"] is False
    assert view_model["safety_flags"]["db_write_allowed"] is False


def test_queue_summary_aggregates_operational_buckets():
    view_model = build_product_queue_view_model_v1(
        candidate_items=[
            {
                "product_id": 1,
                "display_title": "Ready item",
                "collector_quality_score": 95,
                "preflight_status": "ready",
                "ozon_card_status": "ready",
                "image_status": "ready",
                "price_status": "ready",
                "attribute_status": "ready",
                "authorization_status": "authorized",
            },
            {
                "product_id": 2,
                "display_title": "Blocked item",
                "blockers": ["missing_price"],
                "authorization_status": "authorized",
            },
            {
                "product_id": 3,
                "display_title": "Review item",
                "preflight_status": "needs_review",
                "authorization_status": "authorized",
            },
            {
                "product_id": 4,
                "display_title": "Auth item",
                "authorization_status": "needs_authorization",
            },
        ]
    )

    assert view_model["summary"] == {
        "total": 4,
        "blocked": 1,
        "can_continue": 1,
        "needs_review": 1,
        "needs_authorization": 1,
    }


def test_items_include_required_actions_and_forbidden_write_actions():
    view_model = build_product_queue_view_model_v1(candidate_items=[{"product_id": 38, "title": "Lamp"}])

    item = view_model["items"][0]
    assert item["product_id"] == 38
    assert item["display_title"] == "Lamp"
    assert item["stage"] == "collector_review"
    assert item["blocker_count"] == 0
    assert "review_collector_view_model" in item["safe_actions"]
    assert "publish_to_ozon" in item["forbidden_actions"]
    assert "update_stock" in item["forbidden_actions"]
    assert "update_price" in item["forbidden_actions"]


def test_product_38_stock_only_fields_survive_view_model_normalization():
    view_model = build_product_queue_view_model_v1(
        candidate_items=[
            {
                "product_id": 38,
                "offer_id": "PLATFORM-38",
                "ozon_product_id": "5178756010",
                "sku": "4805980873",
                "display_title": "Product 38 / PLATFORM-38",
                "stage": "READY_FOR_STOCK_ONLY",
                "status": "READY_FOR_STOCK_ONLY",
                "blockers": ["warehouse_id missing; stock skipped in this round"],
                "readiness_note": "已到上架后库存前状态，仓库未设置，本轮跳过库存",
            }
        ]
    )

    item = view_model["items"][0]
    assert item["product_id"] == 38
    assert item["offer_id"] == "PLATFORM-38"
    assert item["ozon_product_id"] == "5178756010"
    assert item["sku"] == "4805980873"
    assert item["stage"] == "READY_FOR_STOCK_ONLY"
    assert item["status"] == "READY_FOR_STOCK_ONLY"
    assert item["readiness_note"] == "已到上架后库存前状态，仓库未设置，本轮跳过库存"
    assert item["read_only"] is True
    assert item["execution_allowed"] is False

def test_product_38_real_stock_publish_fields_survive_view_model_normalization():
    view_model = build_product_queue_view_model_v1(
        candidate_items=[
            {
                "product_id": 38,
                "offer_id": "PLATFORM-38",
                "warehouse_configured": False,
                "warehouse_id": None,
                "real_stock_publish_allowed": True,
            }
        ]
    )

    item = view_model["items"][0]
    assert item["warehouse_configured"] is False
    assert item["warehouse_id"] is None
    assert item["real_stock_publish_allowed"] is True
