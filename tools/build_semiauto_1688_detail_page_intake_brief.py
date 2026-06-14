# -*- coding: utf-8 -*-
"""Build a paste-ready 1688 detail-page intake brief for semi-auto candidate refill."""
from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


DEFAULT_MANUAL_INTAKE = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_manual_intake.json"
)
DEFAULT_PROBE_REPORT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_1688_collection_probe_report.json"
)
DEFAULT_JSON_OUTPUT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_1688_detail_page_intake_brief.json"
)
DEFAULT_MARKDOWN_OUTPUT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_1688_detail_page_intake_brief.md"
)

REQUIRED_FIELDS = [
    "name",
    "category",
    "price_cny",
    "weight_g",
    "length_cm",
    "width_cm",
    "height_cm",
    "supplier",
    "url_1688",
    "main_image",
]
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


def _missing_fields(candidate: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    for field in REQUIRED_FIELDS:
        value = candidate.get(field)
        if value is None or value == "" or value == []:
            missing.append(field)
    return missing


def _build_markdown(brief: dict[str, Any]) -> str:
    lines = [
        "# 1688 Detail Page Intake Brief",
        "",
        f"Status: {brief['status']}",
        f"Slots: {brief['slot_count']}",
        f"Ready slots: {brief['ready_slot_count']}",
        "",
        "What to do:",
        "1. Open real 1688 detail pages, not search result pages.",
        "2. Fill each slot in `semiauto_new_candidate_manual_intake.json`.",
        "3. Leave unknown values empty; the validator must block incomplete rows.",
        "",
        "Required fields per slot:",
        ", ".join(brief["required_fields"]),
        "",
        "Commands after filling:",
        "```powershell",
        brief["merge_command"],
        brief["validation_command"],
        brief["import_command"],
        "```",
        "",
        "Blocked search-page route:",
        brief["search_page_probe_summary"],
        "",
        "Slot checklist:",
    ]
    for item in brief["slot_checklist"]:
        lines.append(
            f"- slot {item['slot']}: target={item['target_keyword_ru']} "
            f"missing={','.join(item['missing_fields']) or 'none'}"
        )
    lines.append("")
    return "\n".join(lines)


def build_semiauto_1688_detail_page_intake_brief(
    manual_intake_path: Path = DEFAULT_MANUAL_INTAKE,
    probe_report_path: Path = DEFAULT_PROBE_REPORT,
    json_output_path: Path = DEFAULT_JSON_OUTPUT,
    markdown_output_path: Path = DEFAULT_MARKDOWN_OUTPUT,
) -> dict[str, Any]:
    """Create a read-only brief that turns the blocked search probe into a detail-page intake task."""
    intake = _read_json(manual_intake_path)
    probe = _read_json(probe_report_path) if probe_report_path.exists() else {}
    slot_checklist = []
    ready_slot_count = 0
    for candidate in intake.get("candidates", []):
        if not isinstance(candidate, dict):
            continue
        missing = _missing_fields(candidate)
        if not missing:
            ready_slot_count += 1
        slot_checklist.append(
            {
                "slot": candidate.get("slot"),
                "target_keyword_ru": candidate.get("target_keyword_ru"),
                "missing_fields": missing,
            }
        )

    probe_status = probe.get("status", "unknown")
    probe_blockers = probe.get("blockers") or []
    probe_summary = (
        f"search probe status={probe_status}; candidate_count={probe.get('candidate_count', 0)}; "
        f"blockers={','.join(probe_blockers) or 'none'}"
    )
    brief = {
        "generated_at": _utc_now(),
        "status": "awaiting_1688_detail_page_facts" if ready_slot_count < len(slot_checklist) else "ready_to_validate",
        "read_only": True,
        "source_manual_intake": str(manual_intake_path),
        "source_probe_report": str(probe_report_path),
        "slot_count": len(slot_checklist),
        "ready_slot_count": ready_slot_count,
        "required_fields": REQUIRED_FIELDS,
        "slot_checklist": slot_checklist,
        "search_page_probe_summary": probe_summary,
        "do_not_collect": [
            "Ozon cookies/tokens/session/API keys/passwords",
            "Ozon write confirmations",
            "1688 search-result snippets without detail-page facts",
            "old sample-pool product IDs",
        ],
        "merge_command": (
            "C:\\Users\\cxb17\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe "
            "tools\\merge_semiauto_new_candidate_intake.py"
        ),
        "validation_command": (
            "C:\\Users\\cxb17\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe "
            "tools\\validate_semiauto_new_candidate_input.py"
        ),
        "import_command": (
            "C:\\Users\\cxb17\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe "
            "tools\\import_semiauto_new_candidates.py"
        ),
        "safety_flags": SAFETY_FLAGS,
    }
    _write_json_atomic(json_output_path, brief)
    markdown_output_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_output_path.write_text(_build_markdown(brief), encoding="utf-8")
    return brief


def main() -> int:
    parser = argparse.ArgumentParser(description="Build read-only 1688 detail-page intake brief.")
    parser.add_argument("--manual-intake", type=Path, default=DEFAULT_MANUAL_INTAKE)
    parser.add_argument("--probe-report", type=Path, default=DEFAULT_PROBE_REPORT)
    parser.add_argument("--json-output", type=Path, default=DEFAULT_JSON_OUTPUT)
    parser.add_argument("--markdown-output", type=Path, default=DEFAULT_MARKDOWN_OUTPUT)
    args = parser.parse_args()
    brief = build_semiauto_1688_detail_page_intake_brief(
        manual_intake_path=args.manual_intake,
        probe_report_path=args.probe_report,
        json_output_path=args.json_output,
        markdown_output_path=args.markdown_output,
    )
    print(
        json.dumps(
            {
                "status": brief["status"],
                "slot_count": brief["slot_count"],
                "ready_slot_count": brief["ready_slot_count"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
