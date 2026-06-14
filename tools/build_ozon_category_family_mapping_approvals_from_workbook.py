"""Convert filled family-mapping workbook rows into local approval JSON files."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.services.ozon_category_family_mapping import DEFAULT_AUTO_MAP_CONFIDENCE, SAFETY_FLAGS, approve_family_mapping

DEFAULT_WORKBOOK_PATH = Path("data/ozon_metadata/category_family_approval_workbook_read_only.json")
DEFAULT_OUTPUT_DIR = Path("data/ozon_metadata/category_family_approval_templates/from_workbook")
DEFAULT_CACHE_DIR = Path("data/ozon_metadata")
_COLLECTED_FIELDS = (
    "collected_description_category_id",
    "collected_type_id",
    "collected_seller_ui_category_path",
    "evidence_source",
    "checked_at",
)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _load_rows(path: Path) -> list[dict]:
    if path.suffix.casefold() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return [dict(row) for row in csv.DictReader(handle)]

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("approval workbook must be a JSON object or CSV table")
    rows = data.get("rows")
    if not isinstance(rows, list):
        raise ValueError("approval workbook JSON must contain rows list")
    return [row for row in rows if isinstance(row, dict)]


def _split_compact(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [part.strip() for part in str(value or "").split("|") if part.strip()]


def _split_category_path(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value or "").strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    return [part.strip() for part in re.split(r"\s*(?:>|\||;)\s*", text) if part.strip()]


def _positive_int(value: Any) -> int | None:
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _has_any_collected_value(row: dict) -> bool:
    return any(str(row.get(field) or "").strip() for field in _COLLECTED_FIELDS)


def _has_all_collected_values(row: dict) -> bool:
    return all(str(row.get(field) or "").strip() for field in _COLLECTED_FIELDS)


def _safe_output_name(family_key: str, index: int) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", family_key).strip(". ")
    return f"{cleaned or f'family_{index:03d}'}.approval.json"


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _approval_from_row(row: dict) -> dict:
    category_id = _positive_int(row.get("collected_description_category_id"))
    type_id = _positive_int(row.get("collected_type_id"))
    return {
        "family_key": str(row.get("family_key") or "").strip(),
        "source_family": str(row.get("source_family") or row.get("family_key") or "").strip(),
        "source_category": str(row.get("source_category") or "").strip(),
        "normalized_keywords": [],
        "description_category_id": category_id,
        "type_id": type_id,
        "type_name": str(row.get("collected_type_name") or "").strip(),
        "seller_ui_category_path": _split_category_path(row.get("collected_seller_ui_category_path")),
        "evidence_source": str(row.get("evidence_source") or "").strip(),
        "checked_at": str(row.get("checked_at") or "").strip(),
        "confidence": DEFAULT_AUTO_MAP_CONFIDENCE,
        "review_reason": str(row.get("review_reason") or "").strip(),
        "sample_run_ids": _split_compact(row.get("sample_run_ids")),
        "sample_payload_paths": _split_compact(row.get("sample_payload_paths")),
        "required_evidence": _split_compact(row.get("required_evidence")),
        "safety_flags": dict(SAFETY_FLAGS),
    }


def build_approvals_from_workbook(
    workbook_path: Path | str = DEFAULT_WORKBOOK_PATH,
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
    write: bool = False,
) -> dict:
    """Validate filled workbook rows and optionally write local approval JSON files.

    This tool does not approve mappings and never calls Ozon. It prepares inputs
    for ``tools/approve_ozon_category_family_mapping.py`` after each complete row
    passes the existing import-safety validator in read-only mode.
    """
    workbook = Path(workbook_path)
    output_path = Path(output_dir)
    cache_path = Path(cache_dir)
    rows = _load_rows(workbook)
    approvals: list[dict] = []
    invalid_rows: list[dict] = []
    skipped_blank_count = 0

    for index, row in enumerate(rows, start=1):
        family_key = str(row.get("family_key") or "").strip()
        if not _has_any_collected_value(row):
            skipped_blank_count += 1
            continue
        if not _has_all_collected_values(row):
            invalid_rows.append(
                {
                    "row_index": index,
                    "family_key": family_key,
                    "error_code": "category_family_workbook_row_incomplete",
                }
            )
            continue

        approval = _approval_from_row(row)
        validation_report = approve_family_mapping(approval, cache_dir=cache_path, write=False)
        if not validation_report.get("success"):
            invalid_rows.append(
                {
                    "row_index": index,
                    "family_key": family_key,
                    "error_code": validation_report.get("error_code") or "category_family_workbook_row_invalid",
                }
            )
            continue
        approvals.append(
            {
                "row_index": index,
                "family_key": validation_report.get("family_key") or family_key,
                "output_path": str(output_path / _safe_output_name(str(validation_report.get("family_key") or family_key), index)),
                "approval": approval,
            }
        )

    success = not invalid_rows
    if success and write:
        for item in approvals:
            _write_json_atomic(Path(item["output_path"]), item["approval"])

    summary = {
        "source_row_count": len(rows),
        "complete_row_count": len(approvals),
        "skipped_blank_row_count": skipped_blank_count,
        "invalid_row_count": len(invalid_rows),
        "approval_file_count": len(approvals) if success else 0,
    }
    return {
        "success": success,
        "generated_at": _utc_now(),
        "read_only": not write,
        "workbook_path": str(workbook),
        "output_dir": str(output_path),
        "summary": summary,
        "approval_files": [
            {"family_key": item["family_key"], "output_path": item["output_path"]} for item in approvals
        ]
        if success
        else [],
        "invalid_rows": invalid_rows,
        "local_template_write_performed": bool(success and write and approvals),
        "safety_flags": dict(SAFETY_FLAGS),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workbook-path", type=Path, default=DEFAULT_WORKBOOK_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    report = build_approvals_from_workbook(
        workbook_path=args.workbook_path,
        output_dir=args.output_dir,
        cache_dir=args.cache_dir,
        write=args.write,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "summary": report["summary"],
                "approval_files": report["approval_files"],
                "invalid_rows": report["invalid_rows"],
                "local_template_write_performed": report["local_template_write_performed"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if report["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
