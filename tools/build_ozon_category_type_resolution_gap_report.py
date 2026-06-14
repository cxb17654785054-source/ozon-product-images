"""Build a read-only gap report for Ozon category/type resolution."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

DEFAULT_PREFLIGHT_DIR = Path("data/listing_preflight")
DEFAULT_BATCH_REPORT_NAME = "category_type_resolution_batch_report_read_only.json"
DEFAULT_OUTPUT_NAME = "category_type_resolution_gap_report_read_only.json"
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _resolve_path(path_value: Any, base_dir: Path) -> Path | None:
    if not path_value:
        return None
    path = Path(str(path_value))
    if path.is_absolute() or path.exists():
        return path
    resolved = base_dir / path
    if resolved.exists():
        return resolved
    return path


def _count_candidate_block_reasons(resolution_report: dict, counter: Counter[str]) -> list[str]:
    run_reasons: list[str] = []
    candidates = resolution_report.get("top_candidates") or []
    if not isinstance(candidates, list):
        return run_reasons

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        for reason in candidate.get("block_reasons") or []:
            reason_text = str(reason)
            counter[reason_text] += 1
            run_reasons.append(reason_text)
    return list(dict.fromkeys(run_reasons))


def _next_action(status: str, blocking_reasons: list[str], candidate_reasons: list[str]) -> str:
    reasons = set(blocking_reasons) | set(candidate_reasons)
    if status == "missing_payload":
        return "regenerate_local_preflight_package"
    if status == "payload_skipped_by_preflight":
        return "repair_preflight_blockers_before_payload_generation"
    if status == "error":
        return "inspect_resolution_report_error"
    if "no_category_type_candidate_passed_hard_gates" in reasons:
        return "collect_official_positive_import_safe_category_type_evidence"
    if "category_type_pair_rejected_by_ozon_import" in reasons:
        return "do_not_reuse_known_bad_category_type_pair"
    if "category_id_inherited_from_parent_node" in reasons:
        return "collect_exact_type_category_metadata_or_seller_ui_evidence"
    if "missing_positive_import_safety_evidence" in reasons:
        return "collect_official_positive_import_safe_category_type_evidence"
    if "category_type_score_below_threshold" in reasons:
        return "improve_product_facts_or_manual_category_selection"
    return "manual_category_type_review"


def _evidence_gaps(status: str, candidate_reasons: list[str]) -> list[str]:
    gaps: list[str] = []
    if status == "missing_payload":
        gaps.append("payload.json")
    if status == "payload_skipped_by_preflight":
        gaps.append("preflight_blockers")
    if "category_type_pair_rejected_by_ozon_import" in candidate_reasons:
        gaps.append("known_bad_pair_must_not_be_reused")
    if "category_id_inherited_from_parent_node" in candidate_reasons:
        gaps.append("exact_leaf_category_id_or_seller_ui_category_path")
    if "missing_positive_import_safety_evidence" in candidate_reasons:
        gaps.append("positive_import_safety_evidence")
    if "category_type_score_below_threshold" in candidate_reasons:
        gaps.append("stronger_product_to_type_fact_alignment")
    return list(dict.fromkeys(gaps))


def _brief_excerpt(resolution_report: dict) -> dict | None:
    brief = resolution_report.get("manual_category_selection_brief")
    if not isinstance(brief, dict):
        return None
    return {
        "action_required": brief.get("action_required"),
        "product_name": brief.get("product_name"),
        "current_pair": brief.get("current_pair"),
        "required_evidence": brief.get("required_evidence") or [],
        "top_blocked_candidates": (brief.get("top_blocked_candidates") or [])[:3],
    }


def _run_gap_entry(run: dict, preflight_dir: Path, reason_counter: Counter[str]) -> dict:
    status = str(run.get("selection_status") or "unknown")
    blocking_reasons = [str(item) for item in run.get("blocking_reasons") or []]
    resolution_report: dict[str, Any] = {}
    report_path = _resolve_path(run.get("report_path"), preflight_dir.parent)

    if report_path and report_path.exists():
        loaded = _load_json(report_path)
        if isinstance(loaded, dict):
            resolution_report = loaded

    candidate_reasons = _count_candidate_block_reasons(resolution_report, reason_counter)
    entry = {
        "run_id": run.get("run_id"),
        "selection_status": status,
        "blocking_reasons": blocking_reasons,
        "candidate_block_reasons": candidate_reasons,
        "next_action": _next_action(status, blocking_reasons, candidate_reasons),
        "evidence_gaps": _evidence_gaps(status, candidate_reasons),
        "report_path": run.get("report_path"),
        "payload_path": run.get("payload_path"),
        "payload_skipped_path": run.get("payload_skipped_path"),
        "payload_skipped_reason": run.get("payload_skipped_reason"),
        "preflight_blockers": run.get("preflight_blockers") or [],
        "scored_candidate_count": run.get("scored_candidate_count"),
        "passed_candidate_count": run.get("passed_candidate_count"),
    }

    brief = _brief_excerpt(resolution_report)
    if brief:
        entry["manual_category_selection_brief"] = brief
    return entry


def build_gap_report(
    preflight_dir: Path = DEFAULT_PREFLIGHT_DIR,
    batch_report_path: Path | None = None,
    output_path: Path | None = None,
) -> dict:
    preflight_dir = Path(preflight_dir)
    batch_path = batch_report_path or preflight_dir / DEFAULT_BATCH_REPORT_NAME
    batch_report = _load_json(batch_path)
    if not isinstance(batch_report, dict):
        raise ValueError("batch report must contain a JSON object")

    reason_counter: Counter[str] = Counter()
    runs = [
        _run_gap_entry(run, preflight_dir=preflight_dir, reason_counter=reason_counter)
        for run in batch_report.get("runs") or []
        if isinstance(run, dict)
    ]

    report_path = output_path or preflight_dir / DEFAULT_OUTPUT_NAME
    gap_report = {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "batch_report_path": str(batch_path),
        "output_path": str(report_path),
        "batch_summary": batch_report.get("summary") or {},
        "candidate_block_reason_counts": dict(reason_counter),
        "runs": runs,
        "safety_flags": dict(SAFETY_FLAGS),
    }
    _write_json_atomic(report_path, gap_report)
    return gap_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--batch-report-path", type=Path, default=None)
    parser.add_argument("--output-path", type=Path, default=None)
    args = parser.parse_args(argv)

    report = build_gap_report(
        preflight_dir=args.preflight_dir,
        batch_report_path=args.batch_report_path,
        output_path=args.output_path,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "batch_summary": report["batch_summary"],
                "candidate_block_reason_counts": report["candidate_block_reason_counts"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
