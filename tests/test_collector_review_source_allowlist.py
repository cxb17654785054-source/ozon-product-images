# -*- coding: utf-8 -*-
"""Tests for the pure collector review source allowlist contract."""
from __future__ import annotations

from pathlib import Path
import sys

from app.services.collector_review_source_allowlist import (
    build_collector_review_source_allowlist_contract,
    build_collector_review_source_resolver_dry_run_decision,
)


def test_default_allowlist_contract_is_read_only_and_disabled():
    contract = build_collector_review_source_allowlist_contract()

    assert contract["version"] == "collector_review_source_allowlist_contract_v1"
    assert contract["read_only"] is True
    assert contract["execution_allowed"] is False
    assert contract["source_read_allowed"] is False
    assert contract["allowlist_status"] == "DEFINED_BUT_NOT_ENABLED"


def test_default_allowlist_contract_disallows_real_source_reads():
    contract = build_collector_review_source_allowlist_contract()

    for field in (
        "db_read_allowed",
        "artifact_read_allowed",
        "data_dir_read_allowed",
    ):
        assert contract[field] is False
        assert contract["safety_flags"][field] is False

    assert contract["safety_flags"]["read_only"] is True
    assert contract["safety_flags"]["execution_allowed"] is False
    assert contract["safety_flags"]["source_read_allowed"] is False


def test_default_allowlist_contract_has_empty_active_allowlists():
    contract = build_collector_review_source_allowlist_contract()

    assert contract["allowed_source_kinds"] == []
    assert contract["planned_source_kinds"] == [
        "in_memory_preview",
        "explicit_allowlisted_readonly_artifact",
    ]
    assert contract["allowed_paths"] == []
    assert contract["allowed_tables"] == []


def test_default_allowlist_contract_lists_forbidden_sources():
    contract = build_collector_review_source_allowlist_contract()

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
        assert forbidden_source in contract["forbidden_sources"]


def test_dry_run_decision_blocks_until_allowlist_enablement():
    decision = build_collector_review_source_resolver_dry_run_decision()

    assert decision["version"] == "collector_review_source_resolver_dry_run_decision_v1"
    assert decision["read_only"] is True
    assert decision["execution_allowed"] is False
    assert decision["source_resolution_allowed"] is False
    assert decision["decision"] == "BLOCKED_WAITING_FOR_ALLOWLIST_ENABLEMENT"
    assert decision["reason"] == "source allowlist is defined but not enabled"
    assert decision["would_read_sources"] == []
    assert decision["would_write"] is False
    assert decision["next_step"] == (
        "enable explicit readonly source allowlist before resolving latest source"
    )


def test_dry_run_decision_copies_allowlist_without_unlocking_resolution():
    allowlist_contract = build_collector_review_source_allowlist_contract()

    decision = build_collector_review_source_resolver_dry_run_decision(
        allowlist_contract=allowlist_contract,
    )
    allowlist_contract["allowed_source_kinds"].append("mutated")

    assert decision["allowlist_contract"]["allowed_source_kinds"] == []
    assert decision["source_resolution_allowed"] is False
    assert decision["would_read_sources"] == []
    assert decision["would_write"] is False


def test_allowlist_and_dry_run_do_not_create_files_or_require_real_paths(tmp_path):
    probe_path = tmp_path / "allowlist-should-not-exist.json"

    contract = build_collector_review_source_allowlist_contract(
        allowed_paths=[str(probe_path)],
    )
    decision = build_collector_review_source_resolver_dry_run_decision(contract)

    assert contract["allowed_paths"] == [str(probe_path)]
    assert decision["would_read_sources"] == []
    assert not probe_path.exists()
    assert list(Path(tmp_path).iterdir()) == []


def test_allowlist_module_import_avoids_runtime_side_effect_modules():
    for module_name in (
        "sqlalchemy",
        "app.database",
        "app.routers.collection",
        "app.services.collection_image_evidence",
    ):
        assert module_name not in sys.modules
