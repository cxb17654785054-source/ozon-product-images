# -*- coding: utf-8 -*-
"""Tests for the pure collector review latest-source contract."""
from __future__ import annotations

from pathlib import Path

from app.services.collector_review_source_contract import (
    build_collector_review_latest_source_contract,
)


def test_default_contract_is_read_only_and_has_no_source():
    contract = build_collector_review_latest_source_contract()

    assert contract["version"] == "collector_review_latest_source_contract_v1"
    assert contract["read_only"] is True
    assert contract["execution_allowed"] is False
    assert contract["source_status"] == "NO_SOURCE_AVAILABLE"
    assert contract["fallback_mode"] == "PREVIEW_ONLY_OR_EMPTY"
    assert contract["reason"] == "latest source not connected yet"


def test_default_contract_disallows_db_artifact_data_pipeline_provider_and_ozon_writes():
    contract = build_collector_review_latest_source_contract()

    for field in (
        "db_read_allowed",
        "db_write_allowed",
        "artifact_read_allowed",
        "data_dir_read_allowed",
        "ozon_write_allowed",
        "pipeline_entry_allowed",
        "provider_calls_allowed",
    ):
        assert contract[field] is False
        assert contract["safety_flags"][field] is False

    assert contract["safety_flags"]["read_only"] is True
    assert contract["safety_flags"]["execution_allowed"] is False


def test_default_allowlists_are_empty_and_stable():
    contract = build_collector_review_latest_source_contract()

    assert contract["allowed_source_kinds"] == []
    assert contract["allowed_paths"] == []
    assert contract["allowed_tables"] == []
    assert contract["metadata"] == {}


def test_explicit_allowlists_are_copied_without_unlocking_reads_or_writes():
    source_kinds = ["preview_fixture"]
    paths = ["preview://collector-review"]
    tables = ["collected_products_preview"]
    metadata = {"note": "contract-only"}

    contract = build_collector_review_latest_source_contract(
        requested_product_id="preview",
        allowed_source_kinds=source_kinds,
        allowed_paths=paths,
        allowed_tables=tables,
        metadata=metadata,
    )

    source_kinds.append("mutated")
    paths.append("mutated")
    tables.append("mutated")
    metadata["note"] = "mutated"

    assert contract["requested_product_id"] == "preview"
    assert contract["allowed_source_kinds"] == ["preview_fixture"]
    assert contract["allowed_paths"] == ["preview://collector-review"]
    assert contract["allowed_tables"] == ["collected_products_preview"]
    assert contract["metadata"] == {"note": "contract-only"}
    assert contract["db_read_allowed"] is False
    assert contract["artifact_read_allowed"] is False
    assert contract["data_dir_read_allowed"] is False


def test_contract_does_not_create_files_or_depend_on_real_paths(tmp_path):
    probe_path = tmp_path / "should_not_exist.json"

    contract = build_collector_review_latest_source_contract(
        allowed_paths=[str(probe_path)],
    )

    assert contract["allowed_paths"] == [str(probe_path)]
    assert not probe_path.exists()
    assert list(Path(tmp_path).iterdir()) == []
