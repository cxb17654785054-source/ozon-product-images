# -*- coding: utf-8 -*-
"""Tests for the pure in-memory collector review view model."""
from __future__ import annotations

from app.services.collector_review_view_model import build_collector_review_view_model_v1


def test_empty_input_returns_stable_read_only_contract():
    view_model = build_collector_review_view_model_v1(product_id=None)

    assert view_model["version"] == "collector_review_view_model_v1"
    assert view_model["read_only"] is True
    assert view_model["execution_allowed"] is False
    assert view_model["ozon_write_allowed"] is False
    assert view_model["db_write_allowed"] is False
    assert view_model["product_id"] is None
    assert view_model["raw_fields"] == {}
    assert view_model["normalized_fields"] == {}
    assert view_model["source_evidence"] == []
    assert view_model["blockers"] == []
    assert view_model["pipeline_entry_allowed"] is False


def test_safety_fields_are_locked_for_complete_input():
    view_model = build_collector_review_view_model_v1(
        product_id=38,
        raw_collection={
            "title": "Lamp",
            "url_1688": "https://detail.1688.example/item",
            "price_cny": 12.5,
            "images": ["image-a.jpg"],
            "supplier": "supplier-a",
        },
        normalized_facts={
            "title_ru": "Лампа",
            "weight_g": 200,
            "length_cm": 10,
            "width_cm": 8,
            "height_cm": 12,
        },
    )

    assert view_model["read_only"] is True
    assert view_model["execution_allowed"] is False
    assert view_model["ozon_write_allowed"] is False
    assert view_model["db_write_allowed"] is False
    assert view_model["safety_flags"]["read_only"] is True
    assert view_model["safety_flags"]["execution_allowed"] is False
    assert view_model["safety_flags"]["ozon_write_allowed"] is False
    assert view_model["safety_flags"]["db_write_allowed"] is False
    assert view_model["quality_status"] == "ready_for_review"
    assert view_model["pipeline_entry_allowed"] is True


def test_missing_fields_enter_missing_fields():
    view_model = build_collector_review_view_model_v1(
        product_id="P-1",
        raw_collection={"title": "Lamp"},
        normalized_facts={"title_ru": "Лампа"},
    )

    assert "url_1688" in view_model["missing_fields"]
    assert "price_cny" in view_model["missing_fields"]
    assert "images" in view_model["missing_fields"]
    assert "supplier" in view_model["missing_fields"]
    assert "weight_g" in view_model["missing_fields"]
    assert view_model["quality_status"] == "missing_required_fields"
    assert view_model["next_action"] == "complete_missing_fields"


def test_blockers_override_quality_and_stop_pipeline_entry():
    view_model = build_collector_review_view_model_v1(
        product_id=38,
        raw_collection={
            "title": "Lamp",
            "url_1688": "https://detail.1688.example/item",
            "price_cny": 12.5,
            "images": ["image-a.jpg"],
            "supplier": "supplier-a",
        },
        normalized_facts={
            "title_ru": "Лампа",
            "weight_g": 200,
            "length_cm": 10,
            "width_cm": 8,
            "height_cm": 12,
        },
        blockers=["collection_source_untrusted"],
    )

    assert view_model["blockers"] == ["collection_source_untrusted"]
    assert view_model["quality_status"] == "blocked"
    assert view_model["pipeline_entry_allowed"] is False
    assert view_model["next_action"] == "resolve_blockers"
