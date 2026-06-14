# -*- coding: utf-8 -*-
"""Report fact gaps for locally collected 1688 products without rejecting raw intake."""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "data/ozon.db"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "semiauto_collection_fact_gap_report.json"
)
DEFAULT_MANUAL_DIMENSION_REPAIR_REPORT_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "manual_dimension_repair_report.json"
)
DEFAULT_MANUAL_MIN_ORDER_REPAIR_REPORT_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "manual_min_order_repair_report.json"
)
DEFAULT_AI_FACT_REPAIR_REPORT_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "semiauto_ai_fact_audited_repair_report.json"
)
DEFAULT_AI_FACT_REPAIR_LEDGER_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "semiauto_ai_fact_audited_repair_ledger.jsonl"
)
DEFAULT_SOURCE_FACT_REPAIR_REPORT_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "collected_product_fact_source_repair_report.json"
)
DEFAULT_SOURCE_FACT_REPAIR_LEDGER_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "collected_product_fact_source_repair_ledger.jsonl"
)
EXCLUDED_OLD_PRODUCT_IDS = set(range(3, 15))
CORE_FACT_FIELDS = ("price_cny", "weight_g", "length_cm", "width_cm", "height_cm")
QUALITY_FACT_FIELDS = ("weight_g", "length_cm", "width_cm", "height_cm")
WARNING_FACT_FIELDS = ("min_order",)
AUDITED_FACT_FIELDS = (*QUALITY_FACT_FIELDS, *WARNING_FACT_FIELDS)
SOURCE_FIELDS = (
    "sku_options",
    "sku_prices",
    "sku_weights",
    "description",
    "rich_description",
    "page_html",
    "api_data",
    "images",
    "all_images",
)
LOGISTICS_EVIDENCE_SOURCE_FIELDS = (
    "sku_options",
    "sku_prices",
    "sku_weights",
    "page_html",
    "api_data",
)
MIN_ORDER_SOURCE_PATTERN = re.compile(
    r"(起批|起订|最小起订量|最少订购|min\s*order)[^\d]{0,20}\d{1,5}",
    re.IGNORECASE,
)
WEIGHT_SOURCE_LABEL_PATTERN = re.compile(r"(重量|克重|毛重|净重|件重|weight|вес)", re.IGNORECASE)
CAPACITY_TERM_PATTERN = re.compile(r"\b\d+(?:[\.,]\d+)?\s*(?:ml|мл|l|л)\b", re.IGNORECASE)
DIMENSION_TRIPLET_PATTERN = re.compile(
    r"(\d+(?:[\.,]\d+)?)\s*(?:x|X|×|\*)\s*"
    r"(\d+(?:[\.,]\d+)?)\s*(?:x|X|×|\*)\s*"
    r"(\d+(?:[\.,]\d+)?)\s*(mm|cm|毫米|厘米)\b",
    re.IGNORECASE,
)
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "account_write_performed": False,
    "final_upload_performed": False,
    "db_write_performed": False,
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


def _read_json_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _read_jsonl_file(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    entries: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            entries.append(parsed)
    return entries


def _positive_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _non_empty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _valid_1688_url(value: Any) -> bool:
    if not _non_empty_text(value):
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and "1688.com" in parsed.netloc.lower()


def _parse_json_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if not isinstance(value, str) or not value.strip():
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


def _has_source_value(field: str, value: Any) -> bool:
    if field in {"sku_options", "sku_prices", "sku_weights", "images", "all_images"}:
        return bool(_parse_json_list(value))
    if field == "api_data":
        if isinstance(value, dict):
            return bool(value)
        if isinstance(value, str) and value.strip():
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                return True
            return bool(parsed)
        return False
    return _non_empty_text(value)


def _column_names(con: sqlite3.Connection) -> set[str]:
    rows = con.execute("pragma table_info(collected_products)").fetchall()
    return {str(row[1]) for row in rows}


def _fetch_rows(db_path: Path) -> tuple[list[sqlite3.Row], set[str]]:
    with sqlite3.connect(db_path) as con:
        con.row_factory = sqlite3.Row
        columns = _column_names(con)
        selected = [
            column
            for column in (
                "id",
                "name",
                "price_cny",
                "weight_g",
                "length_cm",
                "width_cm",
                "height_cm",
                "min_order",
                "supplier",
                "url_1688",
                "main_image",
                *SOURCE_FIELDS,
            )
            if column in columns
        ]
        rows = con.execute(f"select {', '.join(selected)} from collected_products order by id asc").fetchall()
        return rows, columns


def _row_value(row: sqlite3.Row, columns: set[str], field: str) -> Any:
    if field not in columns:
        return None
    return row[field]


def _missing_facts(row: sqlite3.Row, columns: set[str]) -> list[str]:
    missing: list[str] = []
    for field in CORE_FACT_FIELDS:
        if not _positive_number(_row_value(row, columns, field)):
            missing.append(field)
    if not _non_empty_text(_row_value(row, columns, "supplier")):
        missing.append("supplier")
    if not _valid_1688_url(_row_value(row, columns, "url_1688")):
        missing.append("url_1688")
    main_image = _row_value(row, columns, "main_image")
    images = _row_value(row, columns, "images")
    all_images = _row_value(row, columns, "all_images")
    if not _non_empty_text(main_image) and not _parse_json_list(images) and not _parse_json_list(all_images):
        missing.append("image")
    return missing


def _source_text_blob(row: sqlite3.Row, columns: set[str], *, logistics_only: bool = False) -> str:
    parts: list[str] = []
    fields = LOGISTICS_EVIDENCE_SOURCE_FIELDS if logistics_only else SOURCE_FIELDS
    for field in fields:
        if field not in columns:
            continue
        value = _row_value(row, columns, field)
        if value is None:
            continue
        if isinstance(value, str):
            parts.append(value)
        else:
            parts.append(json.dumps(value, ensure_ascii=False))
    return "\n".join(parts)


def _numeric_values_from_json_list(value: Any) -> list[float]:
    values: list[float] = []
    for item in _parse_json_list(value):
        candidates = item.values() if isinstance(item, dict) else (item,)
        for candidate in candidates:
            if isinstance(candidate, bool):
                continue
            if isinstance(candidate, (int, float)) and candidate > 0:
                values.append(float(candidate))
                continue
            if isinstance(candidate, str):
                try:
                    number = float(candidate.strip())
                except ValueError:
                    continue
                if number > 0:
                    values.append(number)
    return values


def _number_pattern(value: float) -> str:
    value_text = str(int(value)) if abs(value - int(value)) < 0.001 else f"{value:g}"
    return re.escape(value_text).replace(r"\.", r"[\.,]")


def _dimension_triplet_matches_row(row: sqlite3.Row, text: str) -> bool:
    expected = [float(row[field] or 0) for field in ("length_cm", "width_cm", "height_cm")]
    if not all(value > 0 for value in expected):
        return False
    for match in DIMENSION_TRIPLET_PATTERN.finditer(text):
        raw_values = [float(match.group(index).replace(",", ".")) for index in (1, 2, 3)]
        unit = match.group(4).lower()
        parsed_cm = [value / 10 for value in raw_values] if unit in {"mm", "毫米"} else raw_values
        if all(abs(parsed - target) < 0.001 for parsed, target in zip(parsed_cm, expected, strict=True)):
            return True
    return False


def _has_dimension_triplet(text: str) -> bool:
    return bool(DIMENSION_TRIPLET_PATTERN.search(text or ""))


def _has_text_number_near_label(text: str, value: float, label_pattern: re.Pattern[str]) -> bool:
    value_pattern = _number_pattern(value)
    return bool(
        re.search(label_pattern.pattern + rf"[^\d]{{0,40}}{value_pattern}", text, label_pattern.flags)
        or re.search(rf"{value_pattern}[^\n\r]{{0,40}}" + label_pattern.pattern, text, label_pattern.flags)
    )


def _has_explicit_weight_evidence(row: sqlite3.Row, columns: set[str], expected_weight_g: float) -> bool:
    sku_weight_values = _numeric_values_from_json_list(_row_value(row, columns, "sku_weights"))
    if any(abs(value - expected_weight_g) < 0.001 for value in sku_weight_values):
        return True
    return _has_text_number_near_label(
        _source_text_blob(row, columns, logistics_only=True),
        expected_weight_g,
        WEIGHT_SOURCE_LABEL_PATTERN,
    )


def _has_explicit_min_order_evidence(row: sqlite3.Row, columns: set[str]) -> bool:
    min_order = _row_value(row, columns, "min_order")
    if not isinstance(min_order, (int, float)) or isinstance(min_order, bool) or min_order <= 0:
        return False
    text = _source_text_blob(row, columns, logistics_only=True)
    value_pattern = _number_pattern(float(min_order))
    return bool(
        re.search(
            rf"(起批|起订|最小起订量|最少订购|min\s*order)[^\d]{{0,20}}{value_pattern}",
            text,
            re.IGNORECASE,
        )
        or re.search(
            rf"(≥|>=|最少|至少)?\s*{value_pattern}\s*(个|件|pcs|piece|pieces)[^\n\r]{{0,20}}(起批|起订|起)",
            text,
            re.IGNORECASE,
        )
    )


def _manual_dimension_evidence_by_product(report: dict[str, Any]) -> dict[int, dict[str, Any]]:
    evidence: dict[int, dict[str, Any]] = {}
    for item in report.get("repairs", []):
        if not isinstance(item, dict):
            continue
        if item.get("status") not in {"applied", "unchanged"}:
            continue
        product_id = item.get("product_id")
        if not isinstance(product_id, int):
            continue
        values = item.get("values")
        if not isinstance(values, dict):
            continue
        if not all(_positive_number(values.get(field)) for field in ("length_cm", "width_cm", "height_cm")):
            continue
        if not _non_empty_text(item.get("source_type")) or not _non_empty_text(item.get("source_note")):
            continue
        evidence[product_id] = item
    return evidence


def _manual_min_order_evidence_by_product(report: dict[str, Any]) -> dict[int, dict[str, Any]]:
    evidence: dict[int, dict[str, Any]] = {}
    for item in report.get("repairs", []):
        if not isinstance(item, dict):
            continue
        if item.get("status") not in {"applied", "unchanged"}:
            continue
        product_id = item.get("product_id")
        if not isinstance(product_id, int):
            continue
        if not _positive_number(item.get("after")):
            continue
        if not _non_empty_text(item.get("source_type")) or not _non_empty_text(item.get("source_note")):
            continue
        evidence[product_id] = item
    return evidence


def _ai_fact_evidence_by_product_field(report: dict[str, Any]) -> dict[int, dict[str, dict[str, Any]]]:
    evidence: dict[int, dict[str, dict[str, Any]]] = {}
    for item in report.get("repairs", []):
        if not isinstance(item, dict):
            continue
        if item.get("status") not in {"applied", "unchanged"}:
            continue
        product_id = item.get("product_id")
        field = item.get("field")
        if not isinstance(product_id, int) or field not in AUDITED_FACT_FIELDS:
            continue
        if not _positive_number(item.get("after")):
            continue
        if not _non_empty_text(item.get("source_type")) or not _non_empty_text(item.get("source_note")):
            continue
        evidence.setdefault(product_id, {})[str(field)] = item
    return evidence


def _merge_ai_fact_evidence(
    *evidence_maps: dict[int, dict[str, dict[str, Any]]],
) -> dict[int, dict[str, dict[str, Any]]]:
    merged: dict[int, dict[str, dict[str, Any]]] = {}
    for evidence in evidence_maps:
        for product_id, fields in evidence.items():
            merged.setdefault(product_id, {}).update(fields)
    return merged


def _ai_fact_evidence_from_ledger(path: Path) -> dict[int, dict[str, dict[str, Any]]]:
    return _ai_fact_evidence_by_product_field({"repairs": _read_jsonl_file(path)})


def _source_fact_evidence_by_product_field(report: dict[str, Any]) -> dict[int, dict[str, dict[str, Any]]]:
    evidence: dict[int, dict[str, dict[str, Any]]] = {}
    for item in report.get("repaired", []):
        if not isinstance(item, dict):
            continue
        if item.get("status", "applied") not in {"applied", "unchanged"}:
            continue
        product_id = item.get("product_id")
        if not isinstance(product_id, int):
            continue
        after = item.get("after")
        repaired_fields = item.get("repaired_fields")
        if not isinstance(after, dict) or not isinstance(repaired_fields, list):
            continue
        for field in repaired_fields:
            if field not in AUDITED_FACT_FIELDS:
                continue
            if not _positive_number(after.get(field)):
                continue
            evidence.setdefault(product_id, {})[str(field)] = item
    return evidence


def _merge_source_fact_evidence(
    *evidence_maps: dict[int, dict[str, dict[str, Any]]],
) -> dict[int, dict[str, dict[str, Any]]]:
    merged: dict[int, dict[str, dict[str, Any]]] = {}
    for evidence in evidence_maps:
        for product_id, fields in evidence.items():
            merged.setdefault(product_id, {}).update(fields)
    return merged


def _source_fact_evidence_from_ledger(path: Path) -> dict[int, dict[str, dict[str, Any]]]:
    return _source_fact_evidence_by_product_field({"repaired": _read_jsonl_file(path)})


def _has_manual_dimension_evidence(
    row: sqlite3.Row,
    field: str,
    manual_dimension_evidence: dict[int, dict[str, Any]],
) -> bool:
    product_id = int(row["id"])
    item = manual_dimension_evidence.get(product_id)
    if not item:
        return False
    values = item.get("values", {})
    if not isinstance(values, dict):
        return False
    row_value = row[field]
    evidence_value = values.get(field)
    return _positive_number(row_value) and _positive_number(evidence_value) and abs(float(row_value) - float(evidence_value)) < 0.001


def _has_ai_fact_evidence(
    row: sqlite3.Row,
    field: str,
    ai_fact_evidence: dict[int, dict[str, dict[str, Any]]],
) -> bool:
    product_id = int(row["id"])
    item = ai_fact_evidence.get(product_id, {}).get(field)
    if not item:
        return False
    row_value = row[field]
    evidence_value = item.get("after")
    return _positive_number(row_value) and _positive_number(evidence_value) and abs(float(row_value) - float(evidence_value)) < 0.001


def _has_source_fact_evidence(
    row: sqlite3.Row,
    field: str,
    source_fact_evidence: dict[int, dict[str, dict[str, Any]]],
) -> bool:
    product_id = int(row["id"])
    item = source_fact_evidence.get(product_id, {}).get(field)
    if not item:
        return False
    after = item.get("after")
    if not isinstance(after, dict):
        return False
    row_value = row[field]
    evidence_value = after.get(field)
    return _positive_number(row_value) and _positive_number(evidence_value) and abs(float(row_value) - float(evidence_value)) < 0.001


def _has_manual_min_order_evidence(
    row: sqlite3.Row,
    manual_min_order_evidence: dict[int, dict[str, Any]],
) -> bool:
    product_id = int(row["id"])
    item = manual_min_order_evidence.get(product_id)
    if not item:
        return False
    row_value = row["min_order"]
    evidence_value = item.get("after")
    return _positive_number(row_value) and _positive_number(evidence_value) and int(row_value) == int(evidence_value)


def _has_explicit_dimension_evidence(
    row: sqlite3.Row,
    columns: set[str],
    field: str,
    manual_dimension_evidence: dict[int, dict[str, Any]],
    ai_fact_evidence: dict[int, dict[str, dict[str, Any]]],
    source_fact_evidence: dict[int, dict[str, dict[str, Any]]],
) -> bool:
    value = _row_value(row, columns, field)
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        return False
    if _has_manual_dimension_evidence(row, field, manual_dimension_evidence):
        return True
    if _has_ai_fact_evidence(row, field, ai_fact_evidence):
        return True
    if _has_source_fact_evidence(row, field, source_fact_evidence):
        return True
    text = _source_text_blob(row, columns, logistics_only=True)
    if not text.strip():
        return False
    if _dimension_triplet_matches_row(row, text):
        return True
    if _has_dimension_triplet(text):
        return False
    value_pattern = _number_pattern(float(value))
    return bool(re.search(value_pattern, text))


def _fact_quality_blockers(
    row: sqlite3.Row,
    columns: set[str],
    manual_dimension_evidence: dict[int, dict[str, Any]],
    ai_fact_evidence: dict[int, dict[str, dict[str, Any]]],
    source_fact_evidence: dict[int, dict[str, dict[str, Any]]],
) -> list[str]:
    blockers: list[str] = []
    weight_g = _row_value(row, columns, "weight_g")
    if isinstance(weight_g, (int, float)) and not isinstance(weight_g, bool):
        if not _has_ai_fact_evidence(row, "weight_g", ai_fact_evidence) and not _has_explicit_weight_evidence(
            row, columns, float(weight_g)
        ) and not _has_source_fact_evidence(row, "weight_g", source_fact_evidence):
            if abs(float(weight_g) - 500) < 0.001:
                blockers.append("weight_g_default_500_without_explicit_source")
            else:
                blockers.append("weight_g_without_explicit_source")

    for field in ("length_cm", "width_cm", "height_cm"):
        if not _has_explicit_dimension_evidence(
            row,
            columns,
            field,
            manual_dimension_evidence,
            ai_fact_evidence,
            source_fact_evidence,
        ):
            blockers.append(f"{field}_without_explicit_source")
    return blockers


def _fact_quality_warnings(
    row: sqlite3.Row,
    columns: set[str],
    manual_min_order_evidence: dict[int, dict[str, Any]],
    ai_fact_evidence: dict[int, dict[str, dict[str, Any]]],
) -> list[str]:
    warnings: list[str] = []
    min_order = _row_value(row, columns, "min_order")
    if isinstance(min_order, (int, float)) and not isinstance(min_order, bool):
        if (
            not _has_manual_min_order_evidence(row, manual_min_order_evidence)
            and not _has_ai_fact_evidence(row, "min_order", ai_fact_evidence)
            and not _has_explicit_min_order_evidence(row, columns)
        ):
            if int(min_order) >= 200:
                warnings.append("min_order_high_without_explicit_source")
            else:
                warnings.append("min_order_without_explicit_source")
    return warnings


def _non_dimension_capacity_terms_seen(row: sqlite3.Row, columns: set[str]) -> list[str]:
    seen: list[str] = []
    text = _source_text_blob(row, columns, logistics_only=True)
    for match in CAPACITY_TERM_PATTERN.finditer(text):
        term = re.sub(r"\s+", "", match.group(0).lower())
        if term not in seen:
            seen.append(term)
    return seen


def _merge_missing_and_quality(missing: list[str], quality_blockers: list[str]) -> list[str]:
    merged = list(missing)
    for field in QUALITY_FACT_FIELDS:
        if any(blocker.startswith(field) for blocker in quality_blockers) and field not in merged:
            merged.append(field)
    return merged


def _source_availability(row: sqlite3.Row, columns: set[str]) -> dict[str, bool]:
    return {
        field: _has_source_value(field, _row_value(row, columns, field))
        for field in SOURCE_FIELDS
        if field in columns
    }


def _recommended_repair_path(
    *,
    queue: str,
    missing: list[str],
    quality_blockers: list[str],
    sources: dict[str, bool],
    capacity_terms: list[str],
) -> str:
    if queue == "ready_for_local_import":
        return "local_import_preflight"
    if queue == "legacy_excluded":
        return "legacy_sample_excluded"

    dimension_fields = {"length_cm", "width_cm", "height_cm"}
    missing_only_dimensions = set(missing).issubset(dimension_fields) and bool(missing)
    dimension_blockers = [
        blocker for blocker in quality_blockers if blocker.endswith("_cm_without_explicit_source")
    ]
    has_page_or_api = sources.get("page_html", False) or sources.get("api_data", False)
    has_images = sources.get("images", False) or sources.get("all_images", False)
    if missing_only_dimensions and has_page_or_api and (has_images or capacity_terms):
        return "ocr_or_manual_dimension_repair"
    if queue == "needs_fact_extraction":
        if dimension_blockers and has_images:
            return "source_extraction_then_ocr_dimension_repair"
        return "source_fact_extraction"
    return "manual_fact_repair"


def _plain_zh_for_item(
    *,
    repair_path: str,
    capacity_terms: list[str],
) -> str:
    if repair_path == "ocr_or_manual_dimension_repair":
        capacity_text = "/".join(capacity_terms) if capacity_terms else "容量"
        return (
            f"页面有重量/起订强证据，但没有长宽高文字证据；{capacity_text} "
            "这类容量不能当尺寸，需要 OCR 图片或人工补长宽高。"
        )
    if repair_path == "source_fact_extraction":
        return "页面、API 或 SKU 里还有可抽取来源，先跑事实抽取，不要让用户重采。"
    if repair_path == "source_extraction_then_ocr_dimension_repair":
        return "先从页面/API/SKU 抽取已有事实；尺寸仍缺时，再走 OCR 图片或人工补长宽高。"
    if repair_path == "manual_fact_repair":
        return "缺少可抽取来源，进入人工事实修复；不能用默认重量、默认起订或猜尺寸。"
    if repair_path == "local_import_preflight":
        return "价格、重量、起订、尺寸和来源证据已够本地导入预检。"
    return "旧样本已排除，不参与新候选 ready 计数。"


def _classify_row(
    row: sqlite3.Row,
    columns: set[str],
    manual_dimension_evidence: dict[int, dict[str, Any]],
    manual_min_order_evidence: dict[int, dict[str, Any]],
    ai_fact_evidence: dict[int, dict[str, dict[str, Any]]],
    source_fact_evidence: dict[int, dict[str, dict[str, Any]]],
) -> dict[str, Any]:
    product_id = int(row["id"])
    quality_blockers = _fact_quality_blockers(
        row,
        columns,
        manual_dimension_evidence,
        ai_fact_evidence,
        source_fact_evidence,
    )
    quality_warnings = _fact_quality_warnings(row, columns, manual_min_order_evidence, ai_fact_evidence)
    missing = _merge_missing_and_quality(_missing_facts(row, columns), quality_blockers)
    sources = _source_availability(row, columns)
    has_extractable_sources = any(sources.values())
    if product_id in EXCLUDED_OLD_PRODUCT_IDS:
        queue = "legacy_excluded"
    elif not missing:
        queue = "ready_for_local_import"
    elif has_extractable_sources:
        queue = "needs_fact_extraction"
    else:
        queue = "needs_manual_fact_repair"
    capacity_terms = _non_dimension_capacity_terms_seen(row, columns)
    repair_path = _recommended_repair_path(
        queue=queue,
        missing=missing,
        quality_blockers=quality_blockers,
        sources=sources,
        capacity_terms=capacity_terms,
    )
    return {
        "product_id": product_id,
        "name": str(_row_value(row, columns, "name") or ""),
        "queue": queue,
        "missing_facts": missing,
        "fact_quality_blockers": quality_blockers,
        "fact_quality_warnings": quality_warnings,
        "source_availability": sources,
        "has_extractable_sources": has_extractable_sources,
        "recommended_repair_path": repair_path,
        "non_dimension_capacity_terms_seen": capacity_terms,
        "plain_zh": _plain_zh_for_item(repair_path=repair_path, capacity_terms=capacity_terms),
        "manual_dimension_evidence": manual_dimension_evidence.get(product_id),
        "manual_min_order_evidence": manual_min_order_evidence.get(product_id),
        "ai_repair_evidence": ai_fact_evidence.get(product_id, {}),
        "source_repair_evidence": source_fact_evidence.get(product_id, {}),
    }


def build_semiauto_collection_fact_gap_report(
    db_path: Path = DEFAULT_DB_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    manual_dimension_repair_report_path: Path | None = None,
    manual_min_order_repair_report_path: Path | None = None,
    ai_fact_repair_report_path: Path | None = None,
    ai_fact_repair_ledger_path: Path | None = None,
    source_fact_repair_report_path: Path | None = None,
    source_fact_repair_ledger_path: Path | None = None,
) -> dict[str, Any]:
    """Build a read-only queue report for collected products and their repair path."""
    rows, columns = _fetch_rows(db_path)
    manual_dimension_repair_report_path = (
        manual_dimension_repair_report_path or DEFAULT_MANUAL_DIMENSION_REPAIR_REPORT_PATH
    )
    manual_dimension_evidence = _manual_dimension_evidence_by_product(
        _read_json_file(manual_dimension_repair_report_path)
    )
    manual_min_order_repair_report_path = (
        manual_min_order_repair_report_path or DEFAULT_MANUAL_MIN_ORDER_REPAIR_REPORT_PATH
    )
    manual_min_order_evidence = _manual_min_order_evidence_by_product(
        _read_json_file(manual_min_order_repair_report_path)
    )
    ai_fact_repair_report_path = ai_fact_repair_report_path or DEFAULT_AI_FACT_REPAIR_REPORT_PATH
    ai_fact_repair_ledger_path = ai_fact_repair_ledger_path or DEFAULT_AI_FACT_REPAIR_LEDGER_PATH
    ai_fact_evidence = _merge_ai_fact_evidence(
        _ai_fact_evidence_from_ledger(ai_fact_repair_ledger_path),
        _ai_fact_evidence_by_product_field(_read_json_file(ai_fact_repair_report_path)),
    )
    source_fact_repair_report_path = source_fact_repair_report_path or DEFAULT_SOURCE_FACT_REPAIR_REPORT_PATH
    source_fact_repair_ledger_path = source_fact_repair_ledger_path or DEFAULT_SOURCE_FACT_REPAIR_LEDGER_PATH
    source_fact_evidence = _merge_source_fact_evidence(
        _source_fact_evidence_from_ledger(source_fact_repair_ledger_path),
        _source_fact_evidence_by_product_field(_read_json_file(source_fact_repair_report_path)),
    )
    items = [
        _classify_row(
            row,
            columns,
            manual_dimension_evidence,
            manual_min_order_evidence,
            ai_fact_evidence,
            source_fact_evidence,
        )
        for row in rows
    ]
    active_items = [item for item in items if item["queue"] != "legacy_excluded"]
    queues = {
        "collected_raw": [item["product_id"] for item in active_items],
        "needs_fact_extraction": [
            item["product_id"] for item in active_items if item["queue"] == "needs_fact_extraction"
        ],
        "needs_manual_fact_repair": [
            item["product_id"] for item in active_items if item["queue"] == "needs_manual_fact_repair"
        ],
        "ready_for_local_import": [
            item["product_id"] for item in active_items if item["queue"] == "ready_for_local_import"
        ],
        "legacy_excluded": [item["product_id"] for item in items if item["queue"] == "legacy_excluded"],
    }
    repair_path_counts: dict[str, int] = {}
    for item in active_items:
        repair_path = str(item["recommended_repair_path"])
        repair_path_counts[repair_path] = repair_path_counts.get(repair_path, 0) + 1
    report = {
        "generated_at": _utc_now(),
        "status": "ready_for_local_import" if len(queues["ready_for_local_import"]) >= 12 else "needs_fact_completion",
        "read_only": True,
        "db_path": str(db_path),
        "manual_dimension_repair_report_path": str(manual_dimension_repair_report_path),
        "manual_min_order_repair_report_path": str(manual_min_order_repair_report_path),
        "ai_fact_repair_report_path": str(ai_fact_repair_report_path),
        "ai_fact_repair_ledger_path": str(ai_fact_repair_ledger_path),
        "source_fact_repair_report_path": str(source_fact_repair_report_path),
        "source_fact_repair_ledger_path": str(source_fact_repair_ledger_path),
        "rule": "wide_intake_strict_preflight",
        "rule_plain_zh": (
            "采集入口要宽，预检出口要严；ready 不只看字段是否有值，还要看重量、尺寸能否追溯到"
            "SKU/页面/API/详情来源。起订/起批本轮只做风险提示，不再作为 ready 硬阻断；"
            "普通 description/rich_description 不能单独证明重量或尺寸；缺字段先分流抽取或人工补事实，不等于商品不能用。"
        ),
        "queue_counts": {name: len(ids) for name, ids in queues.items()},
        "repair_path_counts": repair_path_counts,
        "queues": queues,
        "items": items,
        "next_step": (
            "run local import/preflight validation for ready products"
            if len(queues["ready_for_local_import"]) >= 12
            else "repair source-backed facts until at least 12 products are ready for local import validation"
        ),
        "safety_flags": SAFETY_FLAGS,
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a fact-gap queue report for collected 1688 products.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--manual-dimension-repair-report", type=Path, default=None)
    parser.add_argument("--manual-min-order-repair-report", type=Path, default=None)
    parser.add_argument("--ai-fact-repair-report", type=Path, default=None)
    parser.add_argument("--ai-fact-repair-ledger", type=Path, default=None)
    parser.add_argument("--source-fact-repair-report", type=Path, default=None)
    parser.add_argument("--source-fact-repair-ledger", type=Path, default=None)
    args = parser.parse_args()
    report = build_semiauto_collection_fact_gap_report(
        db_path=args.db,
        output_path=args.output,
        manual_dimension_repair_report_path=args.manual_dimension_repair_report,
        manual_min_order_repair_report_path=args.manual_min_order_repair_report,
        ai_fact_repair_report_path=args.ai_fact_repair_report,
        ai_fact_repair_ledger_path=args.ai_fact_repair_ledger,
        source_fact_repair_report_path=args.source_fact_repair_report,
        source_fact_repair_ledger_path=args.source_fact_repair_ledger,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "queue_counts": report["queue_counts"],
                "next_step": report["next_step"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
