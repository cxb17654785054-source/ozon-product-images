# -*- coding: utf-8 -*-
"""Tests for the pure in-memory candidate queue view adapter."""
from __future__ import annotations

from app.services.candidate_queue_view_adapter import (
    build_candidate_queue_view_item_v1,
    normalize_candidate_queue_items_v1,
)
from app.services.product_queue_view_model import build_product_queue_view_model_v1


FORBIDDEN_WRITES = {"publish_to_ozon", "update_stock", "update_price"}
EXECUTABLE_WORDS = {"execute", "publish", "update_stock", "update_price"}
SAFE_READ_ACTIONS = {
    "open_detail",
    "open_collector_review",
    "open_blockers",
    "open_authorization",
}


def test_none_input_returns_stable_read_only_item():
    item = build_candidate_queue_view_item_v1(None)

    assert item["product_id"] is None
    assert item["display_title"] == "Untitled product"
    assert item["stage"] == "authorization_required"
    assert item["read_only"] is True
    assert item["execution_allowed"] is False
    assert item["ozon_write_allowed"] is False
    assert item["db_write_allowed"] is False
    assert item["blocker_count"] == 0
    assert item["blockers"] == []


def test_display_title_uses_title_ru_title_name_product_title_fallbacks():
    assert build_candidate_queue_view_item_v1({"title_ru": "RU"})["display_title"] == "RU"
    assert build_candidate_queue_view_item_v1({"title": "Title"})["display_title"] == "Title"
    assert build_candidate_queue_view_item_v1({"name": "Name"})["display_title"] == "Name"
    assert build_candidate_queue_view_item_v1({"product_title": "Product"})["display_title"] == "Product"
    assert build_candidate_queue_view_item_v1({})["display_title"] == "Untitled product"


def test_blockers_mark_item_as_blocked_and_drive_next_action():
    item = build_candidate_queue_view_item_v1(
        {
            "product_id": 38,
            "blockers": [{"code": "missing_price", "next_action": "open_blockers"}],
            "authorization_status": "authorized",
        }
    )

    assert item["stage"] == "blocked"
    assert item["preflight_status"] == "blocked"
    assert item["blocker_count"] == 1
    assert item["next_action"] == "open_blockers"


def test_authorization_gate_marks_authorization_required():
    item = build_candidate_queue_view_item_v1(
        {
            "product_id": 39,
            "authorization_gate": {"required": True},
        }
    )

    assert item["authorization_status"] == "REQUIRED"
    assert item["stage"] == "authorization_required"
    assert item["next_action"] == "request_authorization"


def test_forbidden_actions_always_include_publish_stock_and_price_writes():
    item = build_candidate_queue_view_item_v1({"authorization_status": "authorized"})

    assert FORBIDDEN_WRITES.issubset(set(item["forbidden_actions"]))


def test_safe_actions_are_read_only_and_do_not_include_executable_actions():
    item = build_candidate_queue_view_item_v1({"authorization_status": "authorized"})

    assert set(item["safe_actions"]) == SAFE_READ_ACTIONS
    for action in item["safe_actions"]:
        assert action not in EXECUTABLE_WORDS
        assert not action.startswith("execute")
        assert "publish" not in action
        assert "update_stock" not in action
        assert "update_price" not in action


def test_normalize_candidate_queue_items_empty_list_returns_empty_list():
    assert normalize_candidate_queue_items_v1([]) == []
    assert normalize_candidate_queue_items_v1(None) == []


def test_product_queue_view_model_consumes_adapter_items_and_aggregates_summary():
    items = normalize_candidate_queue_items_v1(
        [
            {
                "product_id": 1,
                "title": "Ready",
                "readiness": "ready",
                "image_status": "ready",
                "ozon_card_status": "ready",
                "price_status": "ready",
                "attribute_status": "ready",
                "authorization_status": "authorized",
            },
            {
                "product_id": 2,
                "title": "Blocked",
                "blockers": ["missing_required_attribute"],
                "authorization_status": "authorized",
            },
            {
                "product_id": 3,
                "title": "Auth",
                "approval_gate": {"approval_required": True},
            },
        ]
    )

    view_model = build_product_queue_view_model_v1(candidate_items=items)

    assert view_model["summary"] == {
        "total": 3,
        "blocked": 1,
        "can_continue": 1,
        "needs_review": 0,
        "needs_authorization": 1,
    }
    assert view_model["items"][1]["blockers"] == ["missing_required_attribute"]
    assert view_model["items"][0]["read_only"] is True
    assert view_model["items"][0]["execution_allowed"] is False
