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


def test_view_model_contains_latest_source_contract():
    view_model = build_collector_review_view_model_v1(product_id=38)

    assert "latest_source_contract" in view_model
    source_contract = view_model["latest_source_contract"]
    assert source_contract["version"] == "collector_review_latest_source_contract_v1"
    assert source_contract["source_status"] == "NO_SOURCE_AVAILABLE"
    assert source_contract["fallback_mode"] == "PREVIEW_ONLY_OR_EMPTY"


def test_latest_source_contract_disallows_db_artifact_data_read():
    view_model = build_collector_review_view_model_v1(product_id=38)

    source_contract = view_model["latest_source_contract"]
    assert source_contract["db_read_allowed"] is False
    assert source_contract["artifact_read_allowed"] is False
    assert source_contract["data_dir_read_allowed"] is False
    assert source_contract["execution_allowed"] is False
    assert source_contract["pipeline_entry_allowed"] is False


def test_latest_source_contract_safety_flags_locked():
    view_model = build_collector_review_view_model_v1(product_id=38)

    safety_flags = view_model["latest_source_contract"]["safety_flags"]
    assert safety_flags["read_only"] is True
    assert safety_flags["execution_allowed"] is False
    assert safety_flags["db_read_allowed"] is False
    assert safety_flags["artifact_read_allowed"] is False
    assert safety_flags["data_dir_read_allowed"] is False


def test_view_model_contains_read_only_source_resolver_plan():
    view_model = build_collector_review_view_model_v1(product_id=38)

    assert "source_resolver_plan" in view_model
    resolver_plan = view_model["source_resolver_plan"]
    assert resolver_plan["version"] == "collector_review_source_resolver_plan_v1"
    assert resolver_plan["resolver_status"] == "PLANNED_ONLY"
    assert resolver_plan["read_only"] is True
    assert resolver_plan["execution_allowed"] is False
    assert resolver_plan["source_resolution_allowed"] is False
    assert resolver_plan["db_read_allowed"] is False
    assert resolver_plan["artifact_read_allowed"] is False
    assert resolver_plan["data_dir_read_allowed"] is False
    assert resolver_plan["source_contract"]["source_status"] == "NO_SOURCE_AVAILABLE"


def test_view_model_contains_source_allowlist_contract():
    view_model = build_collector_review_view_model_v1(product_id=38)

    assert "source_allowlist_contract" in view_model
    allowlist_contract = view_model["source_allowlist_contract"]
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
        assert forbidden_source in allowlist_contract["forbidden_sources"]


def test_view_model_contains_source_resolver_dry_run_decision():
    view_model = build_collector_review_view_model_v1(product_id=38)

    assert "source_resolver_dry_run_decision" in view_model
    decision = view_model["source_resolver_dry_run_decision"]
    assert decision["version"] == "collector_review_source_resolver_dry_run_decision_v1"
    assert decision["decision"] == "BLOCKED_WAITING_FOR_ALLOWLIST_ENABLEMENT"
    assert decision["source_resolution_allowed"] is False
    assert decision["would_read_sources"] == []
    assert decision["would_write"] is False
    assert decision["next_step"] == (
        "enable explicit readonly source allowlist before resolving latest source"
    )
    assert decision["allowlist_contract"] == view_model["source_allowlist_contract"]
