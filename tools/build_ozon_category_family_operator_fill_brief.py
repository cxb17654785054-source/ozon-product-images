"""Build a read-only operator brief for filling reusable family mappings."""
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

DEFAULT_CACHE_DIR = Path("data/ozon_metadata")
DEFAULT_WORKBOOK_NAME = "category_family_approval_workbook_read_only.json"
DEFAULT_REJECTED_PAIRS_NAME = "rejected_category_type_pairs.json"
DEFAULT_OUTPUT_NAME = "category_family_operator_fill_brief_read_only.json"
DEFAULT_MARKDOWN_NAME = "category_family_operator_fill_brief_read_only.md"
COLLECTED_FIELDS = [
    "collected_description_category_id",
    "collected_type_id",
    "collected_seller_ui_category_path",
    "evidence_source",
    "checked_at",
]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _load_rows(path: Path) -> list[dict]:
    if path.suffix.casefold() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return [dict(row) for row in csv.DictReader(handle)]

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("family approval workbook must contain a JSON object or CSV table")
    rows = data.get("rows")
    if not isinstance(rows, list):
        raise ValueError("family approval workbook JSON must contain rows list")
    return [row for row in rows if isinstance(row, dict)]


def _load_rejected_pairs(path: Path) -> list[dict]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return []
    return [pair for pair in data.get("pairs") or [] if isinstance(pair, dict)]


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(text, encoding="utf-8")
    tmp_path.replace(path)


def _split_compact(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [part.strip() for part in str(value or "").split("|") if part.strip()]


def _is_complete(row: dict) -> bool:
    return all(str(row.get(field) or "").strip() for field in COLLECTED_FIELDS)


def _fields_to_fill(row: dict) -> list[str]:
    return [field for field in COLLECTED_FIELDS if not str(row.get(field) or "").strip()]


def _brief_row(row: dict) -> dict:
    sample_run_ids = _split_compact(row.get("sample_run_ids"))
    return {
        "row_id": str(row.get("row_id") or "").strip(),
        "priority": row.get("priority"),
        "family_key": str(row.get("family_key") or "").strip(),
        "source_family": str(row.get("source_family") or row.get("family_key") or "").strip(),
        "sample_run_ids": sample_run_ids,
        "sample_payload_paths": _split_compact(row.get("sample_payload_paths")),
        "required_evidence": _split_compact(row.get("required_evidence")),
        "fields_to_fill": _fields_to_fill(row),
        "is_complete": _is_complete(row),
    }


def _matches_focus(row: dict, focus_run_id: str | None, focus_family_key: str | None) -> bool:
    sample_run_ids = _split_compact(row.get("sample_run_ids"))
    family_key = str(row.get("family_key") or "").strip()
    if focus_run_id and focus_run_id in sample_run_ids:
        return True
    if focus_family_key and focus_family_key == family_key:
        return True
    return False


def _next_local_commands(workbook_path: Path, cache_dir: Path) -> list[str]:
    return [
        (
            "python tools\\build_ozon_category_family_mapping_approvals_from_workbook.py "
            f"--workbook-path {workbook_path} "
            "--output-dir data\\ozon_metadata\\category_family_approval_templates\\from_workbook "
            f"--cache-dir {cache_dir}"
        ),
        (
            "python tools\\build_ozon_category_family_mapping_approvals_from_workbook.py "
            f"--workbook-path {workbook_path} "
            "--output-dir data\\ozon_metadata\\category_family_approval_templates\\from_workbook "
            f"--cache-dir {cache_dir} --write"
        ),
        (
            "python tools\\approve_ozon_category_family_mapping.py "
            "--input <generated_approval_json> --cache-dir data\\ozon_metadata --write"
        ),
    ]


def _markdown(report: dict) -> str:
    lines = [
        "# Ozon family mapping operator fill brief",
        "",
        "## Fill first",
    ]
    focus_rows = report.get("focus_rows") or []
    if not focus_rows:
        lines.append("- No focus row matched. Fill pending rows by priority.")
    for row in focus_rows:
        lines.append(
            f"- {row['row_id']} `{row['family_key']}` runs: {', '.join(row['sample_run_ids'])}"
        )
        lines.append(f"  - Fields: {', '.join(row['fields_to_fill'])}")
    lines.extend(["", "## Rejected pairs"])
    rejected_pairs = report.get("rejected_pairs") or []
    if not rejected_pairs:
        lines.append("- None recorded.")
    for pair in rejected_pairs:
        lines.append(
            "- "
            f"{pair.get('description_category_id')}/{pair.get('type_id')} "
            f"must not be reused; reason: {pair.get('error_code') or 'rejected'}"
        )
    lines.extend(["", "## Commands"])
    for command in report.get("next_local_commands") or []:
        lines.append(f"- `{command}`")
    lines.append("")
    return "\n".join(lines)


def build_operator_fill_brief(
    workbook_path: Path | str | None = None,
    output_path: Path | str | None = None,
    markdown_output_path: Path | str | None = None,
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
    rejected_pairs_path: Path | str | None = None,
    focus_run_id: str | None = "LP-7-20260603121221",
    focus_family_key: str | None = "игрушка_собак",
) -> dict:
    """Write an operator brief for filling family workbook rows.

    This is a local planning artifact. It never calls Ozon and never mutates
    mappings, prices, stock, warehouses, or product batches.
    """
    cache_path = Path(cache_dir)
    workbook = Path(workbook_path) if workbook_path else cache_path / DEFAULT_WORKBOOK_NAME
    report_path = Path(output_path) if output_path else cache_path / DEFAULT_OUTPUT_NAME
    markdown_path = Path(markdown_output_path) if markdown_output_path else cache_path / DEFAULT_MARKDOWN_NAME
    rejected_path = Path(rejected_pairs_path) if rejected_pairs_path else cache_path / DEFAULT_REJECTED_PAIRS_NAME

    rows = _load_rows(workbook)
    brief_rows = [_brief_row(row) for row in rows]
    focus_rows = [
        _brief_row(row)
        for row in rows
        if _matches_focus(row, focus_run_id=focus_run_id, focus_family_key=focus_family_key)
    ]
    pending_rows = [row for row in brief_rows if not row["is_complete"]]
    complete_rows = [row for row in brief_rows if row["is_complete"]]
    rejected_pairs = _load_rejected_pairs(rejected_path)
    report = {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "workbook_path": str(workbook),
        "output_path": str(report_path),
        "markdown_output_path": str(markdown_path),
        "focus_run_id": focus_run_id,
        "focus_family_key": focus_family_key,
        "summary": {
            "source_row_count": len(rows),
            "pending_row_count": len(pending_rows),
            "complete_row_count": len(complete_rows),
            "focus_row_count": len(focus_rows),
            "rejected_pair_count": len(rejected_pairs),
        },
        "fill_rules": [
            "Fill one row per product family, not one row per SKU.",
            "For LP-7, start from family_key=игрушка_собак.",
            "Do not use any pair listed in rejected_pairs.",
            "Only use exact Seller UI category path, official metadata, or successful import evidence.",
        ],
        "focus_rows": focus_rows,
        "pending_rows": pending_rows,
        "rejected_pairs": rejected_pairs,
        "next_local_commands": _next_local_commands(workbook, cache_path),
        "local_template_write_performed": False,
        "safety_flags": dict(SAFETY_FLAGS),
    }
    _write_json_atomic(report_path, report)
    _write_text_atomic(markdown_path, _markdown(report))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--workbook-path", type=Path, default=None)
    parser.add_argument("--output-path", type=Path, default=None)
    parser.add_argument("--markdown-output-path", type=Path, default=None)
    parser.add_argument("--rejected-pairs-path", type=Path, default=None)
    parser.add_argument("--focus-run-id", default="LP-7-20260603121221")
    parser.add_argument("--focus-family-key", default="игрушка_собак")
    args = parser.parse_args(argv)

    report = build_operator_fill_brief(
        workbook_path=args.workbook_path,
        output_path=args.output_path,
        markdown_output_path=args.markdown_output_path,
        cache_dir=args.cache_dir,
        rejected_pairs_path=args.rejected_pairs_path,
        focus_run_id=args.focus_run_id,
        focus_family_key=args.focus_family_key,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "summary": report["summary"],
                "focus_rows": report["focus_rows"],
                "output_path": report["output_path"],
                "markdown_output_path": report["markdown_output_path"],
                "local_template_write_performed": report["local_template_write_performed"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
