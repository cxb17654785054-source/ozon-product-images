# -*- coding: utf-8 -*-
"""Family-scoped adapter for safe Ozon Seller table/template drafts."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

LP7_FAMILY_ID = "FM-004"
LP7_FAMILY_KEY = "игрушка_собак"
NO_BRAND_VALUE = "Нет бренда"
REJECTED_DESCRIPTION_CATEGORY_ID = 17028968
REJECTED_TYPE_ID = 95238
REJECTED_PAIR_ERROR_CODE = "description_category_has_no_description_type"
WRITE_SENSITIVE_SOURCES = {"price", "stock", "stocks", "warehouse", "warehouse_id"}
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
    "final_upload_performed": False,
}


def _base_result(facts: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "family_id": facts.get("family_id"),
        "family_key": facts.get("family_key"),
        "route": "online_table_first_then_official_xls",
        "status": "blocked",
        "blockers": [],
        "template_row": {},
        "manual_confirmation_fields": [],
        "safety_flags": dict(SAFETY_FLAGS),
    }


def _blocked(facts: Mapping[str, Any], blocker: str, **extra: Any) -> dict[str, Any]:
    result = _base_result(facts)
    result["blockers"] = [blocker]
    result.update(extra)
    return result


def _is_rejected_pair(facts: Mapping[str, Any]) -> bool:
    return (
        facts.get("description_category_id") == REJECTED_DESCRIPTION_CATEGORY_ID
        and facts.get("type_id") == REJECTED_TYPE_ID
    )


def _is_supported_template(template: Mapping[str, Any] | None) -> bool:
    if not isinstance(template, Mapping):
        return False
    columns = template.get("columns")
    return isinstance(columns, list) and bool(columns)


def _stringify_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return " | ".join(str(item) for item in value if item not in (None, ""))
    return str(value)


def _source_value(facts: Mapping[str, Any], source: str) -> Any:
    if source == "brand":
        return facts.get("brand") or NO_BRAND_VALUE
    return facts.get(source)


def adapt_lp7_table_upload_row(
    facts: Mapping[str, Any],
    official_template: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a local Seller table/XLS draft row for the LP-7 dog-toy family.

    The adapter is deliberately not a universal Ozon template writer. It only
    maps local facts to official-template headers after a real template schema is
    supplied, and it never generates write-sensitive price, stock, or warehouse
    fields for final upload.
    """
    product_facts = facts if isinstance(facts, Mapping) else {}
    if product_facts.get("family_id") != LP7_FAMILY_ID or product_facts.get("family_key") != LP7_FAMILY_KEY:
        return _blocked(product_facts, "unsupported_family")

    if _is_rejected_pair(product_facts):
        return _blocked(
            product_facts,
            "category_type_pair_rejected_by_ozon_import",
            rejected_pair={
                "description_category_id": REJECTED_DESCRIPTION_CATEGORY_ID,
                "type_id": REJECTED_TYPE_ID,
                "error_code": REJECTED_PAIR_ERROR_CODE,
            },
        )

    if not _is_supported_template(official_template):
        return _blocked(
            product_facts,
            "official_template_missing",
            manual_confirmation_fields=["official_xls_template"],
        )

    result = _base_result(product_facts)
    template_row: dict[str, str] = {}
    for column in official_template.get("columns", []):
        if not isinstance(column, Mapping):
            continue
        header = str(column.get("header") or "").strip()
        source = str(column.get("source") or "").strip()
        if not header or not source or source in WRITE_SENSITIVE_SOURCES:
            continue
        template_row[header] = _stringify_cell(_source_value(product_facts, source))

    result.update(
        {
            "status": "draft_ready",
            "blockers": [],
            "template_file_name": official_template.get("template_file_name"),
            "sheet_name": official_template.get("sheet_name"),
            "template_row": template_row,
            "manual_confirmation_fields": ["price"],
        }
    )
    return result
