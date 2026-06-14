"""Run the local read-only Ozon daily workflow for Hermes handoff."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.services.ozon_table_upload_adapter import adapt_lp7_table_upload_row
from tools.build_lp7_category_type_evidence_readiness_report import build_readiness_report
from tools.build_ozon_category_type_resolution_batch_report import build_batch_report
from tools.build_ozon_hermes_artifact_audit_report import build_report as build_hermes_audit_report
from tools.validate_lp7_online_table_evidence_intake import build_report as build_evidence_intake_report

DEFAULT_OUTPUT_ROOT = Path("data/daily_ops")
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
    "final_upload_performed": False,
    "mapping_write_performed": False,
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _run_stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _load_json(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _load_json_dict(path: Path) -> dict[str, Any]:
    data = _load_json(path)
    return data if isinstance(data, dict) else {}


def _find_latest_product_preflight(preflight_dir: Path, product_id: int) -> dict[str, Any]:
    matches: list[tuple[float, Path, dict[str, Any]]] = []
    if not preflight_dir.exists():
        return {}
    for report_path in preflight_dir.glob("*/preflight_report.json"):
        report = _load_json_dict(report_path)
        if report.get("product_id") != product_id:
            continue
        matches.append((report_path.stat().st_mtime, report_path.parent, report))
    if not matches:
        return {}
    _, package_dir, report = max(matches, key=lambda item: item[0])
    operational_path = package_dir / "operational_package.json"
    return {
        "run_id": report.get("run_id") or package_dir.name,
        "package_dir": str(package_dir),
        "preflight_report_path": str(package_dir / "preflight_report.json"),
        "operational_package_path": str(operational_path),
        "preflight_report": report,
        "operational_package": _load_json_dict(operational_path),
    }


def _collect_product_preflight_blockers(report: dict[str, Any]) -> list[str]:
    blockers: list[str] = []
    for key in ("blockers", "blocked_reasons"):
        values = report.get(key)
        if isinstance(values, list):
            blockers.extend(str(item) for item in values)
    return _unique(blockers)


def _build_product_daily_workflow(root: Path, out_dir: Path, product_id: int, mode: str) -> dict[str, Any]:
    preflight = _find_latest_product_preflight(root / "data" / "listing_preflight", product_id)
    report_data = preflight.get("preflight_report") if isinstance(preflight.get("preflight_report"), dict) else {}
    operational_package = (
        preflight.get("operational_package") if isinstance(preflight.get("operational_package"), dict) else {}
    )
    manual_selection = operational_package.get("manual_image_selection")
    if not isinstance(manual_selection, dict):
        manual_selection = {
            "recognized": bool(report_data.get("manual_image_selection_recognized")),
            "selected_count": int(report_data.get("manual_image_selection_selected_count") or 0),
            "updated_at": report_data.get("manual_image_selection_updated_at"),
            "path": report_data.get("manual_image_selection_path"),
        }

    preflight_quality_level = report_data.get("quality_level")
    ready_for_dry_run = bool(report_data.get("ready_for_dry_run")) if preflight else False
    blockers = _collect_product_preflight_blockers(report_data)
    if not preflight:
        blockers = [f"no_preflight_report_found_for_product_{product_id}"]
    elif preflight_quality_level == "BLOCKED" and not blockers:
        blockers = ["preflight_quality_level_blocked"]
    elif not ready_for_dry_run and not blockers:
        blockers = ["preflight_not_ready_for_dry_run"]
    human_review_ready = bool(preflight)
    dry_run_ready = bool(preflight and ready_for_dry_run and not blockers)
    listing_continue_ready = dry_run_ready
    candidate_queue = {
        "generated_at": _utc_now(),
        "read_only": True,
        "candidate_queue": [
            {
                "product_id": product_id,
                "preflight_run_id": preflight.get("run_id"),
                "preflight_report_path": preflight.get("preflight_report_path"),
                "manual_image_selection": manual_selection,
                "preflight_quality_level": preflight_quality_level,
                "ready_for_dry_run": ready_for_dry_run,
                "human_review_ready": human_review_ready,
                "dry_run_ready": dry_run_ready,
                "listing_continue_ready": listing_continue_ready,
                "blockers": blockers,
            }
        ],
        "safety_flags": dict(SAFETY_FLAGS),
    }
    blocked_reasons = {
        "generated_at": _utc_now(),
        "blocked": bool(blockers),
        "blockers": blockers,
        "next_action": "review_product_preflight_artifacts",
        "safety_flags": dict(SAFETY_FLAGS),
    }
    artifacts = {
        "candidate_queue": str(out_dir / "candidate_queue.json"),
        "blocked_reasons": str(out_dir / "blocked_reasons.json"),
        "daily_ops_report_json": str(out_dir / "daily_ops_report.json"),
        "daily_ops_report_md": str(out_dir / "daily_ops_report.md"),
    }
    next_manual_actions = (
        ["review_product_preflight_artifacts"]
        if blockers
        else ["review_manual_image_selection_and_continue_local_listing_preflight"]
    )
    report = {
        "success": True,
        "generated_at": _utc_now(),
        "mode": mode,
        "status": "blocked" if blockers else "ready_for_human_review",
        "read_only": True,
        "project_root": str(root),
        "run_id": f"PRODUCT-{product_id}",
        "product_id": product_id,
        "preflight_run_id": preflight.get("run_id"),
        "preflight_quality_level": preflight_quality_level,
        "ready_for_dry_run": ready_for_dry_run,
        "human_review_ready": human_review_ready,
        "dry_run_ready": dry_run_ready,
        "listing_continue_ready": listing_continue_ready,
        "output_dir": str(out_dir),
        "summary": {
            "product_id": product_id,
            "preflight_report_path": preflight.get("preflight_report_path"),
            "operational_package_path": preflight.get("operational_package_path"),
            "manual_image_selection": manual_selection,
        },
        "manual_image_selection": manual_selection,
        "blockers": blockers,
        "next_manual_actions": next_manual_actions,
        "safety_flags": dict(SAFETY_FLAGS),
        "artifacts": artifacts,
    }
    _write_json_atomic(out_dir / "candidate_queue.json", candidate_queue)
    _write_json_atomic(out_dir / "blocked_reasons.json", blocked_reasons)
    _write_json_atomic(out_dir / "daily_ops_report.json", report)
    (out_dir / "daily_ops_report.md").write_text(_build_markdown_report(report), encoding="utf-8")
    return report


def _merge_flags(*flag_sets: dict[str, Any] | None) -> dict[str, bool]:
    merged = dict(SAFETY_FLAGS)
    for flags in flag_sets:
        if not isinstance(flags, dict):
            continue
        for key in merged:
            merged[key] = bool(merged[key] or flags.get(key, False))
    return merged


def _collect_blockers(*reports: dict[str, Any] | None) -> list[str]:
    blockers: list[str] = []
    for report in reports:
        if not isinstance(report, dict):
            continue
        blockers.extend(str(item) for item in report.get("blockers") or [])
        summary = report.get("summary")
        if isinstance(summary, dict):
            blockers.extend(str(item) for item in summary.get("blockers") or [])
        for run in report.get("runs") or []:
            if not isinstance(run, dict):
                continue
            blockers.extend(str(item) for item in run.get("blocking_reasons") or [])
            blockers.extend(str(item) for item in run.get("family_mapping_blocking_reasons") or [])
    return _unique(blockers)


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _build_candidate_queue(batch_report: dict[str, Any]) -> dict[str, Any]:
    runs = [item for item in batch_report.get("runs") or [] if isinstance(item, dict)]
    return {
        "generated_at": _utc_now(),
        "read_only": True,
        "candidate_queue": [
            {
                "run_id": item.get("run_id"),
                "selection_status": item.get("selection_status"),
                "recommended_candidate": item.get("recommended_candidate"),
                "family_mapping_status": item.get("family_mapping_status"),
                "family_key": item.get("family_key"),
                "payload_path": item.get("payload_path"),
                "blockers": _unique(
                    [str(value) for value in item.get("blocking_reasons") or []]
                    + [str(value) for value in item.get("family_mapping_blocking_reasons") or []]
                ),
            }
            for item in runs
        ],
        "safety_flags": dict(SAFETY_FLAGS),
    }


def _build_lp7_draft(project_root: Path, run_id: str) -> dict[str, Any]:
    payload_path = project_root / "data" / "listing_preflight" / run_id / "payload.json"
    facts = _load_json(payload_path) or {}
    if not isinstance(facts, dict):
        facts = {}
    facts.setdefault("family_id", "FM-004")
    facts.setdefault("family_key", "игрушка_собак")
    facts.setdefault("brand", "Нет бренда")
    draft = adapt_lp7_table_upload_row(facts, official_template=None)
    draft["source_payload_path"] = str(payload_path)
    draft["read_only"] = True
    return draft


def _build_markdown_report(report: dict[str, Any]) -> str:
    blockers = report.get("blockers") or []
    safety_flags = report["safety_flags"]
    safety_all_false = all(value is False for value in safety_flags.values())
    lines = [
        "# Ozon Daily Ops Report",
        "",
        f"- run_id: `{report['run_id']}`",
        f"- mode: `{report['mode']}`",
        f"- status: `{report['status']}`",
        f"- generated_at: `{report['generated_at']}`",
        f"- read_only: `{report['read_only']}`",
        "",
        "## Safety",
        f"- all_false: `{safety_all_false}`",
        "- no Ozon write operations were triggered",
    ]
    lines.extend(f"- {key}: `{value}`" for key, value in safety_flags.items())
    if report.get("product_id") is not None:
        manual_selection = report.get("manual_image_selection")
        if not isinstance(manual_selection, dict):
            manual_selection = {}
        lines.extend(
            [
                "",
                "## Product Status",
                f"- product_id: `{report['product_id']}`",
                f"- preflight_run_id: `{report.get('preflight_run_id')}`",
                f"- preflight_quality_level: `{report.get('preflight_quality_level')}`",
                f"- ready_for_dry_run: `{report.get('ready_for_dry_run')}`",
                f"- human_review_ready: `{report.get('human_review_ready')}`",
                f"- dry_run_ready: `{report.get('dry_run_ready')}`",
                f"- listing_continue_ready: `{report.get('listing_continue_ready')}`",
                f"- can_continue: `{bool(report.get('listing_continue_ready')) and safety_all_false}`",
                "",
                "## Manual Image Selection",
                f"- recognized: `{bool(manual_selection.get('recognized'))}`",
                f"- selected_count: `{int(manual_selection.get('selected_count') or 0)}`",
            ]
        )
    lines.extend(["", "## Blocked Reasons"])
    lines.extend(f"- `{item}`" for item in blockers) if blockers else lines.append("- none")
    next_manual_actions = report.get("next_manual_actions") or []
    lines.extend(["", "## Next Manual Actions"])
    lines.extend(f"- `{item}`" for item in next_manual_actions) if next_manual_actions else lines.append("- none")
    lines.extend(["", "## Artifacts"])
    lines.extend(f"- `{value}`" for value in report["artifacts"].values())
    return "\n".join(lines) + "\n"


def build_daily_workflow(
    project_root: Path | str = Path("."),
    output_dir: Path | str | None = None,
    run_id: str | None = None,
    product_id: int | None = None,
    mode: str = "dry-run",
) -> dict[str, Any]:
    """Build local daily workflow artifacts without any Ozon mutation."""
    if mode != "dry-run":
        raise ValueError("run_daily_ozon_workflow only supports dry-run mode")
    if product_id is None and not run_id:
        raise ValueError("run_daily_ozon_workflow requires --product-id or --run-id")

    root = Path(project_root)
    out_dir = Path(output_dir) if output_dir else root / DEFAULT_OUTPUT_ROOT / _run_stamp()
    out_dir.mkdir(parents=True, exist_ok=True)
    if product_id is not None:
        return _build_product_daily_workflow(root, out_dir, product_id, mode)

    preflight_dir = root / "data" / "listing_preflight"
    metadata_dir = root / "data" / "ozon_metadata"
    research_dir = root / "data" / "research"

    batch_report = build_batch_report(
        preflight_dir=preflight_dir,
        cache_dir=metadata_dir,
        output_path=out_dir / "preflight_results" / "category_type_resolution_batch_report_read_only.json",
    )
    readiness_report = build_readiness_report(
        run_id=run_id,
        preflight_dir=preflight_dir,
        cache_dir=metadata_dir,
        output_path=out_dir / "preflight_results" / "lp7_category_type_evidence_readiness_report_read_only.json",
    )
    hermes_report = build_hermes_audit_report(
        project_root=root,
        output_path=out_dir / "preflight_results" / "hermes_artifact_audit_report_read_only.json",
    )
    intake_report = build_evidence_intake_report(
        input_path=research_dir / "lp7_online_table_evidence_intake_template.json",
        output_path=out_dir / "preflight_results" / "lp7_online_table_evidence_intake_report_read_only.json",
    )
    candidate_queue = _build_candidate_queue(batch_report)
    family_review_queue = {
        "generated_at": _utc_now(),
        "read_only": True,
        "family_review_queue": batch_report.get("family_review_queue") or [],
        "safety_flags": dict(SAFETY_FLAGS),
    }
    listing_draft = _build_lp7_draft(root, run_id)

    blockers = _collect_blockers(batch_report, readiness_report, hermes_report, intake_report, listing_draft)
    safety_flags = _merge_flags(
        batch_report.get("safety_flags"),
        readiness_report.get("safety_flags"),
        hermes_report.get("safety_flags"),
        intake_report.get("safety_flags"),
        listing_draft.get("safety_flags"),
    )
    blocked_reasons = {
        "generated_at": _utc_now(),
        "blocked": bool(blockers),
        "blockers": blockers,
        "next_action": "collect_real_online_table_or_official_xls_evidence_for_FM-004",
        "safety_flags": safety_flags,
    }

    artifacts = {
        "candidate_queue": str(out_dir / "candidate_queue.json"),
        "family_review_queue": str(out_dir / "family_review_queue.json"),
        "listing_draft": str(out_dir / "listing_drafts" / "lp7_table_upload_draft.json"),
        "blocked_reasons": str(out_dir / "blocked_reasons.json"),
        "daily_ops_report_json": str(out_dir / "daily_ops_report.json"),
        "daily_ops_report_md": str(out_dir / "daily_ops_report.md"),
    }
    report = {
        "success": True,
        "generated_at": _utc_now(),
        "mode": mode,
        "status": "blocked" if blockers else "ready_for_human_review",
        "read_only": True,
        "project_root": str(root),
        "run_id": run_id,
        "output_dir": str(out_dir),
        "summary": {
            "batch": batch_report.get("summary"),
            "lp7_readiness": readiness_report.get("summary"),
            "hermes_artifact_status": hermes_report.get("status"),
            "evidence_intake_status": intake_report.get("status"),
            "listing_draft_status": listing_draft.get("status"),
        },
        "blockers": blockers,
        "safety_flags": safety_flags,
        "artifacts": artifacts,
    }

    _write_json_atomic(out_dir / "candidate_queue.json", candidate_queue)
    _write_json_atomic(out_dir / "family_review_queue.json", family_review_queue)
    _write_json_atomic(out_dir / "listing_drafts" / "lp7_table_upload_draft.json", listing_draft)
    _write_json_atomic(out_dir / "blocked_reasons.json", blocked_reasons)
    _write_json_atomic(out_dir / "daily_ops_report.json", report)
    (out_dir / "daily_ops_report.md").write_text(_build_markdown_report(report), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", default="dry-run")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--product-id", type=int, default=None)
    parser.add_argument("--project-root", type=Path, default=Path("."))
    args = parser.parse_args(argv)

    report = build_daily_workflow(
        project_root=args.project_root,
        output_dir=args.output_dir,
        run_id=args.run_id,
        product_id=args.product_id,
        mode=args.mode,
    )
    print(
        json.dumps(
            {
                "success": report["success"],
                "status": report["status"],
                "run_id": report.get("run_id"),
                "product_id": report.get("product_id"),
                "preflight_run_id": report.get("preflight_run_id"),
                "output_dir": report["output_dir"],
                "blockers": report["blockers"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
