# -*- coding: utf-8 -*-
"""Repair missing local collected-product facts from already captured 1688 sources."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
import re

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.routers.collection import enrich_product_from_facts
from tools.build_semiauto_collection_fact_gap_report import build_semiauto_collection_fact_gap_report


DEFAULT_DB_PATH = PROJECT_ROOT / "data/ozon.db"
DEFAULT_REPORT_DIR = PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609"
DEFAULT_OUTPUT_PATH = DEFAULT_REPORT_DIR / "collected_product_fact_source_repair_report.json"
DEFAULT_LEDGER_PATH = DEFAULT_REPORT_DIR / "collected_product_fact_source_repair_ledger.jsonl"
REPAIRABLE_FIELDS = ("weight_g", "min_order", "length_cm", "width_cm", "height_cm")
WEAK_TEXT_SOURCE_FIELDS = ("description", "rich_description")
STRONG_TEXT_SOURCE_FIELDS = ("page_html",)
TEXT_SOURCE_FIELDS = (*WEAK_TEXT_SOURCE_FIELDS, *STRONG_TEXT_SOURCE_FIELDS)
JSON_SOURCE_FIELDS = ("api_data", "sku_weights")
MIN_ORDER_PATTERN = re.compile(
    r"(?:起批|起订|最小起订量|最少订购|min\s*order)[^\d]{0,20}(\d{1,5})"
    r"|(?:≥|>=|最少|至少)?\s*(\d{1,5})\s*(?:个|件|pcs|piece|pieces)[^\n\r]{0,20}(?:起批|起订|起)",
    re.IGNORECASE,
)
LABELED_DIMENSION_TRIPLET_PATTERN = re.compile(
    r"(?:尺寸|包装尺寸|产品尺寸|规格尺寸|商品尺寸)\s*[:：=]?\s*"
    r"(\d+(?:[\.,]\d+)?)\s*(?:x|X|×|\*)\s*"
    r"(\d+(?:[\.,]\d+)?)\s*(?:x|X|×|\*)\s*"
    r"(\d+(?:[\.,]\d+)?)(?:\s*(mm|cm|毫米|厘米))?",
    re.IGNORECASE,
)
SAFETY_FLAGS = {
    "local_db_write_performed": True,
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "account_write_performed": False,
    "final_upload_performed": False,
    "api_key_or_cookie_read": False,
    "seller_backend_browsed": False,
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def _append_jsonl(path: Path, entries: list[dict[str, Any]]) -> None:
    if not entries:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        for entry in entries:
            file.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")


def _positive_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _parse_json(value: Any, fallback: Any) -> Any:
    if not isinstance(value, str) or not value.strip():
        return fallback
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback


def _number_from_any(value: Any) -> float:
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else 0
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return 0
        return number if number > 0 else 0
    return 0


def _normalize_sku_weights(value: Any) -> list[float]:
    parsed = value if isinstance(value, list) else _parse_json(value, [])
    if not isinstance(parsed, list):
        return []

    weights: list[float] = []
    for item in parsed:
        if isinstance(item, dict):
            for key in ("weight_g", "weight", "sku_weight", "value"):
                number = _number_from_any(item.get(key))
                if number > 0:
                    weights.append(number)
                    break
            continue
        number = _number_from_any(item)
        if number > 0:
            weights.append(number)
    return weights


def _trusted_structured_sku_weight(value: Any) -> float:
    parsed = value if isinstance(value, list) else _parse_json(value, [])
    if not isinstance(parsed, list):
        return 0

    weights: list[float] = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        number = _number_from_any(item.get("weight_g"))
        if number > 0:
            weights.append(number)
    return min(weights) if weights else 0


def _api_data_to_text(value: Any) -> str:
    parsed = _parse_json(value, {}) if isinstance(value, str) else value
    parts: list[str] = []

    def walk(item: Any) -> None:
        if len(parts) >= 300:
            return
        if isinstance(item, dict):
            for key, val in item.items():
                if val in (None, ""):
                    continue
                if isinstance(val, (dict, list)):
                    parts.append(str(key))
                    walk(val)
                else:
                    parts.append(f"{key}: {val}")
            return
        if isinstance(item, list):
            for val in item:
                walk(val)
            return
        if item not in (None, ""):
            parts.append(str(item))

    walk(parsed)
    return "\n".join(parts)


def _repair_api_data_source(value: Any) -> str:
    parsed = _parse_json(value, {}) if isinstance(value, str) else value
    if not isinstance(parsed, dict):
        return str(value or "")
    payload = dict(parsed)
    for key in ("collectionSafetyNotes", "weightFactStatus"):
        payload.pop(key, None)
    return json.dumps(payload, ensure_ascii=False)


def _extract_min_order_from_sources(row: sqlite3.Row) -> int:
    text = "\n".join(
        part
        for part in (
            _strong_source_text(row),
            _api_data_to_text(_row_value(row, "api_data", "")),
        )
        if part
    )
    for match in MIN_ORDER_PATTERN.finditer(text):
        raw = match.group(1) or match.group(2)
        if not raw:
            continue
        value = int(raw)
        if value > 0:
            return value
    return 0


def _extract_labeled_dimensions_from_weak_text(row: sqlite3.Row) -> dict[str, float]:
    text = "\n".join(
        value
        for field in WEAK_TEXT_SOURCE_FIELDS
        if isinstance((value := _row_value(row, field, "")), str) and value.strip()
    )
    for match in LABELED_DIMENSION_TRIPLET_PATTERN.finditer(text):
        raw_values = [float(match.group(index).replace(",", ".")) for index in (1, 2, 3)]
        unit = (match.group(4) or "").lower()
        if unit in {"cm", "厘米"}:
            parsed_cm = raw_values
        elif unit in {"mm", "毫米"} or max(raw_values) > 80:
            parsed_cm = [value / 10 for value in raw_values]
        else:
            parsed_cm = raw_values
        if all(0 < value <= 300 for value in parsed_cm):
            return {
                "length_cm": round(parsed_cm[0], 2),
                "width_cm": round(parsed_cm[1], 2),
                "height_cm": round(parsed_cm[2], 2),
            }
    return {}


def _matching_labeled_dimension_fields(row: sqlite3.Row) -> dict[str, float]:
    dims = _extract_labeled_dimensions_from_weak_text(row)
    matched: dict[str, float] = {}
    for field, parsed in dims.items():
        current = _row_value(row, field, 0)
        if _positive_number(current) and abs(float(current) - float(parsed)) < 0.001:
            matched[field] = parsed
    return matched


def _column_names(con: sqlite3.Connection) -> set[str]:
    rows = con.execute("pragma table_info(collected_products)").fetchall()
    return {str(row[1]) for row in rows}


def _fetch_row(con: sqlite3.Connection, product_id: int) -> sqlite3.Row:
    row = con.execute("select * from collected_products where id = ?", (product_id,)).fetchone()
    if row is None:
        raise ValueError(f"collected product not found: {product_id}")
    return row


def _row_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {key: row[key] for key in row.keys()}


def _row_value(row: sqlite3.Row, field: str, default: Any = None) -> Any:
    return row[field] if field in row.keys() else default


def _strong_source_text(row: sqlite3.Row) -> str:
    parts = []
    for field in STRONG_TEXT_SOURCE_FIELDS:
        value = _row_value(row, field, "")
        if isinstance(value, str) and value.strip():
            parts.append(value)
    return "\n".join(parts)


def _source_fields_used(row: sqlite3.Row) -> list[str]:
    used: list[str] = []
    for field in (*TEXT_SOURCE_FIELDS, *JSON_SOURCE_FIELDS):
        value = _row_value(row, field, "")
        if isinstance(value, str) and value.strip() and value.strip() not in {"[]", "{}"}:
            used.append(field)
    return used


def _build_updates(row: sqlite3.Row, fact_quality_blockers: list[str] | None = None) -> tuple[dict[str, float], dict[str, Any]]:
    fact_quality_blockers = fact_quality_blockers or []
    raw_sku_weights = _row_value(row, "sku_weights", "[]")
    sku_weights = _normalize_sku_weights(raw_sku_weights)
    trusted_sku_weight = _trusted_structured_sku_weight(raw_sku_weights)
    force_repair_fields = {
        field
        for field in REPAIRABLE_FIELDS
        if any(blocker.startswith(field) and blocker.endswith("without_explicit_source") for blocker in fact_quality_blockers)
    }
    enriched = enrich_product_from_facts(
        req_weight_g=0 if "weight_g" in force_repair_fields else float(_row_value(row, "weight_g", 0) or 0),
        req_length_cm=0 if "length_cm" in force_repair_fields else float(_row_value(row, "length_cm", 0) or 0),
        req_width_cm=0 if "width_cm" in force_repair_fields else float(_row_value(row, "width_cm", 0) or 0),
        req_height_cm=0 if "height_cm" in force_repair_fields else float(_row_value(row, "height_cm", 0) or 0),
        req_sku_weights=sku_weights,
        api_data=_repair_api_data_source(_row_value(row, "api_data", "")),
        page_html=_strong_source_text(row),
    )
    parsed_min_order = _extract_min_order_from_sources(row)
    if parsed_min_order > 0:
        enriched["min_order"] = parsed_min_order
    weak_labeled_dims = _extract_labeled_dimensions_from_weak_text(row)
    updates: dict[str, float] = {}
    for field in REPAIRABLE_FIELDS:
        current = _row_value(row, field, 0)
        force_repair = field in force_repair_fields
        if _positive_number(current) and not force_repair:
            continue
        parsed = parsed_min_order if field == "min_order" else enriched.get(field)
        if field == "weight_g" and not _positive_number(parsed) and trusted_sku_weight > 0:
            parsed = trusted_sku_weight
        if field in weak_labeled_dims:
            weak_value = weak_labeled_dims[field]
            if not _positive_number(parsed) or force_repair:
                parsed = weak_value
        if force_repair and field == "weight_g" and _positive_number(parsed) and abs(float(parsed) - 500) < 0.001:
            continue
        if _positive_number(parsed):
            if _positive_number(current) and abs(float(parsed) - float(current)) < 0.001:
                continue
            updates[field] = int(parsed) if field == "min_order" else float(parsed)
    return updates, enriched


def repair_collected_product_facts_from_sources(
    db_path: Path = DEFAULT_DB_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    gap_report_path: Path | None = None,
    ledger_path: Path = DEFAULT_LEDGER_PATH,
) -> dict[str, Any]:
    """Patch missing logistics facts from captured local sources and write an audit report."""
    gap_report_path = gap_report_path or DEFAULT_REPORT_DIR / "semiauto_collection_fact_gap_report.json"
    gap_report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=gap_report_path)
    previous_repaired_ids: list[int] = []
    if output_path.exists():
        previous_report = _parse_json(output_path.read_text(encoding="utf-8"), {})
        if isinstance(previous_report, dict):
            previous_repaired_ids = [
                int(item["product_id"])
                for item in previous_report.get("repaired", [])
                if isinstance(item, dict)
                and item.get("status") == "applied"
                and item.get("product_id")
                and {"length_cm", "width_cm", "height_cm"}.issubset(set(item.get("repaired_fields", [])))
            ]
    target_ids = list(
        dict.fromkeys(
            [int(product_id) for product_id in gap_report["queues"]["needs_fact_extraction"]]
            + previous_repaired_ids
        )
    )
    gap_items_by_id = {int(item["product_id"]): item for item in gap_report.get("items", [])}
    repaired: list[dict[str, Any]] = []
    unrepaired: list[dict[str, Any]] = []

    with sqlite3.connect(db_path) as con:
        con.row_factory = sqlite3.Row
        columns = _column_names(con)
        has_updated_at = "updated_at" in columns
        for product_id in target_ids:
            before = _fetch_row(con, product_id)
            fact_quality_blockers = list(gap_items_by_id.get(product_id, {}).get("fact_quality_blockers", []))
            updates, enriched = _build_updates(before, fact_quality_blockers=fact_quality_blockers)
            before_dict = _row_dict(before)
            if not updates:
                matched_dimension_fields = _matching_labeled_dimension_fields(before)
                if matched_dimension_fields:
                    repaired.append(
                        {
                            "product_id": product_id,
                            "status": "unchanged",
                            "name": before_dict.get("name", ""),
                            "repaired_fields": sorted(matched_dimension_fields.keys()),
                            "repair_values": matched_dimension_fields,
                            "source_fields_used": _source_fields_used(before),
                            "before": {field: before_dict.get(field) for field in REPAIRABLE_FIELDS},
                            "after": {field: before_dict.get(field) for field in REPAIRABLE_FIELDS},
                            "enriched_preview": {field: enriched.get(field) for field in REPAIRABLE_FIELDS},
                        }
                    )
                    continue
                missing_before = [field for field in REPAIRABLE_FIELDS if not _positive_number(before_dict.get(field))]
                if any(
                    blocker.startswith("weight_g") and blocker.endswith("without_explicit_source")
                    for blocker in fact_quality_blockers
                ) and "weight_g" not in missing_before:
                    missing_before.append("weight_g")
                unrepaired.append(
                    {
                        "product_id": product_id,
                        "name": before_dict.get("name", ""),
                        "reason": "no_positive_missing_fact_extracted",
                        "source_fields_used": _source_fields_used(before),
                        "fact_quality_blockers": fact_quality_blockers,
                        "missing_before": missing_before,
                    }
                )
                continue

            set_parts = [f"{field} = ?" for field in updates]
            values: list[Any] = list(updates.values())
            if has_updated_at:
                set_parts.append("updated_at = ?")
                values.append(_utc_now())
            values.append(product_id)
            con.execute(
                f"update collected_products set {', '.join(set_parts)} where id = ?",
                values,
            )
            after = _fetch_row(con, product_id)
            repaired.append(
                {
                    "product_id": product_id,
                    "status": "applied",
                    "name": before_dict.get("name", ""),
                    "repaired_fields": sorted(updates.keys()),
                    "repair_values": updates,
                    "source_fields_used": _source_fields_used(before),
                    "before": {field: before_dict.get(field) for field in REPAIRABLE_FIELDS},
                    "after": {field: after[field] for field in REPAIRABLE_FIELDS},
                    "enriched_preview": {field: enriched.get(field) for field in REPAIRABLE_FIELDS},
                }
            )
        con.commit()

    report = {
        "generated_at": _utc_now(),
        "status": "repaired_from_sources" if repaired else "no_source_repairs_available",
        "db_path": str(db_path),
        "target_queue": "needs_fact_extraction",
        "target_count": len(target_ids),
        "repaired_count": len(repaired),
        "unrepaired_count": len(unrepaired),
        "repaired_product_ids": [item["product_id"] for item in repaired],
        "unrepaired_product_ids": [item["product_id"] for item in unrepaired],
        "repaired": repaired,
        "unrepaired": unrepaired,
        "rule": "wide_intake_strict_preflight",
        "rule_plain_zh": (
            "采集入口要宽，预检出口要严；这里只从 page_html/api_data/sku_weights 这类强来源补本地事实，"
            "普通 description/rich_description 只能留作参考，不能单独修复重量和尺寸。"
        ),
        "safety_flags": SAFETY_FLAGS,
        "next_step": (
            "rerun collection gap report, intake builder, and local input validation to see whether ready count increased"
        ),
    }
    _write_json_atomic(output_path, report)
    _append_jsonl(ledger_path, repaired)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Repair local collected facts from captured 1688 sources.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--gap-report", type=Path, default=None)
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER_PATH)
    args = parser.parse_args()

    report = repair_collected_product_facts_from_sources(
        db_path=args.db,
        output_path=args.output,
        gap_report_path=args.gap_report,
        ledger_path=args.ledger,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "target_count": report["target_count"],
                "repaired_count": report["repaired_count"],
                "unrepaired_count": report["unrepaired_count"],
                "repaired_product_ids": report["repaired_product_ids"],
                "output": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
