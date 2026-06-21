# -*- coding: utf-8 -*-
"""Pure in-memory source contract for collector review latest data."""
from __future__ import annotations

from typing import Any

VERSION = "collector_review_latest_source_contract_v1"
SOURCE_STATUS_NO_SOURCE_AVAILABLE = "NO_SOURCE_AVAILABLE"
FALLBACK_MODE_PREVIEW_ONLY_OR_EMPTY = "PREVIEW_ONLY_OR_EMPTY"
DEFAULT_REASON = "latest source not connected yet"


def build_collector_review_latest_source_contract(
    *,
    requested_product_id: int | str | None = None,
    allowed_source_kinds: list[str] | None = None,
    allowed_paths: list[str] | None = None,
    allowed_tables: list[str] | None = None,
    source_status: str | None = None,
    fallback_mode: str | None = None,
    reason: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a read-only contract describing the latest-source resolver state."""
    return {
        "version": VERSION,
        "read_only": True,
        "execution_allowed": False,
        "db_read_allowed": False,
        "db_write_allowed": False,
        "artifact_read_allowed": False,
        "data_dir_read_allowed": False,
        "ozon_write_allowed": False,
        "pipeline_entry_allowed": False,
        "provider_calls_allowed": False,
        "source_status": source_status or SOURCE_STATUS_NO_SOURCE_AVAILABLE,
        "fallback_mode": fallback_mode or FALLBACK_MODE_PREVIEW_ONLY_OR_EMPTY,
        "reason": reason or DEFAULT_REASON,
        "requested_product_id": requested_product_id,
        "allowed_source_kinds": list(allowed_source_kinds or []),
        "allowed_paths": list(allowed_paths or []),
        "allowed_tables": list(allowed_tables or []),
        "metadata": dict(metadata or {}),
        "safety_flags": {
            "read_only": True,
            "execution_allowed": False,
            "db_read_allowed": False,
            "db_write_allowed": False,
            "artifact_read_allowed": False,
            "data_dir_read_allowed": False,
            "ozon_write_allowed": False,
            "pipeline_entry_allowed": False,
            "provider_calls_allowed": False,
        },
    }
