# -*- coding: utf-8 -*-
"""Pure in-memory plan for the collector review latest-source resolver."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

VERSION = "collector_review_source_resolver_plan_v1"
RESOLVER_STATUS_PLANNED_ONLY = "PLANNED_ONLY"
NEXT_ALLOWED_STEP_DEFINE_ALLOWLIST_ONLY = "DEFINE_ALLOWLIST_ONLY"

FORBIDDEN_SOURCES = [
    "data/operator_acceptance",
    "data/product_38_ozon_assets",
    ".env",
    "cookies",
    "tokens",
    "browser profile",
    "localStorage",
    "chrome_cdp_profile",
]

PLANNED_SOURCE_KINDS = [
    "in_memory_preview",
    "explicit_allowlisted_readonly_artifact",
]

SAFETY_NOTES = [
    "\u5f53\u524d\u4e0d\u8bfb\u53d6\u771f\u5b9e DB",
    "\u5f53\u524d\u4e0d\u8bfb\u53d6 data \u76ee\u5f55",
    "\u5f53\u524d\u4e0d\u89e6\u53d1\u91c7\u96c6",
    "\u5f53\u524d\u4e0d\u8fdb\u5165 pipeline",
    "\u5f53\u524d\u4e0d\u8c03\u7528 provider/OCR/vision/image generation",
    "\u5f53\u524d\u4e0d\u8c03\u7528 Ozon API",
]


def build_collector_review_source_resolver_plan(
    contract: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a read-only plan for a future latest-source resolver."""
    return {
        "version": VERSION,
        "read_only": True,
        "execution_allowed": False,
        "source_resolution_allowed": False,
        "db_read_allowed": False,
        "artifact_read_allowed": False,
        "data_dir_read_allowed": False,
        "resolver_status": RESOLVER_STATUS_PLANNED_ONLY,
        "next_allowed_step": NEXT_ALLOWED_STEP_DEFINE_ALLOWLIST_ONLY,
        "allowed_source_kinds": [],
        "planned_source_kinds": list(PLANNED_SOURCE_KINDS),
        "forbidden_sources": list(FORBIDDEN_SOURCES),
        "safety_notes": list(SAFETY_NOTES),
        "source_contract": deepcopy(contract or {}),
        "safety_flags": {
            "read_only": True,
            "execution_allowed": False,
            "source_resolution_allowed": False,
            "db_read_allowed": False,
            "artifact_read_allowed": False,
            "data_dir_read_allowed": False,
        },
    }
