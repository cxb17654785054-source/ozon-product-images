# -*- coding: utf-8 -*-
"""Pure in-memory allowlist contract for collector review latest-source reads."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

ALLOWLIST_VERSION = "collector_review_source_allowlist_contract_v1"
DRY_RUN_DECISION_VERSION = "collector_review_source_resolver_dry_run_decision_v1"
ALLOWLIST_STATUS_DEFINED_BUT_NOT_ENABLED = "DEFINED_BUT_NOT_ENABLED"
DRY_RUN_DECISION_BLOCKED = "BLOCKED_WAITING_FOR_ALLOWLIST_ENABLEMENT"
DRY_RUN_REASON = "source allowlist is defined but not enabled"
DRY_RUN_NEXT_STEP = "enable explicit readonly source allowlist before resolving latest source"

FORBIDDEN_SOURCES = [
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
]

PLANNED_SOURCE_KINDS = [
    "in_memory_preview",
    "explicit_allowlisted_readonly_artifact",
]


def build_collector_review_source_allowlist_contract(
    *,
    allowed_source_kinds: list[str] | None = None,
    allowed_paths: list[str] | None = None,
    allowed_tables: list[str] | None = None,
) -> dict[str, Any]:
    """Build a read-only allowlist contract without enabling source reads."""
    return {
        "version": ALLOWLIST_VERSION,
        "read_only": True,
        "execution_allowed": False,
        "source_read_allowed": False,
        "db_read_allowed": False,
        "artifact_read_allowed": False,
        "data_dir_read_allowed": False,
        "allowlist_status": ALLOWLIST_STATUS_DEFINED_BUT_NOT_ENABLED,
        "allowed_source_kinds": list(allowed_source_kinds or []),
        "planned_source_kinds": list(PLANNED_SOURCE_KINDS),
        "allowed_paths": list(allowed_paths or []),
        "allowed_tables": list(allowed_tables or []),
        "forbidden_sources": list(FORBIDDEN_SOURCES),
        "safety_flags": {
            "read_only": True,
            "execution_allowed": False,
            "source_read_allowed": False,
            "db_read_allowed": False,
            "artifact_read_allowed": False,
            "data_dir_read_allowed": False,
        },
    }


def build_collector_review_source_resolver_dry_run_decision(
    allowlist_contract: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Describe the resolver decision without resolving or reading sources."""
    contract = allowlist_contract or build_collector_review_source_allowlist_contract()
    return {
        "version": DRY_RUN_DECISION_VERSION,
        "read_only": True,
        "execution_allowed": False,
        "source_resolution_allowed": False,
        "decision": DRY_RUN_DECISION_BLOCKED,
        "reason": DRY_RUN_REASON,
        "would_read_sources": [],
        "would_write": False,
        "next_step": DRY_RUN_NEXT_STEP,
        "allowlist_contract": deepcopy(contract),
        "safety_flags": {
            "read_only": True,
            "execution_allowed": False,
            "source_resolution_allowed": False,
            "would_write": False,
        },
    }
