"""Build a read-only workbook for approving reusable Ozon product-family mappings."""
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

from app.services.ozon_category_family_mapping import SAFETY_FLAGS

DEFAULT_PREFLIGHT_DIR = Path("data/listing_preflight")
DEFAULT_CACHE_DIR = Path("data/ozon_metadata")
DEFAULT_BATCH_REPORT_NAME = "category_type_resolution_batch_report_read_only.json"
DEFAULT_OUTPUT_NAME = "category_family_approval_workbook_read_only.json"
DEFAULT_CSV_NAME = "category_family_approval_workbook_read_only.csv"
CSV_FIELDS = [
    "row_id",
    "priority",
    "family_key",
    "source_family",
    "review_reason",
    "sample_run_ids",
    "sample_payload_paths",
    "required_evidence",
    "collected_description_category_id",
    "collected_type_id",
    "collected_type_name",
    "collected_seller_ui_category_path",
    "evidence_source",
    "checked_at",
    "operator_notes",
]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _load_json(path: Path) -> Any:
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


def _compact_list(values: Any) -> str:
    if not isinstance(values, list):
        return ""
    return " | ".join(str(value).strip() for value in values if str(value).strip())


def _row_from_family_item(index: int, item: dict) -> dict:
    return {
        "row_id": f"FM-{index:03d}",
        "priority": index,
        "family_key": str(item.get("family_key") or "").strip(),
        "source_family": str(item.get("source_family") or item.get("family_key") or "").strip(),
        "review_reason": str(item.get("reason") or "").strip(),
        "sample_run_ids": _compact_list(item.get("run_ids")),
        "sample_payload_paths": _compact_list(item.get("sample_payload_paths")),
        "required_evidence": _compact_list(item.get("required_evidence")),
        "collected_description_category_id": "",
        "collected_type_id": "",
        "collected_type_name": "",
        "collected_seller_ui_category_path": "",
        "evidence_source": "",
        "checked_at": "",
        "operator_notes": "",
    }


def build_approval_workbook(
    batch_report_path: Path | None = None,
    preflight_dir: Path = DEFAULT_PREFLIGHT_DIR,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    output_path: Path | None = None,
    csv_output_path: Path | None = None,
) -> dict:
    """Write one local approval row per family_review_queue item.

    The workbook is a local data-preparation artifact. It does not call Ozon,
    price, stock, warehouse, or batch mutation endpoints.
    """
    preflight_dir = Path(preflight_dir)
    cache_dir = Path(cache_dir)
    source_path = batch_report_path or preflight_dir / DEFAULT_BATCH_REPORT_NAME
    report_path = output_path or cache_dir / DEFAULT_OUTPUT_NAME
    csv_path = csv_output_path or cache_dir / DEFAULT_CSV_NAME
    batch_report = _load_json(source_path)
    if not isinstance(batch_report, dict):
        raise ValueError("category type batch report must contain a JSON object")

    queue = [item for item in batch_report.get("family_review_queue") or [] if isinstance(item, dict)]
    rows = [_row_from_family_item(index=index, item=item) for index, item in enumerate(queue, start=1)]
    source_summary = batch_report.get("summary") if isinstance(batch_report.get("summary"), dict) else {}
    workbook = {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "batch_report_path": str(source_path),
        "output_path": str(report_path),
        "csv_output_path": str(csv_path),
        "summary": {
            "workbook_row_count": len(rows),
            "source_processed_count": int(source_summary.get("processed_count") or 0),
            "source_needs_review_count": int(source_summary.get("needs_review_count") or 0),
            "manual_collection_required": len(rows) > 0,
        },
        "instructions": [
            "Fill collected_* fields once per product family, not once per SKU.",
            "Use only exact Seller UI category path, official metadata, or successful import evidence.",
            "Do not approve category/type pairs rejected by Ozon import evidence.",
            "After collection, convert verified rows into family approval JSON and run approve tool with --write.",
        ],
        "rows": rows,
        "safety_flags": dict(SAFETY_FLAGS),
    }
    _write_json_atomic(report_path, workbook)
    _write_csv_atomic(csv_path, rows)
    return workbook


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--batch-report-path", type=Path, default=None)
    parser.add_argument("--output-path", type=Path, default=None)
    parser.add_argument("--csv-output-path", type=Path, default=None)
    args = parser.parse_args(argv)

    report = build_approval_workbook(
        batch_report_path=args.batch_report_path,
        preflight_dir=args.preflight_dir,
        cache_dir=args.cache_dir,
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
