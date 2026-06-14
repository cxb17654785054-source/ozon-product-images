"""Build a read-only recovery packet for the semi-auto guarded dry-run blocker."""
from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


DEFAULT_GAP_REPORT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/guarded_dry_run_candidate_gap_report.json"
)
DEFAULT_READINESS_REPORT = Path(
    "data/listing_preflight/LP-7-20260603121221/lp7_category_type_evidence_readiness_report_read_only.json"
)
DEFAULT_OUTPUT_DIR = Path("data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609")
FORBIDDEN_ACTIONS = [
    "real_publish",
    "price_mutation",
    "stock_mutation",
    "warehouse_mutation",
    "account_setting_mutation",
    "unconfirmed_ozon_write",
    "cookie_token_session_secret_read",
]
ALLOWED_ACTIONS = [
    "read_existing_local_reports",
    "fill_local_category_family_workbook_from_verified_evidence",
    "run_workbook_converter_dry_run",
    "run_listing_preflight_locally",
    "run_operator_acceptance_locally",
]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _candidate_by_product(gap_report: dict[str, Any], product_id: int) -> dict[str, Any]:
    for candidate in gap_report.get("candidates") or []:
        if int(candidate.get("product_id") or 0) == product_id:
            return candidate
    return {}


def _product_id(candidate: dict[str, Any]) -> int | None:
    try:
        parsed = int(candidate.get("product_id") or 0)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _build_family_coverage_plan(
    gap_report: dict[str, Any],
    family_key: str | None,
    calibration_product_id: int,
) -> dict[str, Any]:
    candidates = [item for item in gap_report.get("candidates") or [] if isinstance(item, dict)]
    affected_product_ids: list[int] = []
    category_mapping_blocker_product_ids: list[int] = []
    product_fact_blockers: dict[str, list[str]] = {}
    product_fact_gap_classes = {"price_fact", "weight_fact", "dimension_facts"}

    for candidate in candidates:
        product_id = _product_id(candidate)
        if product_id is None:
            continue
        gap_classes = [str(item) for item in candidate.get("gap_classes") or []]
        if "rejected_category_type_pair" not in gap_classes:
            continue
        affected_product_ids.append(product_id)
        category_mapping_blocker_product_ids.append(product_id)
        fact_blockers = [item for item in gap_classes if item in product_fact_gap_classes]
        if fact_blockers:
            product_fact_blockers[str(product_id)] = fact_blockers

    affected_product_ids = sorted(set(affected_product_ids))
    category_mapping_blocker_product_ids = sorted(set(category_mapping_blocker_product_ids))
    still_needs_product_fact_repair = sorted(int(product_id) for product_id in product_fact_blockers)

    return {
        "goal": "solve_category_mapping_once_for_the_product_family_not_one_sku",
        "family_key": family_key,
        "calibration_product_id": calibration_product_id,
        "affected_product_ids": affected_product_ids,
        "category_mapping_blocker_product_ids": category_mapping_blocker_product_ids,
        "product_fact_blockers": product_fact_blockers,
        "coverage_after_mapping": {
            "category_mapping_fixed_for_product_ids": category_mapping_blocker_product_ids,
            "still_needs_product_fact_repair_product_ids": still_needs_product_fact_repair,
        },
    }


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(text, encoding="utf-8")
    tmp_path.replace(path)


def _markdown(packet: dict[str, Any]) -> str:
    candidate = packet["closest_candidate"]
    workbook = packet["category_type_recovery"]["family_workbook"]
    family_coverage = packet["family_coverage_plan"]
    lines = [
        "# Semi-auto guarded dry-run recovery packet",
        "",
        f"- status: {packet['status']}",
        f"- closest_product_id: {candidate.get('product_id')}",
        f"- family_key: {packet['category_type_recovery']['family_key']}",
        f"- rejected_pair: {packet['category_type_recovery']['rejected_pair']}",
        f"- affected_product_ids: {', '.join(str(item) for item in family_coverage['affected_product_ids'])}",
        f"- next_action: {packet['next_action']}",
        "",
        "## Family coverage plan",
        "",
        f"- goal: {family_coverage['goal']}",
        f"- calibration_product_id: {family_coverage['calibration_product_id']}",
        (
            "- category_mapping_fixed_for_product_ids: "
            f"{', '.join(str(item) for item in family_coverage['category_mapping_blocker_product_ids'])}"
        ),
        (
            "- still_needs_product_fact_repair_product_ids: "
            f"{', '.join(str(item) for item in family_coverage['coverage_after_mapping']['still_needs_product_fact_repair_product_ids'])}"
        ),
        "",
        "## Required evidence",
    ]
    lines.extend(f"- {item}" for item in packet["required_evidence"])
    lines.extend(
        [
            "",
            "## FM-004 fields to fill",
        ]
    )
    lines.extend(f"- {field}" for field in workbook.get("fields_to_fill") or [])
    lines.extend(
        [
            "",
            "## Allowed local actions",
        ]
    )
    lines.extend(f"- {item}" for item in packet["allowed_actions"])
    lines.extend(
        [
            "",
            "## Forbidden actions",
        ]
    )
    lines.extend(f"- {item}" for item in packet["forbidden_actions"])
    lines.extend(
        [
            "",
            "## Validation commands",
        ]
    )
    lines.extend(f"- `{command}`" for command in packet["validation_commands"])
    return "\n".join(lines) + "\n"


def build_recovery_packet(
    gap_report_path: Path = DEFAULT_GAP_REPORT,
    readiness_report_path: Path = DEFAULT_READINESS_REPORT,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, Any]:
    """Write a focused, read-only packet for the next semi-auto recovery step."""
    gap_report = _read_json(gap_report_path)
    readiness_report = _read_json(readiness_report_path)
    closest_product_id = int((gap_report.get("summary") or {}).get("closest_candidate_product_id") or 0)
    closest_candidate = _candidate_by_product(gap_report, closest_product_id)
    family_workbook = readiness_report.get("family_workbook") or {}
    rejected_pairs = [
        f"{pair.get('description_category_id')}/{pair.get('type_id')}"
        for pair in (readiness_report.get("rejected_pair_evidence") or {}).get("matching_current_pairs") or []
    ]
    required_evidence = readiness_report.get("required_next_evidence") or []
    readiness_status = (readiness_report.get("summary") or {}).get("readiness_status")
    packet = {
        "generated_at": _utc_now(),
        "status": "blocked",
        "read_only": True,
        "source_reports": {
            "guarded_dry_run_gap_report": str(gap_report_path),
            "lp7_readiness_report": str(readiness_report_path),
        },
        "acceptance_summary": gap_report.get("summary") or {},
        "closest_candidate": closest_candidate,
        "category_type_recovery": {
            "run_id": readiness_report.get("run_id"),
            "family_key": readiness_report.get("family_key"),
            "readiness_status": readiness_status,
            "can_promote_mapping": bool((readiness_report.get("summary") or {}).get("can_promote_mapping")),
            "blockers": (readiness_report.get("summary") or {}).get("blockers") or [],
            "rejected_pair": rejected_pairs[0] if rejected_pairs else None,
            "family_workbook": family_workbook,
        },
        "family_coverage_plan": _build_family_coverage_plan(
            gap_report=gap_report,
            family_key=readiness_report.get("family_key"),
            calibration_product_id=closest_product_id,
        ),
        "required_evidence": required_evidence,
        "allowed_actions": ALLOWED_ACTIONS,
        "forbidden_actions": FORBIDDEN_ACTIONS,
        "next_action": "collect_one_verified_dog_toy_category_type_pair_then_run_local_converter_dry_run",
        "validation_commands": [
            (
                "C:\\Users\\cxb17\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe "
                "-m pytest tests\\test_semiauto_guarded_dry_run_recovery_packet.py "
                "tests\\test_operator_acceptance_guarded_dry_run_gap_report.py "
                "tests\\test_build_lp7_category_type_evidence_readiness_report.py -q -p no:cacheprovider "
                "--basetemp D:\\ozon\\tmp\\pytest-semiauto-recovery-packet"
            ),
            (
                "C:\\Users\\cxb17\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe "
                "tools\\build_semiauto_guarded_dry_run_recovery_packet.py "
                "--output-dir data\\operator_acceptance\\SEMIAUTO_REACTIVATION_20260609"
            ),
        ],
        "safety_flags": {
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "batch_write_performed": False,
            "seller_backend_browsed": False,
            "api_key_or_cookie_read": False,
            "mapping_write_performed": False,
        },
    }
    json_path = output_dir / "semiauto_guarded_dry_run_recovery_packet.json"
    md_path = output_dir / "semiauto_guarded_dry_run_recovery_packet.md"
    packet["output_paths"] = {"json": str(json_path), "markdown": str(md_path)}
    _write_json_atomic(json_path, packet)
    _write_text_atomic(md_path, _markdown(packet))
    return packet


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gap-report", type=Path, default=DEFAULT_GAP_REPORT)
    parser.add_argument("--readiness-report", type=Path, default=DEFAULT_READINESS_REPORT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    packet = build_recovery_packet(
        gap_report_path=args.gap_report,
        readiness_report_path=args.readiness_report,
        output_dir=args.output_dir,
    )
    print(
        json.dumps(
            {
                "status": packet["status"],
                "closest_product_id": packet["closest_candidate"].get("product_id"),
                "family_key": packet["category_type_recovery"]["family_key"],
                "next_action": packet["next_action"],
                "output_paths": packet["output_paths"],
                "safety_flags": packet["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
