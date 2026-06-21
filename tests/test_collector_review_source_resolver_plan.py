# -*- coding: utf-8 -*-
"""Tests for the pure collector review source resolver plan."""
from __future__ import annotations

from pathlib import Path

from app.services.collector_review_source_contract import (
    build_collector_review_latest_source_contract,
)
from app.services.collector_review_source_resolver_plan import (
    build_collector_review_source_resolver_plan,
)


def test_default_resolver_plan_is_read_only_and_planned_only():
    plan = build_collector_review_source_resolver_plan()

    assert plan["version"] == "collector_review_source_resolver_plan_v1"
    assert plan["read_only"] is True
    assert plan["execution_allowed"] is False
    assert plan["source_resolution_allowed"] is False
    assert plan["resolver_status"] == "PLANNED_ONLY"
    assert plan["next_allowed_step"] == "DEFINE_ALLOWLIST_ONLY"


def test_default_resolver_plan_disallows_real_source_reads():
    plan = build_collector_review_source_resolver_plan()

    for field in (
        "db_read_allowed",
        "artifact_read_allowed",
        "data_dir_read_allowed",
    ):
        assert plan[field] is False
        assert plan["safety_flags"][field] is False

    assert plan["safety_flags"]["read_only"] is True
    assert plan["safety_flags"]["execution_allowed"] is False
    assert plan["safety_flags"]["source_resolution_allowed"] is False


def test_default_resolver_plan_lists_forbidden_sources():
    plan = build_collector_review_source_resolver_plan()

    for forbidden_source in (
        "data/operator_acceptance",
        "data/product_38_ozon_assets",
        ".env",
        "cookies",
        "tokens",
        "browser profile",
        "localStorage",
        "chrome_cdp_profile",
    ):
        assert forbidden_source in plan["forbidden_sources"]


def test_default_resolver_plan_has_planned_source_kinds_but_no_active_allowlist():
    plan = build_collector_review_source_resolver_plan()

    assert plan["allowed_source_kinds"] == []
    assert plan["planned_source_kinds"] == [
        "in_memory_preview",
        "explicit_allowlisted_readonly_artifact",
    ]


def test_default_resolver_plan_documents_safety_notes():
    plan = build_collector_review_source_resolver_plan()

    assert "\u5f53\u524d\u4e0d\u8bfb\u53d6\u771f\u5b9e DB" in plan["safety_notes"]
    assert "\u5f53\u524d\u4e0d\u8bfb\u53d6 data \u76ee\u5f55" in plan["safety_notes"]
    assert "\u5f53\u524d\u4e0d\u89e6\u53d1\u91c7\u96c6" in plan["safety_notes"]
    assert "\u5f53\u524d\u4e0d\u8fdb\u5165 pipeline" in plan["safety_notes"]
    assert "\u5f53\u524d\u4e0d\u8c03\u7528 provider/OCR/vision/image generation" in plan["safety_notes"]
    assert "\u5f53\u524d\u4e0d\u8c03\u7528 Ozon API" in plan["safety_notes"]


def test_resolver_plan_copies_contract_without_unlocking_resolution():
    contract = build_collector_review_latest_source_contract(
        requested_product_id="preview",
        metadata={"note": "source-not-connected"},
    )

    plan = build_collector_review_source_resolver_plan(contract=contract)
    contract["metadata"]["note"] = "mutated"

    assert plan["source_contract"]["requested_product_id"] == "preview"
    assert plan["source_contract"]["metadata"] == {"note": "source-not-connected"}
    assert plan["source_resolution_allowed"] is False
    assert plan["db_read_allowed"] is False
    assert plan["artifact_read_allowed"] is False
    assert plan["data_dir_read_allowed"] is False


def test_resolver_plan_does_not_create_files_or_require_real_paths(tmp_path):
    probe_path = tmp_path / "resolver-plan-should-not-exist.json"

    plan = build_collector_review_source_resolver_plan(
        contract={"planned_path": str(probe_path)},
    )

    assert plan["source_contract"]["planned_path"] == str(probe_path)
    assert not probe_path.exists()
    assert list(Path(tmp_path).iterdir()) == []
