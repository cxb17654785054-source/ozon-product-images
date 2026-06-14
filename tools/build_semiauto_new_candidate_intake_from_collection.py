# -*- coding: utf-8 -*-
"""Build semi-auto new candidate input from locally collected 1688 products."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.build_semiauto_collection_fact_gap_report import build_semiauto_collection_fact_gap_report

DEFAULT_TEMPLATE_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_input_template.json"
)
DEFAULT_OUTPUT_PATH = DEFAULT_TEMPLATE_PATH
DEFAULT_REPORT_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "semiauto_new_candidate_collection_intake_report.json"
)
DEFAULT_GAP_REPORT_PATH = PROJECT_ROOT / (
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/"
    "semiauto_collection_fact_gap_report.json"
)
DEFAULT_DB_PATH = PROJECT_ROOT / "data/ozon.db"
MINIMUM_CANDIDATES = 12
EXCLUDED_OLD_PRODUCT_IDS = set(range(3, 15))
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


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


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


def _row_blockers(row: sqlite3.Row, seen_urls: set[str]) -> list[str]:
    blockers: list[str] = []
    product_id = int(row["id"])
    url = str(row["url_1688"] or "").strip()
    if product_id in EXCLUDED_OLD_PRODUCT_IDS:
        blockers.append("old_product_id_excluded")
    for field in ("price_cny", "weight_g", "length_cm", "width_cm", "height_cm"):
        if not _positive_number(row[field]):
            blockers.append(f"{field}_missing")
    if not _non_empty_text(row["supplier"]):
        blockers.append("supplier_missing")
    if not _valid_1688_url(url):
        blockers.append("url_1688_invalid")
    if url and url in seen_urls:
        blockers.append("duplicate_url_1688")
    if not _non_empty_text(row["main_image"]) and not _parse_json_list(row["images"]):
        blockers.append("image_missing")
    return blockers


def _candidate_from_row(row: sqlite3.Row, slot: int, target_keyword_ru: str) -> dict[str, Any]:
    images = _parse_json_list(row["images"])
    main_image = str(row["main_image"] or (images[0] if images else ""))
    return {
        "slot": slot,
        "target_keyword_ru": target_keyword_ru,
        "product_id": int(row["id"]),
        "name": str(row["name"] or ""),
        "category": str(row["category"] or ""),
        "price_cny": float(row["price_cny"]),
        "weight_g": float(row["weight_g"]),
        "length_cm": float(row["length_cm"]),
        "width_cm": float(row["width_cm"]),
        "height_cm": float(row["height_cm"]),
        "supplier": str(row["supplier"] or ""),
        "url_1688": str(row["url_1688"] or ""),
        "main_image": main_image,
        "images": images or ([main_image] if main_image else []),
        "description": str(row["description"] or ""),
        "sales_count": int(row["sales_count"] or 0),
        "sku_options": _parse_json_list(row["sku_options"]),
        "sku_prices": _parse_json_list(row["sku_prices"]),
        "sku_weights": _parse_json_list(row["sku_weights"]),
        "source_notes": "auto-filled from local collected_products after 1688 browser plugin capture",
    }


def _empty_candidate_slot(slot: int, target_keyword_ru: str) -> dict[str, Any]:
    return {
        "slot": slot,
        "target_keyword_ru": target_keyword_ru,
        "name": "",
        "price_cny": None,
        "weight_g": None,
        "length_cm": None,
        "width_cm": None,
        "height_cm": None,
        "supplier": "",
        "url_1688": "",
        "main_image": "",
        "images": [],
    }


def _fetch_rows(db_path: Path) -> list[sqlite3.Row]:
    with sqlite3.connect(db_path) as con:
        con.row_factory = sqlite3.Row
        return con.execute(
            """
            select id, name, category, price_cny, weight_g, length_cm, width_cm, height_cm,
                   supplier, url_1688, main_image, images, description, sales_count,
                   sku_options, sku_prices, sku_weights
            from collected_products
            order by id asc
            """
        ).fetchall()


def build_semiauto_new_candidate_intake_from_collection(
    db_path: Path = DEFAULT_DB_PATH,
    template_path: Path = DEFAULT_TEMPLATE_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    report_path: Path = DEFAULT_REPORT_PATH,
    gap_report_path: Path = DEFAULT_GAP_REPORT_PATH,
) -> dict[str, Any]:
    """Fill the semi-auto candidate template from complete local collection rows."""
    template = _read_json(template_path)
    template_slots = [item for item in template.get("candidates", []) if isinstance(item, dict)]
    target_keyword_ru = str(template_slots[0].get("target_keyword_ru") or "") if template_slots else ""
    gap_report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=gap_report_path)
    gap_ready_ids = {int(product_id) for product_id in gap_report["queues"]["ready_for_local_import"]}
    gap_items_by_id = {int(item["product_id"]): item for item in gap_report.get("items", [])}

    ready_rows: list[sqlite3.Row] = []
    blocked_rows: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for row in _fetch_rows(db_path):
        blockers = _row_blockers(row, seen_urls)
        product_id = int(row["id"])
        gap_item = gap_items_by_id.get(product_id, {})
        for blocker in gap_item.get("fact_quality_blockers", []):
            if blocker not in blockers:
                blockers.append(blocker)
        if product_id not in gap_ready_ids and not blockers:
            blockers.extend(f"{field}_missing" for field in gap_item.get("missing_facts", []))
        url = str(row["url_1688"] or "").strip()
        if blockers:
            if product_id not in EXCLUDED_OLD_PRODUCT_IDS:
                blocked_rows.append({"product_id": product_id, "blockers": blockers})
            if url and "duplicate_url_1688" not in blockers:
                seen_urls.add(url)
            continue
        ready_rows.append(row)
        seen_urls.add(url)

    filled_candidates = [
        _candidate_from_row(row, slot=index + 1, target_keyword_ru=target_keyword_ru)
        for index, row in enumerate(ready_rows[:MINIMUM_CANDIDATES])
    ]
    remaining_template_slots = [
        _empty_candidate_slot(slot=slot, target_keyword_ru=target_keyword_ru)
        for slot in range(len(filled_candidates) + 1, MINIMUM_CANDIDATES + 1)
    ]

    output = deepcopy(template)
    output["generated_at"] = _utc_now()
    output["status"] = (
        "collection_intake_ready_for_validation"
        if len(filled_candidates) >= MINIMUM_CANDIDATES
        else "collection_intake_incomplete"
    )
    output["candidates"] = filled_candidates + remaining_template_slots
    output["candidate_count"] = len(output["candidates"])
    output["safety_flags"] = SAFETY_FLAGS
    output["next_validation_step"] = "run tools/validate_semiauto_new_candidate_input.py"
    _write_json_atomic(output_path, output)

    report = {
        "generated_at": _utc_now(),
        "status": output["status"],
        "read_only": True,
        "db_path": str(db_path),
        "source_template": str(template_path),
        "output_template": str(output_path),
        "ready_from_collection_count": len(ready_rows),
        "filled_slot_count": len(filled_candidates),
        "minimum_required": MINIMUM_CANDIDATES,
        "missing_ready_candidate_count": max(0, MINIMUM_CANDIDATES - len(filled_candidates)),
        "filled_product_ids": [int(row["id"]) for row in ready_rows[:MINIMUM_CANDIDATES]],
        "blocked_new_rows": blocked_rows,
        "next_step": (
            "run validation and local import"
            if len(filled_candidates) >= MINIMUM_CANDIDATES
            else (
                "route incomplete collected products to fact extraction/manual repair; "
                "fill remaining ready slots after facts are completed"
            )
        ),
        "safety_flags": SAFETY_FLAGS,
    }
    _write_json_atomic(report_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build semi-auto candidate input from collected_products.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    args = parser.parse_args()
    report = build_semiauto_new_candidate_intake_from_collection(
        db_path=args.db,
        template_path=args.template,
        output_path=args.output,
        report_path=args.report,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "ready_from_collection_count": report["ready_from_collection_count"],
                "filled_slot_count": report["filled_slot_count"],
                "missing_ready_candidate_count": report["missing_ready_candidate_count"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
