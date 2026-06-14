"""Build a read-only alternative route report for FM-004 category mapping."""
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

DEFAULT_RUN_ID = "LP-7-20260603121221"
DEFAULT_PREFLIGHT_DIR = Path("data/listing_preflight")
DEFAULT_RESEARCH_DIR = Path("data/research")
DEFAULT_OUTPUT_NAME = "fm004_category_mapping_alternative_report_read_only.json"
REJECTED_PAIR = {
    "description_category_id": 17028968,
    "type_id": 95238,
    "error_code": "description_category_has_no_description_type",
}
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


def _load_json(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _pair(candidate: dict[str, Any]) -> dict[str, int | None]:
    category_id = candidate.get("description_category_id")
    type_id = candidate.get("type_id")
    return {
        "description_category_id": int(category_id) if isinstance(category_id, int | str) and str(category_id).isdigit() else None,
        "type_id": int(type_id) if isinstance(type_id, int | str) and str(type_id).isdigit() else None,
    }


def _is_rejected_pair(pair: dict[str, int | None]) -> bool:
    return (
        pair["description_category_id"] == REJECTED_PAIR["description_category_id"]
        and pair["type_id"] == REJECTED_PAIR["type_id"]
    )


def _block_reasons(candidate: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    validation = candidate.get("category_type_validation") or {}
    if isinstance(validation, dict):
        for key in ("error_code", "import_safety_error_code"):
            if validation.get(key):
                reasons.append(str(validation[key]))
        if validation.get("pair_safe_for_import") is False:
            reasons.append("pair_not_safe_for_import")
    for key in ("semantic_flags", "selection_flags"):
        values = candidate.get(key) or []
        if isinstance(values, list):
            reasons.extend(str(value) for value in values if str(value).startswith("blocked:"))
    pair = _pair(candidate)
    if _is_rejected_pair(pair):
        reasons.append(str(REJECTED_PAIR["error_code"]))
    return list(dict.fromkeys(reasons))


def _candidate_brief(candidate: dict[str, Any]) -> dict[str, Any]:
    pair = _pair(candidate)
    validation = candidate.get("category_type_validation") or {}
    probe = candidate.get("attribute_probe") or {}
    return {
        "description_category_id": pair["description_category_id"],
        "type_id": pair["type_id"],
        "type_name": candidate.get("type_name"),
        "category_path": candidate.get("category_path") or [],
        "category_id_source": candidate.get("category_id_source")
        or (validation.get("category_id_source") if isinstance(validation, dict) else None),
        "pair_safe_for_import": bool(candidate.get("pair_safe_for_import"))
        or bool(validation.get("pair_safe_for_import") if isinstance(validation, dict) else False),
        "attribute_probe_success": bool(probe.get("success")) if isinstance(probe, dict) else False,
        "attribute_count": int(probe.get("attribute_count") or 0) if isinstance(probe, dict) else 0,
        "required_attribute_count": int(probe.get("required_attribute_count") or 0) if isinstance(probe, dict) else 0,
        "block_reasons": _block_reasons(candidate),
    }


def _bucket_candidates(candidates: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    buckets: dict[str, list[dict[str, Any]]] = {
        "template_needed": [],
        "sandbox_import_needed": [],
        "reject_now": [],
    }
    for candidate in candidates:
        brief = _candidate_brief(candidate)
        reasons = set(brief["block_reasons"])
        if _is_rejected_pair(brief):
            buckets["reject_now"].append(brief)
            continue
        if (
            brief.get("category_id_source") == "inherited_parent"
            or "category_id_inherited_from_parent_node" in reasons
            or "pair_not_safe_for_import" in reasons
        ):
            buckets["reject_now"].append(brief)
            continue
        if brief["attribute_probe_success"] and brief["description_category_id"] and brief["type_id"]:
            buckets["sandbox_import_needed"].append(brief)
        else:
            buckets["template_needed"].append(brief)
    return buckets


def build_report(run_id: str, preflight_dir: Path, research_dir: Path) -> dict[str, Any]:
    run_dir = preflight_dir / run_id
    candidate_report = _load_json(run_dir / "pet_category_type_candidates_read_only.json")
    ui_intake_report = _load_json(research_dir / "lp7_dog_toy_ui_path_evidence_intake_report_20260609.json")
    candidates = candidate_report.get("candidates") if isinstance(candidate_report, dict) else []
    candidates = [candidate for candidate in candidates if isinstance(candidate, dict)]
    buckets = _bucket_candidates(candidates)

    bucket_counts = {key: len(value) for key, value in buckets.items()}
    top_buckets = {
        key: sorted(
            value,
            key=lambda item: (
                -int(item.get("attribute_probe_success") is True),
                -int(item.get("required_attribute_count") or 0),
                str(item.get("type_name") or ""),
            ),
        )[:10]
        for key, value in buckets.items()
    }
    recommended_next_route = "route_a_official_dog_toy_xls"
    if bucket_counts["sandbox_import_needed"] > 0:
        recommended_next_route = "route_d_requires_explicit_sandbox_import_authorization"

    return {
        "success": True,
        "status": "blocked",
        "generated_at": _utc_now(),
        "run_id": run_id,
        "family_id": "FM-004",
        "family_key": "игрушка_собак",
        "read_only": True,
        "rejected_pair": REJECTED_PAIR,
        "candidate_source_file": str(run_dir / "pet_category_type_candidates_read_only.json"),
        "candidate_count": len(candidates),
        "bucket_counts": bucket_counts,
        "top_buckets": top_buckets,
        "ui_intake_status": ui_intake_report.get("status") if isinstance(ui_intake_report, dict) else "missing",
        "ui_intake_blockers": ui_intake_report.get("blockers") if isinstance(ui_intake_report, dict) else [],
        "recommended_next_route": recommended_next_route,
        "route_notes": {
            "route_a_official_dog_toy_xls": "highest signal read-only route; needs exact official dog-toy template",
            "route_b_online_table_dynamic_validation": "safe only if final upload is not performed",
            "route_c_metadata_rescan": "this report; metadata alone is not positive import proof",
            "route_d_sandbox_import_validation": "real Ozon write path; requires explicit new authorization",
            "route_e_family_remap": "allowed only when product facts support a non-misleading family",
        },
        "safety_flags": SAFETY_FLAGS,
        "next_actions": [
            "try official dog-toy XLS for the UI path if browser is stable",
            "if no IDs appear, request explicit sandbox validation authorization for top candidates only",
            "keep product 8 price_fact/weight_fact/dimension_facts as separate blockers",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default=DEFAULT_RUN_ID)
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT_DIR)
    parser.add_argument("--research-dir", type=Path, default=DEFAULT_RESEARCH_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_RESEARCH_DIR / DEFAULT_OUTPUT_NAME)
    args = parser.parse_args()

    report = build_report(args.run_id, args.preflight_dir, args.research_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = args.output.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(args.output)
    print(json.dumps({"success": True, "status": report["status"], "output": str(args.output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
