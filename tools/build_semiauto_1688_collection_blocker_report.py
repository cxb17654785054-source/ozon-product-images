# -*- coding: utf-8 -*-
"""Build a read-only blocker report for semi-auto 1688 candidate collection."""
from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


RUN_DIR = Path("data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609")
DEFAULT_PROBE_REPORT = RUN_DIR / "semiauto_1688_collection_probe_report.json"
DEFAULT_DETAIL_BRIEF = RUN_DIR / "semiauto_1688_detail_page_intake_brief.json"
DEFAULT_VALIDATION_REPORT = RUN_DIR / "semiauto_new_candidate_input_validation_report.json"
DEFAULT_JSON_OUTPUT = RUN_DIR / "semiauto_1688_collection_blocker_report.json"
DEFAULT_MARKDOWN_OUTPUT = RUN_DIR / "semiauto_1688_collection_blocker_report.md"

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
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def _build_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# 1688 Collection Blocker Report",
        "",
        f"Status: {report['status']}",
        f"Decision: {report['decision']}",
        "",
        "What is proven:",
    ]
    for item in report["proven_facts"]:
        lines.append(f"- {item}")
    lines.extend(["", "Do not repeat:"])
    for item in report["do_not_repeat"]:
        lines.append(f"- {item}")
    lines.extend(["", "Recommended route:"])
    for item in report["recommended_next_steps"]:
        lines.append(f"- {item}")
    lines.extend(["", "Validation snapshot:"])
    snapshot = report["validation_snapshot"]
    lines.append(
        f"- status={snapshot['status']}; candidate_count={snapshot['candidate_count']}; "
        f"ready_for_local_import_count={snapshot['ready_for_local_import_count']}; "
        f"blocked_count={snapshot['blocked_count']}"
    )
    lines.append("")
    return "\n".join(lines)


def build_semiauto_1688_collection_blocker_report(
    probe_report_path: Path = DEFAULT_PROBE_REPORT,
    detail_brief_path: Path = DEFAULT_DETAIL_BRIEF,
    validation_report_path: Path = DEFAULT_VALIDATION_REPORT,
    json_output_path: Path = DEFAULT_JSON_OUTPUT,
    markdown_output_path: Path = DEFAULT_MARKDOWN_OUTPUT,
) -> dict[str, Any]:
    """Summarize why 1688 search-page collection is blocked and what route remains."""
    probe = _read_json(probe_report_path)
    detail_brief = _read_json(detail_brief_path)
    validation = _read_json(validation_report_path)

    probe_candidate_count = int(probe.get("candidate_count") or 0)
    ready_slot_count = int(detail_brief.get("ready_slot_count") or 0)
    slot_count = int(detail_brief.get("slot_count") or validation.get("candidate_count") or 0)
    ready_for_import_count = int(validation.get("ready_for_local_import_count") or 0)
    blocked_count = int(validation.get("blocked_count") or 0)

    status = "blocked"
    if ready_for_import_count > 0:
        status = "ready_for_validation_or_import"
    elif ready_slot_count > 0:
        status = "partial_detail_page_facts_collected"

    report = {
        "generated_at": _utc_now(),
        "status": status,
        "read_only": True,
        "decision": "stop_search_page_scraping_and_collect_real_1688_detail_page_facts",
        "source_reports": {
            "probe_report": str(probe_report_path),
            "detail_page_intake_brief": str(detail_brief_path),
            "validation_report": str(validation_report_path),
        },
        "proven_facts": [
            (
                f"1688 search probe parsed {probe_candidate_count} candidates; "
                f"blockers={','.join(probe.get('blockers') or []) or 'none'}"
            ),
            f"detail-page intake has {ready_slot_count}/{slot_count} ready slots",
            (
                f"candidate validation status={validation.get('status', 'unknown')}; "
                f"ready_for_local_import_count={ready_for_import_count}; blocked_count={blocked_count}"
            ),
        ],
        "do_not_repeat": [
            "do not scrape 1688 search result shell pages as product facts",
            "do not fill intake from search snippets or guesses",
            "do not reuse old sample-pool product IDs as new candidates",
            "do not import into SQLite until validation status is ready_for_local_import",
        ],
        "recommended_next_steps": [
            "open real detail.1688.com offer pages in a visible browser or logged-in collection tool",
            (
                "fill semiauto_new_candidate_manual_intake.json with name, category, price_cny, "
                "weight_g, length_cm, width_cm, height_cm, supplier, url_1688, and main_image"
            ),
            "run tools\\merge_semiauto_new_candidate_intake.py",
            "run tools\\validate_semiauto_new_candidate_input.py",
            "only after ready_for_local_import, run tools\\import_semiauto_new_candidates.py",
            "then run tools\\run_operator_acceptance.py against a new output directory",
        ],
        "alternatives_after_two_failed_routes": [
            {
                "route": "manual_detail_page_paste",
                "pros": ["fastest path", "keeps facts auditable", "does not need Ozon access"],
                "cons": ["requires human or browser-visible 1688 detail pages"],
                "recommendation": "recommended_now",
            },
            {
                "route": "1688_logged_in_browser_collector",
                "pros": ["can collect repeated detail-page facts", "best long-term automation path"],
                "cons": ["depends on available browser automation and logged-in 1688 state"],
                "recommendation": "build_or_use_when_browser_control_is_stable",
            },
            {
                "route": "supplier_csv_or_offline_export",
                "pros": ["avoids search-page blocking", "batch-friendly"],
                "cons": ["requires supplier-side export or manual download", "image URLs may still need checking"],
                "recommendation": "fallback_if_browser_collection_remains_blocked",
            },
        ],
        "validation_snapshot": {
            "status": validation.get("status", "unknown"),
            "candidate_count": int(validation.get("candidate_count") or slot_count),
            "ready_for_local_import_count": ready_for_import_count,
            "blocked_count": blocked_count,
        },
        "safety_flags": SAFETY_FLAGS,
    }
    _write_json_atomic(json_output_path, report)
    markdown_output_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_output_path.write_text(_build_markdown(report), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build read-only 1688 collection blocker report.")
    parser.add_argument("--probe-report", type=Path, default=DEFAULT_PROBE_REPORT)
    parser.add_argument("--detail-brief", type=Path, default=DEFAULT_DETAIL_BRIEF)
    parser.add_argument("--validation-report", type=Path, default=DEFAULT_VALIDATION_REPORT)
    parser.add_argument("--json-output", type=Path, default=DEFAULT_JSON_OUTPUT)
    parser.add_argument("--markdown-output", type=Path, default=DEFAULT_MARKDOWN_OUTPUT)
    args = parser.parse_args()
    report = build_semiauto_1688_collection_blocker_report(
        probe_report_path=args.probe_report,
        detail_brief_path=args.detail_brief,
        validation_report_path=args.validation_report,
        json_output_path=args.json_output,
        markdown_output_path=args.markdown_output,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "decision": report["decision"],
                "ready_for_local_import_count": report["validation_snapshot"]["ready_for_local_import_count"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
