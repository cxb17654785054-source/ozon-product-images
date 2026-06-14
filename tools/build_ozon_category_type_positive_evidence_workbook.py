"""Build a read-only workbook for collecting positive Ozon category/type evidence."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

DEFAULT_PREFLIGHT_DIR = Path("data/listing_preflight")
DEFAULT_CACHE_DIR = Path("data/ozon_metadata")
DEFAULT_BRIEF_NAME = "category_type_positive_evidence_brief_read_only.json"
DEFAULT_OUTPUT_NAME = "category_type_positive_evidence_workbook_read_only.json"
DEFAULT_CSV_NAME = "category_type_positive_evidence_workbook_read_only.csv"
DEFAULT_REJECTED_PAIRS_NAME = "rejected_category_type_pairs.json"
DEFAULT_POSITIVE_PAIRS_NAME = "positive_category_type_pairs.json"
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
}
CSV_FIELDS = [
    "row_id",
    "priority",
    "related_run_ids",
    "product_names",
    "current_description_category_id",
    "current_type_id",
    "current_pair_status",
    "must_not_record_current_pair",
    "suggested_seller_ui_search_terms",
    "required_evidence",
    "top_blocked_candidates",
    "collected_description_category_id",
    "collected_type_id",
    "collected_seller_ui_category_path",
    "evidence_source",
    "checked_at",
    "operator_notes",
]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _write_csv_atomic(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    with tmp_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in CSV_FIELDS})
    tmp_path.replace(path)


def _pair_key(category_id: Any, type_id: Any) -> str:
    try:
        parsed_category_id = int(category_id) if category_id is not None else None
        parsed_type_id = int(type_id) if type_id is not None else None
    except (TypeError, ValueError):
        return "missing"
    if not parsed_category_id or not parsed_type_id:
        return "missing"
    return f"{parsed_category_id}/{parsed_type_id}"


def _load_pair_keys(path: Path) -> set[str]:
    data = _load_json(path, default={})
    if not isinstance(data, dict):
        return set()
    pairs = data.get("pairs")
    if not isinstance(pairs, list):
        return set()
    keys: set[str] = set()
    for pair in pairs:
        if not isinstance(pair, dict):
            continue
        key = _pair_key(pair.get("description_category_id"), pair.get("type_id"))
        if key != "missing":
            keys.add(key)
    return keys


def _compact_list(values: list[Any]) -> str:
    return " | ".join(str(value).strip() for value in values if str(value).strip())


def _suggest_search_terms(product_names: list[Any]) -> str:
    terms: list[str] = []
    for name in product_names:
        text = str(name).strip()
        if not text:
            continue
        terms.append(text)
        for part in text.replace(",", " ").split():
            if len(part) >= 4 and part not in terms:
                terms.append(part)
    return " | ".join(terms[:6])


def _summarize_candidates(candidates: list[Any]) -> str:
    summaries: list[str] = []
    for candidate in candidates[:3]:
        if not isinstance(candidate, dict):
            continue
        pair = _pair_key(candidate.get("description_category_id"), candidate.get("type_id"))
        type_name = str(candidate.get("type_name") or "").strip()
        reasons = ",".join(str(item) for item in candidate.get("block_reasons") or [])
        summaries.append(f"{pair} {type_name} [{reasons}]".strip())
    return " | ".join(summaries)


def _current_pair_status(pair_key: str, rejected_keys: set[str], positive_keys: set[str], must_not_record: bool) -> str:
    if pair_key == "missing":
        return "missing_current_pair"
    if pair_key in rejected_keys or must_not_record:
        return "rejected_by_ozon_import"
    if pair_key in positive_keys:
        return "already_positive_evidence"
    return "requires_positive_evidence"


def _row_from_queue_item(index: int, item: dict, rejected_keys: set[str], positive_keys: set[str]) -> dict:
    current_pair = item.get("current_pair") if isinstance(item.get("current_pair"), dict) else {}
    category_id = current_pair.get("description_category_id")
    type_id = current_pair.get("type_id")
    pair_key = _pair_key(category_id, type_id)
    must_not_record = bool(item.get("must_not_record_as_positive_evidence"))
    return {
        "row_id": f"PE-{index:03d}",
        "priority": index,
        "related_run_ids": _compact_list(item.get("related_run_ids") or []),
        "product_names": _compact_list(item.get("product_names") or []),
        "current_description_category_id": "" if category_id is None else category_id,
        "current_type_id": "" if type_id is None else type_id,
        "current_pair_status": _current_pair_status(pair_key, rejected_keys, positive_keys, must_not_record),
        "must_not_record_current_pair": must_not_record or pair_key in rejected_keys,
        "suggested_seller_ui_search_terms": _suggest_search_terms(item.get("product_names") or []),
        "required_evidence": _compact_list(item.get("required_evidence") or []),
        "top_blocked_candidates": _summarize_candidates(item.get("top_blocked_candidates") or []),
        "collected_description_category_id": "",
        "collected_type_id": "",
        "collected_seller_ui_category_path": "",
        "evidence_source": "",
        "checked_at": "",
        "operator_notes": "",
    }


def build_positive_evidence_workbook(
    preflight_dir: Path = DEFAULT_PREFLIGHT_DIR,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    brief_path: Path | None = None,
    output_path: Path | None = None,
    csv_output_path: Path | None = None,
) -> dict:
    """Write read-only JSON and CSV workbooks for manual positive evidence collection."""
    preflight_dir = Path(preflight_dir)
    cache_dir = Path(cache_dir)
    brief_report_path = brief_path or preflight_dir / DEFAULT_BRIEF_NAME
    report_path = output_path or preflight_dir / DEFAULT_OUTPUT_NAME
    csv_path = csv_output_path or preflight_dir / DEFAULT_CSV_NAME
    brief = _load_json(brief_report_path, default={})
    if not isinstance(brief, dict):
        raise ValueError("positive evidence brief must contain a JSON object")

    rejected_keys = _load_pair_keys(cache_dir / DEFAULT_REJECTED_PAIRS_NAME)
    positive_keys = _load_pair_keys(cache_dir / DEFAULT_POSITIVE_PAIRS_NAME)
    queue = [item for item in brief.get("manual_collection_queue") or [] if isinstance(item, dict)]
    rows = [
        _row_from_queue_item(index=index, item=item, rejected_keys=rejected_keys, positive_keys=positive_keys)
        for index, item in enumerate(queue, start=1)
    ]
    blocked_rows = sum(1 for row in rows if row["current_pair_status"] == "rejected_by_ozon_import")
    missing_rows = sum(1 for row in rows if row["current_pair_status"] == "missing_current_pair")
    report = {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "brief_path": str(brief_report_path),
        "output_path": str(report_path),
        "csv_output_path": str(csv_path),
        "target_positive_evidence_input_path": brief.get("target_positive_evidence_input_path"),
        "summary": {
            "workbook_row_count": len(rows),
            "rejected_current_pair_row_count": blocked_rows,
            "missing_current_pair_row_count": missing_rows,
            "already_positive_row_count": sum(
                1 for row in rows if row["current_pair_status"] == "already_positive_evidence"
            ),
            "manual_collection_required": len(rows) > 0,
        },
        "instructions": [
            "Fill only collected_* fields from Seller UI exact path, official metadata, or errors=[] successful import.",
            "Do not copy any row where current_pair_status is rejected_by_ozon_import into positive evidence input.",
            "After collection, transfer verified rows to positive_category_type_pairs_input.json and run validator --write.",
        ],
        "rows": rows,
        "safety_flags": dict(SAFETY_FLAGS),
    }
    _write_json_atomic(report_path, report)
    _write_csv_atomic(csv_path, rows)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--brief-path", type=Path, default=None)
    parser.add_argument("--output-path", type=Path, default=None)
    parser.add_argument("--csv-output-path", type=Path, default=None)
    args = parser.parse_args(argv)
    report = build_positive_evidence_workbook(
        preflight_dir=args.preflight_dir,
        cache_dir=args.cache_dir,
        brief_path=args.brief_path,
        output_path=args.output_path,
        csv_output_path=args.csv_output_path,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "summary": report["summary"],
                "output_path": report["output_path"],
                "csv_output_path": report["csv_output_path"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
