"""Run the local read-only Ozon daily workflow for Hermes handoff."""
from __future__ import annotations

import argparse
import copy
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
from tools.build_product_38_ai_decision_proposal import (
    build_approval_decision_ledger as _build_product_38_approval_decision_ledger,
    build_approval_gate as _build_product_38_approval_gate,
    build_proposal as _build_product_38_ai_proposal,
)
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


def _positive_number(value: Any) -> float:
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def _approval_terms(values: list[Any]) -> list[str]:
    return [str(item).replace("needs_human_decision", "approval_required") for item in values]


def _approval_value(value: Any) -> Any:
    if isinstance(value, str):
        return value.replace("needs_human_decision", "approval_required")
    return value


def _build_draft_readiness_status(operational_package: dict[str, Any], preflight_report: dict[str, Any] | None = None) -> dict[str, Any]:
    readiness = operational_package.get("draft_readiness")
    if not isinstance(readiness, dict):
        readiness = {}

    listing_flow_blockers = _approval_terms(list(readiness.get("listing_flow_blockers") or []))

    if not listing_flow_blockers and preflight_report:
        preflight_blockers = preflight_report.get("blockers") if isinstance(preflight_report.get("blockers"), list) else []
        listing_flow_blockers = _extract_listing_flow_blockers_from_preflight_blockers(preflight_blockers)

    listing_flow_ready = bool(readiness.get("listing_flow_ready", readiness.get("safe_for_listing_package_update")))
    if not listing_flow_ready and not listing_flow_blockers and preflight_report:
        listing_flow_blockers = _extract_listing_flow_blockers_from_preflight_blockers(
            preflight_report.get("blockers") if isinstance(preflight_report.get("blockers"), list) else []
        )
        if not listing_flow_blockers:
            listing_flow_ready = False

    return {
        "draft_input_ready": bool(readiness.get("safe_for_preflight_draft_input")),
        "pricing_ready": bool(readiness.get("safe_for_pricing")),
        "market_pricing_ready": bool(readiness.get("market_pricing_ready", readiness.get("safe_for_pricing"))),
        "market_evidence_required_for_listing": bool(readiness.get("market_evidence_required_for_listing")),
        "listing_flow_ready": listing_flow_ready,
        "listing_flow_blockers": listing_flow_blockers,
        "listing_package_update_ready": bool(readiness.get("safe_for_listing_package_update")),
        "market_avg_price_reusable": bool(readiness.get("market_avg_price_valid")),
        "sell_price_rub_status": "ready" if readiness.get("sell_price_rub_ready") else "approval_required",
        "weight_g_status": "needs_confirmation" if readiness.get("weight_needs_confirmation") else "ready",
        "blockers": _approval_terms(list(readiness.get("blockers") or [])),
        "warnings": _approval_terms(list(readiness.get("warnings") or [])),
    }


def _extract_listing_flow_blockers_from_preflight_blockers(preflight_blockers: list[str]) -> list[str]:
    """Extract real listing flow blockers from preflight blockers, excluding market evidence issues.

    Listing flow blockers include:
    - local sell price missing (required for draft, not market evidence)
    - category/type/required attributes incomplete
    - Russian title/description incomplete
    - weight confirmation needed

    NOT listing flow blockers (market evidence issues):
    - stale market_avg_price=300
    - missing search_count/seller_count/conversion_rate
    - fresh market evidence required
    """
    market_evidence_keywords = (
        "market_avg_price",
        "stale_market_avg_price",
        "market evidence",
        "market average",
        "search_count",
        "seller_count",
        "conversion_rate",
    )
    listing_flow_blockers: list[str] = []
    for blocker in preflight_blockers:
        blocker_lower = blocker.lower()
        if any(kw in blocker_lower for kw in market_evidence_keywords):
            continue
        normalized = blocker.replace("needs_human_", "approval_required_").replace("incomplete", "approval_required")
        if "approval_required" not in normalized and "needs" not in blocker_lower:
            normalized = f"approval_required: {blocker}"
        listing_flow_blockers.append(normalized)
    return _approval_terms(listing_flow_blockers)


def build_product_38_ai_decision_proposal(project_root: Path | str = ROOT_DIR) -> dict[str, Any]:
    root = Path(project_root)
    return _build_product_38_ai_proposal(
        attribute_path=root / "data" / "product_38_attribute_draft_v3.md",
        listing_fields_path=root / "data" / "product_38_listing_fields_draft.md",
    )


def _load_product_38_ai_decision_proposal(product_id: int, project_root: Path | str) -> dict[str, Any]:
    if product_id != 38:
        return {}
    try:
        return build_product_38_ai_decision_proposal(project_root)
    except FileNotFoundError:
        return {}


def _build_ai_decision_proposal_status(
    product_id: int,
    project_root: Path | str,
    proposal: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if product_id != 38:
        return {}
    if proposal is None:
        proposal = _load_product_38_ai_decision_proposal(product_id, project_root)
    pricing_recommendation = proposal.get("pricing_recommendation")
    if not isinstance(pricing_recommendation, dict):
        pricing_recommendation = {}

    return {
        "ai_proposal_ready": bool(proposal.get("ai_proposal_ready")),
        "user_approval_required": bool(proposal.get("user_approval_required")),
        "approval_required_for": list(proposal.get("approval_required_for") or []),
        "pricing_recommendation_status": pricing_recommendation.get("status"),
        "forbidden_reuse": list(proposal.get("forbidden_reuse") or []),
        "safe_to_write_db": bool(proposal.get("safe_to_write_db")),
        "safe_to_publish": bool(proposal.get("safe_to_publish")),
        "guarded_dry_run_ready": bool(proposal.get("guarded_dry_run_ready")),
        "publish_allowed": bool(proposal.get("publish_allowed")),
        "db_write_allowed": bool(proposal.get("db_write_allowed")),
        "external_api_allowed": bool(proposal.get("external_api_allowed")),
        "operator_next_step": proposal.get("operator_next_step"),
    }


def _build_approval_gate_status(proposal_status: dict[str, Any], proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    gate = proposal.get("approval_gate")
    if not isinstance(gate, dict):
        gate = _build_product_38_approval_gate(proposal)
    approval_items = gate.get("approval_items") if isinstance(gate.get("approval_items"), list) else []

    def _count_status(status: str) -> int:
        return sum(1 for item in approval_items if isinstance(item, dict) and item.get("status") == status)

    return {
        "approval_required": bool(gate.get("approval_required")),
        "pending_count": _count_status("pending"),
        "blocked_count": _count_status("blocked"),
        "rejected_count": _count_status("rejected"),
        "safe_to_write_db": bool(gate.get("safe_to_write_db")),
        "safe_to_publish": bool(gate.get("safe_to_publish")),
        "can_continue": bool(gate.get("can_continue")),
        "ai_proposal_ready": bool(proposal_status.get("ai_proposal_ready")),
    }


def _build_approval_decision_ledger_status(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    gate = proposal.get("approval_gate")
    if not isinstance(gate, dict):
        gate = _build_product_38_approval_gate(proposal)
    ledger = proposal.get("approval_decision_ledger")
    if not isinstance(ledger, dict):
        ledger = {}
    decisions = ledger.get("decisions") if isinstance(ledger.get("decisions"), list) else []
    normalized_ledger = _build_product_38_approval_decision_ledger(gate, decisions)
    normalized_decisions = normalized_ledger["decisions"]

    def _count_decision(decision: str) -> int:
        return sum(1 for item in normalized_decisions if item.get("decision") == decision)

    stale_rejected_by_decision = any(
        item.get("approval_item_id") == "reject_stale_market_avg_price_300" and item.get("decision") == "reject"
        for item in normalized_decisions
    )
    source_items = gate.get("approval_items") if isinstance(gate.get("approval_items"), list) else []
    stale_rejected_by_gate = any(
        isinstance(item, dict)
        and item.get("id") == "reject_stale_market_avg_price_300"
        and item.get("status") == "rejected"
        for item in source_items
    )

    return {
        "ledger_version": normalized_ledger["ledger_version"],
        "source_approval_gate_version": normalized_ledger["source_approval_gate_version"],
        "decision_count": len(normalized_decisions),
        "approved_count": _count_decision("approve"),
        "rejected_count": _count_decision("reject"),
        "deferred_count": _count_decision("defer"),
        "execution_allowed_count": sum(1 for item in normalized_decisions if item.get("execution_allowed") is True),
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "can_continue": False,
        "stale_market_avg_price_300_rejected": stale_rejected_by_decision or stale_rejected_by_gate,
    }


def _build_auto_approval_gate_status(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    gate = proposal.get("auto_approval_gate")
    if not isinstance(gate, dict):
        return {}
    return {
        "approval_status": gate.get("approval_status"),
        "batch_auto_listing_candidate": bool(gate.get("batch_auto_listing_candidate")),
        "execution_allowed": False,
        "blocking_reasons": list(gate.get("blocking_reasons") or []),
        "review_reasons": list(gate.get("review_reasons") or []),
    }


def _build_image_plan_status(proposal: dict[str, Any], plan_key: str, tasks_key: str) -> dict[str, Any]:
    if not proposal:
        return {}
    plan = proposal.get(plan_key)
    if not isinstance(plan, dict):
        return {}
    tasks = plan.get(tasks_key)
    if not isinstance(tasks, list):
        tasks = []
    return {
        "status": plan.get("status"),
        "execution_allowed": False,
        "task_count": len(tasks),
    }


def _build_image_execution_readiness_gate_status(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    gate = proposal.get("image_execution_readiness_gate")
    if not isinstance(gate, dict):
        return {}
    return {
        "status": gate.get("status"),
        "execution_allowed": False,
        "blocking_reasons": list(gate.get("blocking_reasons") or []),
        "missing_authorizations": list(gate.get("missing_authorizations") or []),
    }


def _build_image_mvp_automation_gap_routing(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    readiness_summary = proposal.get("image_mvp_automation_readiness_summary")
    if not isinstance(readiness_summary, dict):
        return {}
    routing = readiness_summary.get("automation_gap_routing")
    if not isinstance(routing, dict):
        return {}
    return {
        "version": routing.get("version"),
        "routing_mode": routing.get("routing_mode"),
        "routine_human_review_required": bool(routing.get("routine_human_review_required")),
        "gap_codes": list(routing.get("gap_codes") or []),
        "next_machine_action": routing.get("next_machine_action"),
        "image_adapter_preparation_task_map": dict(routing.get("image_adapter_preparation_task_map") or {}),
        "next_machine_action_targets": list(routing.get("next_machine_action_targets") or []),
        "safe_to_proceed_with_planning": bool(routing.get("safe_to_proceed_with_planning")),
        "execution_allowed": False,
    }


def _build_image_adapter_readiness_check(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    check = proposal.get("image_adapter_readiness_check")
    if not isinstance(check, dict):
        return {}
    return {
        "version": check.get("version"),
        "status": check.get("status"),
        "execution_allowed": False,
        "checked_task_count": check.get("checked_task_count", 0),
        "supported_task_count": check.get("supported_task_count", 0),
        "unsupported_tasks": list(check.get("unsupported_tasks") or []),
        "adapter_contract_status": dict(check.get("adapter_contract_status") or {}),
        "task_to_adapter_mapping": dict(check.get("task_to_adapter_mapping") or {}),
        "safe_to_proceed_with_planning": bool(check.get("safe_to_proceed_with_planning")),
        "real_execution_allowed": False,
    }


def _build_image_execution_plan_v2(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    plan = proposal.get("image_execution_plan_v2")
    if not isinstance(plan, dict):
        return {}
    return {
        "version": plan.get("version"),
        "status": plan.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "safe_to_execute": False,
        "safe_to_proceed_with_planning": bool(plan.get("safe_to_proceed_with_planning")),
        "source_plan_status": dict(plan.get("source_plan_status") or {}),
        "execution_sequence": [dict(stage) for stage in plan.get("execution_sequence") or []],
        "blocked_execution_reasons": list(plan.get("blocked_execution_reasons") or []),
        "required_authorizations_before_real_execution": list(
            plan.get("required_authorizations_before_real_execution") or []
        ),
    }


def _build_image_real_execution_dry_run_package(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    package = proposal.get("image_real_execution_dry_run_package")
    if not isinstance(package, dict):
        return {}
    return {
        "version": package.get("version"),
        "status": package.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "safe_to_execute": False,
        "source_plan_version": package.get("source_plan_version"),
        "planned_execution_steps": [
            {
                **dict(step),
                "execution_allowed": False,
                "real_execution_allowed": False,
                "safe_to_execute": False,
            }
            for step in package.get("planned_execution_steps") or []
            if isinstance(step, dict)
        ],
        "required_operator_authorizations": list(
            package.get("required_operator_authorizations") or []
        ),
        "blocked_execution_reasons": list(package.get("blocked_execution_reasons") or []),
        "expected_artifact_contracts": [
            {
                **dict(artifact),
                "execution_allowed": False,
            }
            for artifact in package.get("expected_artifact_contracts") or []
            if isinstance(artifact, dict)
        ],
        "next_machine_action": package.get("next_machine_action"),
    }


def _build_image_autonomous_execution_policy(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    policy = proposal.get("image_autonomous_execution_policy")
    if not isinstance(policy, dict):
        return {}
    return {
        "version": policy.get("version"),
        "status": policy.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "human_intervention_required": False,
        "human_intervention_mode": policy.get("human_intervention_mode"),
        "autonomous_mode": bool(policy.get("autonomous_mode")),
        "machine_can_continue_planning": bool(policy.get("machine_can_continue_planning")),
        "blocked_execution_reasons": list(policy.get("blocked_execution_reasons") or []),
        "exception_triggers": list(policy.get("exception_triggers") or []),
        "next_machine_action": policy.get("next_machine_action"),
    }


def _build_autonomous_image_execution_simulation(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    simulation = proposal.get("autonomous_image_execution_simulation")
    if not isinstance(simulation, dict):
        return {}
    return {
        "version": simulation.get("version"),
        "status": simulation.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "safe_to_execute": False,
        "autonomous_mode": bool(simulation.get("autonomous_mode")),
        "human_intervention_required": False,
        "human_intervention_mode": simulation.get("human_intervention_mode"),
        "simulated_steps": [
            {
                **dict(step),
                "execution_allowed": False,
                "real_execution_allowed": False,
                "safe_to_execute": False,
                "simulated_only": True,
            }
            for step in simulation.get("simulated_steps") or []
            if isinstance(step, dict)
        ],
        "simulation_blockers": list(simulation.get("simulation_blockers") or []),
        "next_machine_action": simulation.get("next_machine_action"),
    }


def _build_autonomous_image_exception_gate(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    gate = proposal.get("autonomous_image_exception_gate")
    if not isinstance(gate, dict):
        return {}
    exceptions = [
        dict(exception)
        for exception in gate.get("exceptions") or []
        if isinstance(exception, dict)
    ]
    has_exceptions = bool(exceptions)
    return {
        "version": gate.get("version"),
        "status": gate.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "safe_to_execute": False,
        "autonomous_mode": bool(gate.get("autonomous_mode", True)),
        "machine_can_continue_planning": bool(gate.get("machine_can_continue_planning"))
        and not has_exceptions,
        "human_intervention_required": bool(gate.get("human_intervention_required"))
        or has_exceptions,
        "human_intervention_mode": gate.get("human_intervention_mode"),
        "exception_count": len(exceptions),
        "exceptions": exceptions,
        "next_machine_action": gate.get("next_machine_action"),
    }


def _build_autonomous_image_execution_manifest(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    manifest = proposal.get("autonomous_image_execution_manifest")
    if not isinstance(manifest, dict):
        return {}
    return {
        "version": manifest.get("version"),
        "status": manifest.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "safe_to_execute": False,
        "autonomous_mode": bool(manifest.get("autonomous_mode", True)),
        "human_intervention_required": bool(manifest.get("human_intervention_required")),
        "human_intervention_mode": manifest.get("human_intervention_mode"),
        "included_components": list(manifest.get("included_components") or []),
        "missing_components": list(manifest.get("missing_components") or []),
        "component_statuses": dict(manifest.get("component_statuses") or {}),
        "component_versions": dict(manifest.get("component_versions") or {}),
        "machine_can_continue_planning": bool(manifest.get("machine_can_continue_planning")),
        "exception_count": int(manifest.get("exception_count") or 0),
        "exceptions": [
            dict(exception)
            for exception in manifest.get("exceptions") or []
            if isinstance(exception, dict)
        ],
        "next_machine_action": manifest.get("next_machine_action"),
    }


def _build_image_output_artifact_contracts(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    contracts = proposal.get("image_output_artifact_contracts")
    if not isinstance(contracts, dict):
        return {}
    artifact_contracts = []
    for contract in contracts.get("artifact_contracts") or []:
        if not isinstance(contract, dict):
            continue
        sanitized_contract = dict(contract)
        sanitized_contract["write_allowed"] = False
        artifact_contracts.append(sanitized_contract)
    return {
        "version": contracts.get("version"),
        "status": contracts.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "write_allowed": False,
        "source_manifest_version": contracts.get("source_manifest_version"),
        "source_manifest_status": contracts.get("source_manifest_status"),
        "artifact_contracts": artifact_contracts,
        "contract_count": int(contracts.get("contract_count") or len(artifact_contracts)),
        "next_machine_action": contracts.get("next_machine_action"),
    }


def _build_image_output_manifest_schema(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    manifest_schema = proposal.get("image_output_manifest_schema")
    if not isinstance(manifest_schema, dict):
        return {}
    schema_sections = {}
    for section_name, section_schema in (manifest_schema.get("manifest_schema") or {}).items():
        if not isinstance(section_name, str) or not isinstance(section_schema, dict):
            continue
        sanitized_section = dict(section_schema)
        sanitized_section["write_allowed"] = False
        schema_sections[section_name] = sanitized_section
    return {
        "version": manifest_schema.get("version"),
        "status": manifest_schema.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "write_allowed": False,
        "source_contract_version": manifest_schema.get("source_contract_version"),
        "source_contract_status": manifest_schema.get("source_contract_status"),
        "manifest_schema": schema_sections,
        "required_sections": list(manifest_schema.get("required_sections") or []),
        "downstream_consumers": list(manifest_schema.get("downstream_consumers") or []),
        "next_machine_action": manifest_schema.get("next_machine_action"),
    }


def _build_listing_image_payload_schema(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    listing_payload_schema = proposal.get("listing_image_payload_schema")
    if not isinstance(listing_payload_schema, dict):
        return {}
    sanitized_payload_sections = {}
    for section_name, section_schema in (
        listing_payload_schema.get("payload_schema") or {}
    ).items():
        if not isinstance(section_name, str) or not isinstance(section_schema, dict):
            continue
        sanitized_section = dict(section_schema)
        sanitized_section["payload_write_allowed"] = False
        sanitized_payload_sections[section_name] = sanitized_section
    return {
        "version": listing_payload_schema.get("version"),
        "status": listing_payload_schema.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "payload_write_allowed": False,
        "source_manifest_version": listing_payload_schema.get("source_manifest_version"),
        "source_manifest_status": listing_payload_schema.get("source_manifest_status"),
        "payload_schema": sanitized_payload_sections,
        "required_payload_sections": list(
            listing_payload_schema.get("required_payload_sections") or []
        ),
        "downstream_consumers": list(
            listing_payload_schema.get("downstream_consumers") or []
        ),
        "next_machine_action": listing_payload_schema.get("next_machine_action"),
    }


def _build_image_payload_preflight_check(proposal: dict[str, Any]) -> dict[str, Any]:
    if not proposal:
        return {}
    preflight_check = proposal.get("image_payload_preflight_check")
    if not isinstance(preflight_check, dict):
        return {}
    section_checks = {}
    for section_name, section_check in (
        preflight_check.get("section_checks") or {}
    ).items():
        if not isinstance(section_name, str) or not isinstance(section_check, dict):
            continue
        sanitized_check = dict(section_check)
        sanitized_check["payload_write_allowed"] = False
        section_checks[section_name] = sanitized_check
    return {
        "version": preflight_check.get("version"),
        "status": preflight_check.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "payload_write_allowed": False,
        "preflight_passed": preflight_check.get("preflight_passed") is True,
        "missing_sections": list(preflight_check.get("missing_sections") or []),
        "section_checks": section_checks,
        "blocked_reasons": list(preflight_check.get("blocked_reasons") or []),
        "next_machine_action": preflight_check.get("next_machine_action"),
    }


def _build_guarded_listing_image_payload_preview(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    if not proposal:
        return {}
    payload_preview_input = proposal.get("guarded_listing_image_payload_preview")
    if not isinstance(payload_preview_input, dict):
        return {}
    payload_preview = {}
    for section_name, section_preview in (
        payload_preview_input.get("payload_preview") or {}
    ).items():
        if not isinstance(section_name, str) or not isinstance(section_preview, dict):
            continue
        sanitized_preview = dict(section_preview)
        sanitized_preview["payload_write_allowed"] = False
        sanitized_preview["upload_allowed"] = False
        payload_preview[section_name] = sanitized_preview
    return {
        "version": payload_preview_input.get("version"),
        "status": payload_preview_input.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "payload_write_allowed": False,
        "upload_allowed": False,
        "preflight_passed": payload_preview_input.get("preflight_passed") is True,
        "payload_preview": payload_preview,
        "blocked_reasons": list(payload_preview_input.get("blocked_reasons") or []),
        "next_machine_action": payload_preview_input.get("next_machine_action"),
    }


def _build_image_payload_to_preflight_bridge(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    if not proposal:
        return {}
    bridge_input = proposal.get("image_payload_to_preflight_bridge")
    if not isinstance(bridge_input, dict):
        return {}
    preflight_image_section_preview = {}
    for section_name, section_preview in (
        bridge_input.get("preflight_image_section_preview") or {}
    ).items():
        if not isinstance(section_name, str) or not isinstance(section_preview, dict):
            continue
        sanitized_preview = dict(section_preview)
        sanitized_preview["payload_write_allowed"] = False
        sanitized_preview["preflight_write_allowed"] = False
        preflight_image_section_preview[section_name] = sanitized_preview
    return {
        "version": bridge_input.get("version"),
        "status": bridge_input.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "payload_write_allowed": False,
        "preflight_write_allowed": False,
        "bridge_ready": bridge_input.get("bridge_ready") is True,
        "preflight_image_section_preview": preflight_image_section_preview,
        "blocked_reasons": list(bridge_input.get("blocked_reasons") or []),
        "next_machine_action": bridge_input.get("next_machine_action"),
    }


def _build_image_preflight_integration_check(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    if not proposal:
        return {}
    integration_input = proposal.get("image_preflight_integration_check")
    if not isinstance(integration_input, dict):
        return {}
    section_checks = {}
    for section_name, section_check in (
        integration_input.get("section_checks") or {}
    ).items():
        if not isinstance(section_name, str) or not isinstance(section_check, dict):
            continue
        sanitized_check = dict(section_check)
        sanitized_check["payload_write_allowed"] = False
        sanitized_check["preflight_write_allowed"] = False
        sanitized_check["preflight_execution_allowed"] = False
        section_checks[section_name] = sanitized_check
    return {
        "version": integration_input.get("version"),
        "status": integration_input.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "preflight_execution_allowed": False,
        "integration_ready": integration_input.get("integration_ready") is True,
        "required_preflight_sections": list(
            integration_input.get("required_preflight_sections") or []
        ),
        "section_checks": section_checks,
        "blocked_reasons": list(integration_input.get("blocked_reasons") or []),
        "next_machine_action": integration_input.get("next_machine_action"),
    }


def _build_image_preflight_compatibility_summary(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    if not proposal:
        return {}
    summary_input = proposal.get("image_preflight_compatibility_summary")
    if not isinstance(summary_input, dict):
        return {}
    component_statuses = {}
    for component_name, component_status in (
        summary_input.get("component_statuses") or {}
    ).items():
        if not isinstance(component_name, str) or not isinstance(component_status, dict):
            continue
        component_statuses[component_name] = dict(component_status)
    return {
        "version": summary_input.get("version"),
        "status": summary_input.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "preflight_execution_allowed": False,
        "payload_write_allowed": False,
        "compatibility_ready": summary_input.get("compatibility_ready") is True,
        "component_statuses": component_statuses,
        "blocked_reasons": list(summary_input.get("blocked_reasons") or []),
        "next_machine_action": summary_input.get("next_machine_action"),
    }


def _build_image_mvp_autonomous_readiness_summary(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    if not proposal:
        return {}
    summary_input = proposal.get("image_mvp_autonomous_readiness_summary")
    if not isinstance(summary_input, dict):
        return {}
    component_statuses = {}
    for component_name, component_status in (
        summary_input.get("component_statuses") or {}
    ).items():
        if not isinstance(component_name, str) or not isinstance(component_status, dict):
            continue
        component_statuses[component_name] = dict(component_status)
    return {
        "version": summary_input.get("version"),
        "status": summary_input.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "autonomous_mode": summary_input.get("autonomous_mode") is True,
        "human_intervention_required": False,
        "schema_ready": summary_input.get("schema_ready") is True,
        "planning_ready": summary_input.get("planning_ready") is True,
        "preflight_compatibility_ready": (
            summary_input.get("preflight_compatibility_ready") is True
        ),
        "component_statuses": component_statuses,
        "blocked_reasons": list(summary_input.get("blocked_reasons") or []),
        "next_machine_action": summary_input.get("next_machine_action"),
    }


def _build_image_mvp_completion_report(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    if not proposal:
        return {}
    report_input = proposal.get("image_mvp_completion_report")
    if not isinstance(report_input, dict):
        return {}
    next_phase = report_input.get("next_phase")
    if not isinstance(next_phase, dict):
        next_phase = {}
    return {
        "version": report_input.get("version"),
        "status": report_input.get("status"),
        "goal": report_input.get("goal"),
        "completed_components": list(report_input.get("completed_components") or []),
        "autonomous_schema_ready": (
            report_input.get("autonomous_schema_ready") is True
        ),
        "preflight_compatible": report_input.get("preflight_compatible") is True,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "human_intervention_required": False,
        "execution_blocked_reasons": list(
            report_input.get("execution_blocked_reasons") or []
        ),
        "missing_adapter_implementations": list(
            report_input.get("missing_adapter_implementations") or []
        ),
        "next_phase": dict(next_phase),
    }


def _build_real_adapter_implementation_authorization_gate(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    if not proposal:
        return {}
    gate_input = proposal.get("real_adapter_implementation_authorization_gate")
    if not isinstance(gate_input, dict):
        return {}
    return {
        "version": gate_input.get("version"),
        "status": gate_input.get("status"),
        "phase": gate_input.get("phase"),
        "authorization_required": gate_input.get("authorization_required") is True,
        "explicit_authorization_present": False,
        "implementation_allowed": False,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "human_intervention_required": False,
        "blocked_reasons": list(gate_input.get("blocked_reasons") or []),
        "allowed_scope_after_authorization": list(
            gate_input.get("allowed_scope_after_authorization") or []
        ),
        "forbidden_scope": list(gate_input.get("forbidden_scope") or []),
    }


def _build_goal_image_mvp_phase_boundary_report(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    if not proposal:
        return {}
    report_input = proposal.get("goal_image_mvp_phase_boundary_report")
    if not isinstance(report_input, dict):
        return {}
    phase_boundary = report_input.get("phase_boundary")
    if not isinstance(phase_boundary, dict):
        phase_boundary = {}
    safety_summary = report_input.get("safety_summary")
    if not isinstance(safety_summary, dict):
        safety_summary = {}
    return {
        "version": report_input.get("version"),
        "goal": report_input.get("goal"),
        "status": report_input.get("status"),
        "schema_phase_complete": report_input.get("schema_phase_complete") is True,
        "planning_phase_complete": report_input.get("planning_phase_complete") is True,
        "preflight_phase_complete": report_input.get("preflight_phase_complete") is True,
        "passthrough_phase_complete": report_input.get("passthrough_phase_complete") is True,
        "autonomous_schema_ready": report_input.get("autonomous_schema_ready") is True,
        "real_adapter_phase_status": report_input.get("real_adapter_phase_status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "implementation_allowed": False,
        "human_intervention_required": False,
        "phase_boundary": {
            "current_phase": phase_boundary.get("current_phase"),
            "next_phase": phase_boundary.get("next_phase"),
            "next_phase_allowed_now": False,
            "requires_explicit_authorization": (
                phase_boundary.get("requires_explicit_authorization") is True
            ),
            "requires_second_gate_before_real_provider_execution": (
                phase_boundary.get("requires_second_gate_before_real_provider_execution")
                is True
            ),
        },
        "completed_contracts": list(report_input.get("completed_contracts") or []),
        "blocked_capabilities": list(report_input.get("blocked_capabilities") or []),
        "safety_summary": {
            "schema_only": safety_summary.get("schema_only") is True,
            "contract_only": safety_summary.get("contract_only") is True,
            "daily_passthrough_only": True,
            "real_execution_blocked": True,
        },
    }


def _build_mock_image_adapter_validation_report(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    """Passthrough mock adapter validation report from proposal with sanitize."""
    if not proposal:
        return {}
    report_input = proposal.get("mock_image_adapter_validation_report")
    if not isinstance(report_input, dict):
        return {}
    validation_summary = report_input.get("validation_summary")
    if not isinstance(validation_summary, dict):
        validation_summary = {}
    return {
        "version": report_input.get("version"),
        "status": report_input.get("status"),
        "execution_allowed": False,
        "real_execution_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "validated_adapter_count": int(report_input.get("validated_adapter_count") or 0),
        "failed_adapter_count": int(report_input.get("failed_adapter_count") or 0),
        "validated_adapters": list(report_input.get("validated_adapters") or []),
        "failed_adapters": list(report_input.get("failed_adapters") or []),
        "validation_summary": {
            "all_adapters_have_boundary_contracts": (
                validation_summary.get("all_adapters_have_boundary_contracts") is True
            ),
            "all_adapters_have_output_sample_contracts": (
                validation_summary.get("all_adapters_have_output_sample_contracts") is True
            ),
            "ready_for_mock_adapter_validation": (
                validation_summary.get("ready_for_mock_adapter_validation") is True
            ),
            "ready_for_real_execution": False,
        },
        "real_execution_blockers": list(report_input.get("real_execution_blockers") or []),
        "blocked_capabilities": list(report_input.get("blocked_capabilities") or []),
    }


def _build_mock_adapter_contract_readiness_closure_report(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    """Passthrough mock adapter contract readiness closure from proposal with sanitize."""
    if not proposal:
        return {}
    report_input = proposal.get("mock_adapter_contract_readiness_closure_report")
    if not isinstance(report_input, dict):
        return {}
    closure_checks = report_input.get("closure_checks")
    if not isinstance(closure_checks, dict):
        closure_checks = {}
    return {
        "version": report_input.get("version"),
        "status": report_input.get("status"),
        "contract_chain_complete": report_input.get("contract_chain_complete") is True,
        "mock_validation_complete": report_input.get("mock_validation_complete") is True,
        "daily_passthrough_complete": report_input.get("daily_passthrough_complete") is True,
        "ready_for_mock_adapter_validation": (
            report_input.get("ready_for_mock_adapter_validation") is True
        ),
        "ready_for_real_adapter_implementation": False,
        "ready_for_real_execution": False,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "validated_adapter_count": int(report_input.get("validated_adapter_count") or 0),
        "failed_adapter_count": int(report_input.get("failed_adapter_count") or 0),
        "failed_adapters": list(report_input.get("failed_adapters") or []),
        "next_required_authorization": report_input.get("next_required_authorization"),
        "real_adapter_implementation_allowed": False,
        "closure_checks": {
            "phase_boundary_report_present": (
                closure_checks.get("phase_boundary_report_present") is True
            ),
            "contract_bundle_present": (
                closure_checks.get("contract_bundle_present") is True
            ),
            "validation_report_present": (
                closure_checks.get("validation_report_present") is True
            ),
            "validation_failed_adapter_count_zero": (
                closure_checks.get("validation_failed_adapter_count_zero") is True
            ),
            "daily_passthrough_expected": (
                closure_checks.get("daily_passthrough_expected") is True
            ),
            "real_adapter_gate_blocks_execution": (
                closure_checks.get("real_adapter_gate_blocks_execution") is True
            ),
        },
        "missing_artifacts": list(report_input.get("missing_artifacts") or []),
        "blockers": list(report_input.get("blockers") or []),
    }


def _build_real_adapter_implementation_authorization_plan(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    """Passthrough real adapter implementation authorization plan with sanitize."""
    if not proposal:
        return {}
    plan_input = proposal.get("real_adapter_implementation_authorization_plan")
    if not isinstance(plan_input, dict):
        return {}
    sanitized_candidates: list[dict[str, Any]] = []
    for candidate in plan_input.get("adapter_implementation_candidates") or []:
        if not isinstance(candidate, dict):
            continue
        sanitized_candidates.append(
            {
                "adapter_name": candidate.get("adapter_name"),
                "contract_status": candidate.get("contract_status"),
                "implementation_status": "NOT_STARTED",
                "implementation_allowed": False,
                "execution_allowed": False,
            }
        )
    return {
        "version": plan_input.get("version"),
        "status": plan_input.get("status"),
        "mock_contract_chain_closed": (
            plan_input.get("mock_contract_chain_closed") is True
        ),
        "mock_validation_passed": plan_input.get("mock_validation_passed") is True,
        "ready_for_real_adapter_implementation_planning": (
            plan_input.get("ready_for_real_adapter_implementation_planning") is True
        ),
        "ready_for_real_adapter_implementation": False,
        "ready_for_real_execution": False,
        "real_adapter_implementation_allowed": False,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "authorization_required_before_implementation": list(
            plan_input.get("authorization_required_before_implementation") or []
        ),
        "adapter_implementation_candidates": sanitized_candidates,
        "blocked_until_authorized": list(
            plan_input.get("blocked_until_authorized") or []
        ),
        "next_required_authorization": plan_input.get("next_required_authorization"),
        "planning_only": True,
        "implementation_started": False,
        "real_adapter_code_created": False,
        "authorization_gate_blocks_implementation": (
            plan_input.get("authorization_gate_blocks_implementation") is True
        ),
    }


def _build_goal_image_mvp_final_planning_state_report(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    """Passthrough final planning state report from proposal with sanitize."""
    if not proposal:
        return {}
    report_input = proposal.get("goal_image_mvp_final_planning_state_report")
    if not isinstance(report_input, dict):
        return {}
    final_state = report_input.get("final_state")
    if not isinstance(final_state, dict):
        final_state = {}
    return {
        "version": report_input.get("version"),
        "status": report_input.get("status"),
        "planning_complete": report_input.get("planning_complete") is True,
        "phase_boundary_complete": report_input.get("phase_boundary_complete") is True,
        "mock_contract_chain_closed": (
            report_input.get("mock_contract_chain_closed") is True
        ),
        "mock_validation_complete": (
            report_input.get("mock_validation_complete") is True
        ),
        "daily_visibility_complete": (
            report_input.get("daily_visibility_complete") is True
        ),
        "real_adapter_implementation_planning_visible": (
            report_input.get("real_adapter_implementation_planning_visible") is True
        ),
        "ready_for_mock_adapter_validation": (
            report_input.get("ready_for_mock_adapter_validation") is True
        ),
        "ready_for_real_adapter_implementation_planning": (
            report_input.get("ready_for_real_adapter_implementation_planning") is True
        ),
        "ready_for_real_adapter_implementation": False,
        "ready_for_real_execution": False,
        "real_adapter_implementation_allowed": False,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "final_state": {
            "goal_image_mvp_planning": final_state.get("goal_image_mvp_planning"),
            "mock_adapter_contract_chain": final_state.get(
                "mock_adapter_contract_chain"
            ),
            "daily_visibility": final_state.get("daily_visibility"),
            "real_adapter_implementation": "NOT_AUTHORIZED",
            "real_image_execution": "BLOCKED",
        },
        "completed_artifacts": list(report_input.get("completed_artifacts") or []),
        "blocked_until_authorized": list(
            report_input.get("blocked_until_authorized") or []
        ),
        "next_required_authorization": report_input.get("next_required_authorization"),
        "final_planning_state_locked": (
            report_input.get("final_planning_state_locked") is True
        ),
        "implementation_started": False,
        "real_adapter_code_created": False,
        "planning_only": True,
    }


def _build_product_38_listing_readiness_reconciliation_report(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    """Passthrough Product 38 listing reconciliation from proposal with sanitize."""
    if not proposal:
        return {}
    report_input = proposal.get("product_38_listing_readiness_reconciliation_report")
    if not isinstance(report_input, dict):
        return {}
    reconciliation_items = report_input.get("reconciliation_items")
    if not isinstance(reconciliation_items, dict):
        reconciliation_items = {}
    sanitized_items = copy.deepcopy(reconciliation_items)
    guarded_dry_run = sanitized_items.get("guarded_dry_run")
    if isinstance(guarded_dry_run, dict):
        guarded_dry_run["real_execution_allowed"] = False
    operator_review_export = sanitized_items.get("operator_review_export")
    if isinstance(operator_review_export, dict):
        operator_review_export["record_only"] = True
    image_mvp = sanitized_items.get("image_mvp")
    if isinstance(image_mvp, dict):
        image_mvp["real_image_execution_allowed"] = False

    return {
        "version": report_input.get("version"),
        "status": report_input.get("status"),
        "product_id": report_input.get("product_id"),
        "pricing_reconciled": report_input.get("pricing_reconciled") is True,
        "content_reconciled": report_input.get("content_reconciled") is True,
        "category_attributes_reconciled": (
            report_input.get("category_attributes_reconciled") is True
        ),
        "guarded_dry_run_available": (
            report_input.get("guarded_dry_run_available") is True
        ),
        "operator_review_export_available": (
            report_input.get("operator_review_export_available") is True
        ),
        "image_final_planning_state_locked": (
            report_input.get("image_final_planning_state_locked") is True
        ),
        "ready_for_operator_review": (
            report_input.get("ready_for_operator_review") is True
        ),
        "ready_for_publish": False,
        "ready_for_real_execution": False,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "ozon_publish_allowed": False,
        "db_write_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "reconciliation_items": sanitized_items,
        "remaining_authorizations_before_publish": list(
            report_input.get("remaining_authorizations_before_publish") or []
        ),
        "blocked_until_authorized": list(
            report_input.get("blocked_until_authorized") or []
        ),
        "planning_only": True,
        "record_only": True,
    }


def _build_product_38_publish_authorization_boundary_report(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    """Passthrough Product 38 publish boundary from proposal with sanitize."""
    if not proposal:
        return {}
    report_input = proposal.get("product_38_publish_authorization_boundary_report")
    if not isinstance(report_input, dict):
        return {}
    boundaries = report_input.get("authorization_boundaries")
    if not isinstance(boundaries, dict):
        boundaries = {}
    sanitized_boundaries = copy.deepcopy(boundaries)
    operator_review = sanitized_boundaries.get("operator_review")
    if isinstance(operator_review, dict):
        operator_review["allowed"] = report_input.get("ready_for_operator_review") is True
        operator_review["record_only"] = True
    for boundary_name in (
        "db_write",
        "ozon_publish",
        "image_execution",
        "real_adapter_execution",
    ):
        boundary = sanitized_boundaries.get(boundary_name)
        if isinstance(boundary, dict):
            boundary["allowed"] = False

    return {
        "version": report_input.get("version"),
        "status": report_input.get("status"),
        "product_id": report_input.get("product_id"),
        "ready_for_operator_review": (
            report_input.get("ready_for_operator_review") is True
        ),
        "ready_for_publish": False,
        "ready_for_real_execution": False,
        "publish_authorization_required": True,
        "db_write_authorization_required": True,
        "ozon_publish_authorization_required": True,
        "image_execution_authorization_required": True,
        "real_adapter_execution_authorization_required": True,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "ozon_publish_allowed": False,
        "db_write_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "real_adapter_execution_allowed": False,
        "human_intervention_required": False,
        "authorization_boundaries": sanitized_boundaries,
        "required_explicit_authorizations": list(
            report_input.get("required_explicit_authorizations") or []
        ),
        "blocked_until_authorized": list(
            report_input.get("blocked_until_authorized") or []
        ),
        "planning_only": True,
        "record_only": True,
    }


def _build_product_38_operator_review_packet_final(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    """Passthrough Product 38 final operator packet from proposal with sanitize."""
    if not proposal:
        return {}
    report_input = proposal.get("product_38_operator_review_packet_final")
    if not isinstance(report_input, dict):
        return {}
    summary = report_input.get("operator_review_summary")
    if not isinstance(summary, dict):
        summary = {}
    sanitized_summary = copy.deepcopy(summary)
    guarded_dry_run = sanitized_summary.get("guarded_dry_run")
    if isinstance(guarded_dry_run, dict):
        guarded_dry_run["record_only"] = True
    operator_review_export = sanitized_summary.get("operator_review_export")
    if isinstance(operator_review_export, dict):
        operator_review_export["record_only"] = True
    image_mvp = sanitized_summary.get("image_mvp")
    if isinstance(image_mvp, dict):
        image_mvp["real_image_execution_allowed"] = False
    publish_boundary = sanitized_summary.get("publish_boundary")
    if isinstance(publish_boundary, dict):
        publish_boundary["ready_for_publish"] = False
        publish_boundary["ozon_publish_allowed"] = False
        publish_boundary["db_write_allowed"] = False

    decision = report_input.get("operator_packet_decision")
    if not isinstance(decision, dict):
        decision = {}
    sanitized_decision = copy.deepcopy(decision)
    sanitized_decision["can_review"] = report_input.get("ready_for_operator_review") is True
    sanitized_decision["can_publish"] = False
    sanitized_decision["publish_requires_explicit_authorization"] = True

    return {
        "version": report_input.get("version"),
        "status": report_input.get("status"),
        "product_id": report_input.get("product_id"),
        "ready_for_operator_review": (
            report_input.get("ready_for_operator_review") is True
        ),
        "ready_for_publish": False,
        "ready_for_real_execution": False,
        "record_only": True,
        "planning_only": True,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "ozon_publish_allowed": False,
        "db_write_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "real_adapter_execution_allowed": False,
        "human_intervention_required": False,
        "operator_review_summary": sanitized_summary,
        "remaining_authorizations_before_publish": list(
            report_input.get("remaining_authorizations_before_publish") or []
        ),
        "blocked_until_authorized": list(
            report_input.get("blocked_until_authorized") or []
        ),
        "operator_packet_decision": sanitized_decision,
    }


def _build_product_38_authorization_decision_guard(
    proposal: dict[str, Any],
) -> dict[str, Any]:
    """Passthrough Product 38 authorization guard from proposal with sanitize."""
    if not proposal:
        return {}
    guard_input = proposal.get("product_38_authorization_decision_guard")
    if not isinstance(guard_input, dict):
        return {}

    decision_items = (
        "db_listing_field_write",
        "ozon_publish_api_write",
        "real_image_execution",
        "real_adapter_execution",
    )
    decisions_input = guard_input.get("decisions")
    if not isinstance(decisions_input, dict):
        decisions_input = {}
    decisions = {}
    for item in decision_items:
        value = decisions_input.get(item)
        if isinstance(value, str) and value.strip().upper() == "DEFER":
            decisions[item] = "DEFER"
        else:
            decisions[item] = "DENY"

    intents_input = guard_input.get("approval_intents")
    if not isinstance(intents_input, dict):
        intents_input = {}
    approval_intents = {
        item: intents_input.get(item) is True for item in decision_items
    }

    ambiguous_terms = guard_input.get("ambiguous_instruction_terms")
    if not isinstance(ambiguous_terms, list):
        ambiguous_terms = []

    return {
        "version": guard_input.get("version"),
        "product_id": guard_input.get("product_id"),
        "status": guard_input.get("status"),
        "record_only": True,
        "execution_allowed": False,
        "actual_publish_allowed": False,
        "decision_input_present": guard_input.get("decision_input_present") is True,
        "decisions": decisions,
        "approval_intents": approval_intents,
        "ambiguous_instruction_detected": (
            guard_input.get("ambiguous_instruction_detected") is True
        ),
        "ambiguous_instruction_terms": list(ambiguous_terms),
        "default_rule": guard_input.get("default_rule"),
        "required_explicit_values": list(
            guard_input.get("required_explicit_values") or []
        ),
        "unsafe_implicit_authorization_blocked": True,
        "safety_flags": {
            "db_write_allowed": False,
            "ozon_publish_allowed": False,
            "image_file_read_allowed": False,
            "real_adapter_execution_allowed": False,
            "provider_execution_allowed": False,
            "real_execution_allowed": False,
        },
    }


def _build_batch_approval_overview(candidate_items: list[dict[str, Any]]) -> dict[str, Any]:
    allowed_statuses = {"AUTO_APPROVED", "NEEDS_REVIEW", "BLOCKED"}
    status_counts = {
        "AUTO_APPROVED": 0,
        "NEEDS_REVIEW": 0,
        "BLOCKED": 0,
        "UNKNOWN": 0,
    }
    total_products = 0
    batch_auto_listing_candidate_count = 0
    execution_allowed_count = 0

    for item in candidate_items:
        if not isinstance(item, dict):
            continue
        total_products += 1
        gate = item.get("auto_approval_gate")
        if not isinstance(gate, dict):
            gate = {}
        status = gate.get("approval_status")
        if status not in allowed_statuses:
            status = "UNKNOWN"
        status_counts[status] += 1
        if gate.get("batch_auto_listing_candidate") is True:
            batch_auto_listing_candidate_count += 1
        if gate.get("execution_allowed") is True:
            execution_allowed_count += 1

    return {
        "total_products": total_products,
        "status_counts": status_counts,
        "batch_auto_listing_candidate_count": batch_auto_listing_candidate_count,
        "execution_allowed_count": execution_allowed_count,
        "execution_forced_disabled": True,
        "notes": [
            "execution_allowed is informational only and remains disabled for real execution",
        ],
    }


def _build_product_readiness_overview(
    product_id: int,
    report_data: dict[str, Any],
    operational_package: dict[str, Any],
    manual_selection: dict[str, Any],
    blockers: list[str],
    human_review_ready: bool,
    dry_run_ready: bool,
    listing_continue_ready: bool,
    project_root: Path | str,
) -> dict[str, Any]:
    supply = operational_package.get("supply_evidence") if isinstance(operational_package.get("supply_evidence"), dict) else {}
    logistics = (
        operational_package.get("logistics_evidence")
        if isinstance(operational_package.get("logistics_evidence"), dict)
        else {}
    )
    dimensions = logistics.get("dimensions_cm") if isinstance(logistics.get("dimensions_cm"), dict) else {}
    image_plan = operational_package.get("image_plan") if isinstance(operational_package.get("image_plan"), dict) else {}
    attribute_package = (
        operational_package.get("attribute_package")
        if isinstance(operational_package.get("attribute_package"), dict)
        else {}
    )
    listing_facts = (
        operational_package.get("listing_fact_package")
        if isinstance(operational_package.get("listing_fact_package"), dict)
        else {}
    )
    keyword_plan = operational_package.get("keyword_plan") if isinstance(operational_package.get("keyword_plan"), dict) else {}
    market = (
        operational_package.get("market_evidence") if isinstance(operational_package.get("market_evidence"), dict) else {}
    )
    pricing = (
        operational_package.get("pricing_readiness_evidence")
        if isinstance(operational_package.get("pricing_readiness_evidence"), dict)
        else {}
    )
    pipeline_result = (
        operational_package.get("pipeline_result") if isinstance(operational_package.get("pipeline_result"), dict) else {}
    )
    pipeline_steps = pipeline_result.get("steps") if isinstance(pipeline_result.get("steps"), dict) else {}
    manual_competitors = operational_package.get("manual_competitors")
    if not isinstance(manual_competitors, list):
        manual_competitors = []
    has_draft_readiness = isinstance(operational_package.get("draft_readiness"), dict)
    draft_readiness_status = _build_draft_readiness_status(operational_package, report_data)
    ai_decision_proposal = _load_product_38_ai_decision_proposal(product_id, project_root)
    ai_decision_proposal_status = _build_ai_decision_proposal_status(
        product_id,
        project_root,
        ai_decision_proposal,
    )
    approval_gate_status = _build_approval_gate_status(ai_decision_proposal_status, ai_decision_proposal)
    approval_decision_ledger_status = _build_approval_decision_ledger_status(ai_decision_proposal)
    auto_approval_gate_status = _build_auto_approval_gate_status(ai_decision_proposal)
    image_localization_plan_status = _build_image_plan_status(
        ai_decision_proposal,
        "image_localization_plan",
        "localization_tasks",
    )
    ozon_main_image_generation_plan_status = _build_image_plan_status(
        ai_decision_proposal,
        "ozon_main_image_generation_plan",
        "generation_tasks",
    )
    image_execution_readiness_gate_status = _build_image_execution_readiness_gate_status(ai_decision_proposal)
    image_mvp_automation_gap_routing = _build_image_mvp_automation_gap_routing(ai_decision_proposal)
    image_adapter_readiness_check = _build_image_adapter_readiness_check(ai_decision_proposal)
    image_execution_plan_v2 = _build_image_execution_plan_v2(ai_decision_proposal)
    image_real_execution_dry_run_package = _build_image_real_execution_dry_run_package(ai_decision_proposal)
    image_autonomous_execution_policy = _build_image_autonomous_execution_policy(ai_decision_proposal)
    autonomous_image_execution_simulation = _build_autonomous_image_execution_simulation(ai_decision_proposal)
    autonomous_image_exception_gate = _build_autonomous_image_exception_gate(ai_decision_proposal)
    autonomous_image_execution_manifest = _build_autonomous_image_execution_manifest(ai_decision_proposal)
    image_output_artifact_contracts = _build_image_output_artifact_contracts(ai_decision_proposal)
    image_output_manifest_schema = _build_image_output_manifest_schema(ai_decision_proposal)
    listing_image_payload_schema = _build_listing_image_payload_schema(ai_decision_proposal)
    image_payload_preflight_check = _build_image_payload_preflight_check(ai_decision_proposal)
    guarded_listing_image_payload_preview = (
        _build_guarded_listing_image_payload_preview(ai_decision_proposal)
    )
    image_payload_to_preflight_bridge = _build_image_payload_to_preflight_bridge(
        ai_decision_proposal
    )
    image_preflight_integration_check = _build_image_preflight_integration_check(
        ai_decision_proposal
    )
    image_preflight_compatibility_summary = (
        _build_image_preflight_compatibility_summary(ai_decision_proposal)
    )
    image_mvp_autonomous_readiness_summary = (
        _build_image_mvp_autonomous_readiness_summary(ai_decision_proposal)
    )
    image_mvp_completion_report = _build_image_mvp_completion_report(
        ai_decision_proposal
    )
    real_adapter_implementation_authorization_gate = (
        _build_real_adapter_implementation_authorization_gate(ai_decision_proposal)
    )
    goal_image_mvp_phase_boundary_report = (
        _build_goal_image_mvp_phase_boundary_report(ai_decision_proposal)
    )
    mock_image_adapter_validation_report = (
        _build_mock_image_adapter_validation_report(ai_decision_proposal)
    )
    mock_adapter_contract_readiness_closure_report = (
        _build_mock_adapter_contract_readiness_closure_report(ai_decision_proposal)
    )
    real_adapter_implementation_authorization_plan = (
        _build_real_adapter_implementation_authorization_plan(ai_decision_proposal)
    )
    goal_image_mvp_final_planning_state_report = (
        _build_goal_image_mvp_final_planning_state_report(ai_decision_proposal)
    )
    product_38_listing_readiness_reconciliation_report = (
        _build_product_38_listing_readiness_reconciliation_report(ai_decision_proposal)
    )
    product_38_publish_authorization_boundary_report = (
        _build_product_38_publish_authorization_boundary_report(ai_decision_proposal)
    )
    product_38_operator_review_packet_final = (
        _build_product_38_operator_review_packet_final(ai_decision_proposal)
    )
    product_38_authorization_decision_guard = (
        _build_product_38_authorization_decision_guard(ai_decision_proposal)
    )
    market_avg_price = _positive_number(market.get("market_avg_price"))
    forbidden_reuse = [str(item) for item in ai_decision_proposal_status.get("forbidden_reuse") or []]
    market_avg_300_forbidden = market_avg_price == 300 and any("market_avg_price=300" in item for item in forbidden_reuse)
    draft_blocks_market_avg = (
        has_draft_readiness
        and market_avg_price == 300
        and draft_readiness_status["market_avg_price_reusable"] is False
    )
    market_avg_price_reusable = _positive_number(market.get("market_avg_price")) > 0 and (
        not has_draft_readiness or draft_readiness_status["market_avg_price_reusable"]
    )
    if market_avg_300_forbidden or draft_blocks_market_avg:
        market_avg_price_reusable = False

    missing_market = list(market.get("core_missing_fields") or market.get("missing_fields") or [])
    missing_pricing = list(pricing.get("pricing_input_missing") or [])
    blocker_text = "\n".join(blockers).lower()
    if (
        "weight_g" in logistics.get("missing_fields", [])
        or _positive_number(logistics.get("weight_g")) <= 0
        or "missing_logistics_facts" in blocker_text
    ):
        missing_pricing.append("weight_g")
    if (
        "market_avg_price" in missing_market
        or not market_avg_price_reusable
        or "market average price is missing" in blocker_text
    ):
        missing_pricing.append("market_avg_price")
    missing_pricing = _unique(missing_pricing)
    safety_flags = dict(SAFETY_FLAGS)
    safety_all_false = all(value is False for value in safety_flags.values())
    selected_count = int(_positive_number(manual_selection.get("selected_count")))
    detail_images = image_plan.get("detail_images") if isinstance(image_plan.get("detail_images"), list) else []
    main_images = image_plan.get("main_images") if isinstance(image_plan.get("main_images"), list) else []

    next_actions: list[str] = []
    if "weight_g" in missing_pricing or "weight_g" in logistics.get("missing_fields", []):
        next_actions.append("补可靠 weight_g（重量）")
    if "market_avg_price" in missing_market:
        next_actions.append("导入或持久化 Product 38 market evidence（市场证据）")
    if not keyword_plan.get("search_volume_backed"):
        next_actions.append("给 keyword_ru 增加 search_volume_backed（搜索量支撑）")
    if not attribute_package.get("description_category_id") or not attribute_package.get("type_id"):
        next_actions.append("确认 ozon_category_id / type_id（类目/类型）")
    if blockers:
        next_actions.append("按 blockers（阻断问题）逐条人工复核")

    return {
        "collection_status": {
            "product_id": product_id,
            "source_1688_exists": bool(supply.get("url_1688")),
            "price_cny_exists": _positive_number(supply.get("purchase_price_cny")) > 0,
            "dimensions_cm_exists": all(_positive_number(dimensions.get(key)) > 0 for key in ("length", "width", "height")),
            "weight_g_reliable": _positive_number(logistics.get("weight_g")) > 0
            and "weight_g" not in logistics.get("missing_fields", []),
        },
        "image_status": {
            "manifest_exists": bool(image_plan.get("manifest_exists") or manual_selection.get("manifest_path")),
            "local_image_count": len(detail_images) + len(main_images),
            "manual_image_selection_recognized": bool(manual_selection.get("recognized")),
            "selected_count": selected_count,
        },
        "attribute_status": {
            "season_confirmed": "season" not in list(listing_facts.get("missing_groups") or [])
            and "season" not in list(listing_facts.get("untrusted_groups") or []),
            "ozon_category_id_exists": bool(attribute_package.get("description_category_id")),
            "type_id_exists": bool(attribute_package.get("type_id")),
            "missing_groups": list(listing_facts.get("missing_groups") or []),
        },
        "keyword_status": {
            "keyword_ru_exists": bool(keyword_plan.get("primary_keyword")),
            "primary_keyword_source": keyword_plan.get("primary_keyword_source"),
            "search_volume_backed": bool(keyword_plan.get("search_volume_backed")),
            "needs_search_volume_evidence": not bool(keyword_plan.get("search_volume_backed")),
        },
        "market_evidence_status": {
            "pipeline_result_step3_exists": "3" in pipeline_steps or 3 in pipeline_steps,
            "manual_competitors_exists": bool(manual_competitors),
            "search_count_exists": _positive_number(market.get("search_count")) > 0,
            "seller_count_exists": _positive_number(market.get("seller_count")) > 0,
            "market_avg_price_exists": market_avg_price_reusable,
            "missing_market_avg_price": "market_avg_price" in missing_market
            or not market_avg_price_reusable,
            "market_pricing_ready": draft_readiness_status["market_pricing_ready"],
            "market_evidence_required_for_listing": draft_readiness_status["market_evidence_required_for_listing"],
        },
        "pricing_status": {
            "pricing_ready": bool(pricing.get("pricing_ready")) and market_avg_price_reusable,
            "pricing_input_missing": missing_pricing,
            "suggested_price_rub": pricing.get("suggested_price_rub"),
            "existing_sell_price_rub": _approval_value(pricing.get("existing_sell_price_rub")),
            "reason": pricing.get("reason"),
        },
        "draft_readiness_status": draft_readiness_status,
        "ai_decision_proposal_status": ai_decision_proposal_status,
        "approval_gate_status": approval_gate_status,
        "approval_decision_ledger_status": approval_decision_ledger_status,
        "auto_approval_gate": auto_approval_gate_status,
        "image_localization_plan": image_localization_plan_status,
        "ozon_main_image_generation_plan": ozon_main_image_generation_plan_status,
        "image_execution_readiness_gate": image_execution_readiness_gate_status,
        "image_mvp_automation_gap_routing": image_mvp_automation_gap_routing,
        "image_adapter_readiness_check": image_adapter_readiness_check,
        "image_execution_plan_v2": image_execution_plan_v2,
        "image_real_execution_dry_run_package": image_real_execution_dry_run_package,
        "image_autonomous_execution_policy": image_autonomous_execution_policy,
        "autonomous_image_execution_simulation": autonomous_image_execution_simulation,
        "autonomous_image_exception_gate": autonomous_image_exception_gate,
        "autonomous_image_execution_manifest": autonomous_image_execution_manifest,
        "image_output_artifact_contracts": image_output_artifact_contracts,
        "image_output_manifest_schema": image_output_manifest_schema,
        "listing_image_payload_schema": listing_image_payload_schema,
        "image_payload_preflight_check": image_payload_preflight_check,
        "guarded_listing_image_payload_preview": guarded_listing_image_payload_preview,
        "image_payload_to_preflight_bridge": image_payload_to_preflight_bridge,
        "image_preflight_integration_check": image_preflight_integration_check,
        "image_preflight_compatibility_summary": image_preflight_compatibility_summary,
        "image_mvp_autonomous_readiness_summary": (
            image_mvp_autonomous_readiness_summary
        ),
        "image_mvp_completion_report": image_mvp_completion_report,
        "real_adapter_implementation_authorization_gate": (
            real_adapter_implementation_authorization_gate
        ),
        "goal_image_mvp_phase_boundary_report": goal_image_mvp_phase_boundary_report,
        "mock_image_adapter_validation_report": mock_image_adapter_validation_report,
        "mock_adapter_contract_readiness_closure_report": (
            mock_adapter_contract_readiness_closure_report
        ),
        "real_adapter_implementation_authorization_plan": (
            real_adapter_implementation_authorization_plan
        ),
        "goal_image_mvp_final_planning_state_report": (
            goal_image_mvp_final_planning_state_report
        ),
        "product_38_listing_readiness_reconciliation_report": (
            product_38_listing_readiness_reconciliation_report
        ),
        "product_38_publish_authorization_boundary_report": (
            product_38_publish_authorization_boundary_report
        ),
        "product_38_operator_review_packet_final": (
            product_38_operator_review_packet_final
        ),
        "product_38_authorization_decision_guard": (
            product_38_authorization_decision_guard
        ),
        "gate_status": {
            "human_review_ready": human_review_ready,
            "dry_run_ready": dry_run_ready,
            "listing_continue_ready": listing_continue_ready,
            "can_continue": bool(listing_continue_ready and safety_all_false),
            "blockers_count": len(blockers),
            "blockers_top_list": blockers[:5],
        },
        "safety_status": {
            "no_ozon_write_operations": not any(
                bool(report_data.get(key))
                for key in (
                    "ozon_write_performed",
                    "price_write_performed",
                    "stock_write_performed",
                    "warehouse_write_performed",
                )
            ),
            "no_external_api_calls": True,
            "no_db_write": True,
            "safety_flags_all_false": safety_all_false,
        },
        "next_manual_actions": next_actions[:5],
    }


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
    readiness_overview = _build_product_readiness_overview(
        product_id,
        report_data,
        operational_package,
        manual_selection,
        blockers,
        human_review_ready,
        dry_run_ready,
        listing_continue_ready,
        root,
    )
    auto_approval_gate = readiness_overview.get("auto_approval_gate")
    if not isinstance(auto_approval_gate, dict):
        auto_approval_gate = {}
    image_localization_plan = readiness_overview.get("image_localization_plan")
    if not isinstance(image_localization_plan, dict):
        image_localization_plan = {}
    ozon_main_image_generation_plan = readiness_overview.get("ozon_main_image_generation_plan")
    if not isinstance(ozon_main_image_generation_plan, dict):
        ozon_main_image_generation_plan = {}
    image_execution_readiness_gate = readiness_overview.get("image_execution_readiness_gate")
    if not isinstance(image_execution_readiness_gate, dict):
        image_execution_readiness_gate = {}
    image_mvp_automation_gap_routing = readiness_overview.get("image_mvp_automation_gap_routing")
    if not isinstance(image_mvp_automation_gap_routing, dict):
        image_mvp_automation_gap_routing = {}
    image_adapter_readiness_check = readiness_overview.get("image_adapter_readiness_check")
    if not isinstance(image_adapter_readiness_check, dict):
        image_adapter_readiness_check = {}
    image_execution_plan_v2 = readiness_overview.get("image_execution_plan_v2")
    if not isinstance(image_execution_plan_v2, dict):
        image_execution_plan_v2 = {}
    image_real_execution_dry_run_package = readiness_overview.get("image_real_execution_dry_run_package")
    if not isinstance(image_real_execution_dry_run_package, dict):
        image_real_execution_dry_run_package = {}
    image_autonomous_execution_policy = readiness_overview.get("image_autonomous_execution_policy")
    if not isinstance(image_autonomous_execution_policy, dict):
        image_autonomous_execution_policy = {}
    autonomous_image_execution_simulation = readiness_overview.get("autonomous_image_execution_simulation")
    if not isinstance(autonomous_image_execution_simulation, dict):
        autonomous_image_execution_simulation = {}
    autonomous_image_exception_gate = readiness_overview.get("autonomous_image_exception_gate")
    if not isinstance(autonomous_image_exception_gate, dict):
        autonomous_image_exception_gate = {}
    autonomous_image_execution_manifest = readiness_overview.get("autonomous_image_execution_manifest")
    if not isinstance(autonomous_image_execution_manifest, dict):
        autonomous_image_execution_manifest = {}
    image_output_artifact_contracts = readiness_overview.get("image_output_artifact_contracts")
    if not isinstance(image_output_artifact_contracts, dict):
        image_output_artifact_contracts = {}
    image_output_manifest_schema = readiness_overview.get("image_output_manifest_schema")
    if not isinstance(image_output_manifest_schema, dict):
        image_output_manifest_schema = {}
    listing_image_payload_schema = readiness_overview.get("listing_image_payload_schema")
    if not isinstance(listing_image_payload_schema, dict):
        listing_image_payload_schema = {}
    image_payload_preflight_check = readiness_overview.get("image_payload_preflight_check")
    if not isinstance(image_payload_preflight_check, dict):
        image_payload_preflight_check = {}
    guarded_listing_image_payload_preview = readiness_overview.get(
        "guarded_listing_image_payload_preview"
    )
    if not isinstance(guarded_listing_image_payload_preview, dict):
        guarded_listing_image_payload_preview = {}
    image_payload_to_preflight_bridge = readiness_overview.get(
        "image_payload_to_preflight_bridge"
    )
    if not isinstance(image_payload_to_preflight_bridge, dict):
        image_payload_to_preflight_bridge = {}
    image_preflight_integration_check = readiness_overview.get(
        "image_preflight_integration_check"
    )
    if not isinstance(image_preflight_integration_check, dict):
        image_preflight_integration_check = {}
    image_preflight_compatibility_summary = readiness_overview.get(
        "image_preflight_compatibility_summary"
    )
    if not isinstance(image_preflight_compatibility_summary, dict):
        image_preflight_compatibility_summary = {}
    image_mvp_autonomous_readiness_summary = readiness_overview.get(
        "image_mvp_autonomous_readiness_summary"
    )
    if not isinstance(image_mvp_autonomous_readiness_summary, dict):
        image_mvp_autonomous_readiness_summary = {}
    image_mvp_completion_report = readiness_overview.get("image_mvp_completion_report")
    if not isinstance(image_mvp_completion_report, dict):
        image_mvp_completion_report = {}
    real_adapter_implementation_authorization_gate = readiness_overview.get(
        "real_adapter_implementation_authorization_gate"
    )
    if not isinstance(real_adapter_implementation_authorization_gate, dict):
        real_adapter_implementation_authorization_gate = {}
    goal_image_mvp_phase_boundary_report = readiness_overview.get(
        "goal_image_mvp_phase_boundary_report"
    )
    if not isinstance(goal_image_mvp_phase_boundary_report, dict):
        goal_image_mvp_phase_boundary_report = {}
    mock_image_adapter_validation_report = readiness_overview.get(
        "mock_image_adapter_validation_report"
    )
    if not isinstance(mock_image_adapter_validation_report, dict):
        mock_image_adapter_validation_report = {}
    mock_adapter_contract_readiness_closure_report = readiness_overview.get(
        "mock_adapter_contract_readiness_closure_report"
    )
    if not isinstance(mock_adapter_contract_readiness_closure_report, dict):
        mock_adapter_contract_readiness_closure_report = {}
    real_adapter_implementation_authorization_plan = readiness_overview.get(
        "real_adapter_implementation_authorization_plan"
    )
    if not isinstance(real_adapter_implementation_authorization_plan, dict):
        real_adapter_implementation_authorization_plan = {}
    goal_image_mvp_final_planning_state_report = readiness_overview.get(
        "goal_image_mvp_final_planning_state_report"
    )
    if not isinstance(goal_image_mvp_final_planning_state_report, dict):
        goal_image_mvp_final_planning_state_report = {}
    product_38_listing_readiness_reconciliation_report = readiness_overview.get(
        "product_38_listing_readiness_reconciliation_report"
    )
    if not isinstance(product_38_listing_readiness_reconciliation_report, dict):
        product_38_listing_readiness_reconciliation_report = {}
    product_38_publish_authorization_boundary_report = readiness_overview.get(
        "product_38_publish_authorization_boundary_report"
    )
    if not isinstance(product_38_publish_authorization_boundary_report, dict):
        product_38_publish_authorization_boundary_report = {}
    product_38_operator_review_packet_final = readiness_overview.get(
        "product_38_operator_review_packet_final"
    )
    if not isinstance(product_38_operator_review_packet_final, dict):
        product_38_operator_review_packet_final = {}
    product_38_authorization_decision_guard = readiness_overview.get(
        "product_38_authorization_decision_guard"
    )
    if not isinstance(product_38_authorization_decision_guard, dict):
        product_38_authorization_decision_guard = {}
    candidate_items = [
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
            "readiness_overview": readiness_overview,
            "auto_approval_gate": auto_approval_gate,
            "image_localization_plan": image_localization_plan,
            "ozon_main_image_generation_plan": ozon_main_image_generation_plan,
            "image_execution_readiness_gate": image_execution_readiness_gate,
            "image_mvp_automation_gap_routing": image_mvp_automation_gap_routing,
            "image_adapter_readiness_check": image_adapter_readiness_check,
            "image_execution_plan_v2": image_execution_plan_v2,
            "image_real_execution_dry_run_package": image_real_execution_dry_run_package,
            "image_autonomous_execution_policy": image_autonomous_execution_policy,
            "autonomous_image_execution_simulation": autonomous_image_execution_simulation,
            "autonomous_image_exception_gate": autonomous_image_exception_gate,
            "autonomous_image_execution_manifest": autonomous_image_execution_manifest,
            "image_output_artifact_contracts": image_output_artifact_contracts,
            "image_output_manifest_schema": image_output_manifest_schema,
            "listing_image_payload_schema": listing_image_payload_schema,
            "image_payload_preflight_check": image_payload_preflight_check,
            "guarded_listing_image_payload_preview": guarded_listing_image_payload_preview,
            "image_payload_to_preflight_bridge": image_payload_to_preflight_bridge,
            "image_preflight_integration_check": image_preflight_integration_check,
            "image_preflight_compatibility_summary": image_preflight_compatibility_summary,
            "image_mvp_autonomous_readiness_summary": (
                image_mvp_autonomous_readiness_summary
            ),
            "image_mvp_completion_report": image_mvp_completion_report,
            "real_adapter_implementation_authorization_gate": (
                real_adapter_implementation_authorization_gate
            ),
            "goal_image_mvp_phase_boundary_report": (
                goal_image_mvp_phase_boundary_report
            ),
            "mock_image_adapter_validation_report": (
                mock_image_adapter_validation_report
            ),
            "mock_adapter_contract_readiness_closure_report": (
                mock_adapter_contract_readiness_closure_report
            ),
            "real_adapter_implementation_authorization_plan": (
                real_adapter_implementation_authorization_plan
            ),
            "goal_image_mvp_final_planning_state_report": (
                goal_image_mvp_final_planning_state_report
            ),
            "product_38_listing_readiness_reconciliation_report": (
                product_38_listing_readiness_reconciliation_report
            ),
            "product_38_publish_authorization_boundary_report": (
                product_38_publish_authorization_boundary_report
            ),
            "product_38_operator_review_packet_final": (
                product_38_operator_review_packet_final
            ),
            "product_38_authorization_decision_guard": (
                product_38_authorization_decision_guard
            ),
            "blockers": blockers,
        }
    ]
    batch_approval_overview = _build_batch_approval_overview(candidate_items)
    candidate_queue = {
        "generated_at": _utc_now(),
        "read_only": True,
        "candidate_queue": candidate_items,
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
            "readiness_overview": readiness_overview,
            "auto_approval_gate": auto_approval_gate,
            "image_localization_plan": image_localization_plan,
            "ozon_main_image_generation_plan": ozon_main_image_generation_plan,
            "image_execution_readiness_gate": image_execution_readiness_gate,
            "image_mvp_automation_gap_routing": image_mvp_automation_gap_routing,
            "image_adapter_readiness_check": image_adapter_readiness_check,
            "image_execution_plan_v2": image_execution_plan_v2,
            "image_real_execution_dry_run_package": image_real_execution_dry_run_package,
            "image_autonomous_execution_policy": image_autonomous_execution_policy,
            "autonomous_image_execution_simulation": autonomous_image_execution_simulation,
            "autonomous_image_exception_gate": autonomous_image_exception_gate,
            "autonomous_image_execution_manifest": autonomous_image_execution_manifest,
            "image_output_artifact_contracts": image_output_artifact_contracts,
            "image_output_manifest_schema": image_output_manifest_schema,
            "listing_image_payload_schema": listing_image_payload_schema,
            "image_payload_preflight_check": image_payload_preflight_check,
            "guarded_listing_image_payload_preview": guarded_listing_image_payload_preview,
            "image_payload_to_preflight_bridge": image_payload_to_preflight_bridge,
            "image_preflight_integration_check": image_preflight_integration_check,
            "image_preflight_compatibility_summary": image_preflight_compatibility_summary,
            "image_mvp_autonomous_readiness_summary": (
                image_mvp_autonomous_readiness_summary
            ),
            "image_mvp_completion_report": image_mvp_completion_report,
            "real_adapter_implementation_authorization_gate": (
                real_adapter_implementation_authorization_gate
            ),
            "goal_image_mvp_phase_boundary_report": (
                goal_image_mvp_phase_boundary_report
            ),
            "mock_image_adapter_validation_report": (
                mock_image_adapter_validation_report
            ),
            "mock_adapter_contract_readiness_closure_report": (
                mock_adapter_contract_readiness_closure_report
            ),
            "real_adapter_implementation_authorization_plan": (
                real_adapter_implementation_authorization_plan
            ),
            "goal_image_mvp_final_planning_state_report": (
                goal_image_mvp_final_planning_state_report
            ),
            "product_38_listing_readiness_reconciliation_report": (
                product_38_listing_readiness_reconciliation_report
            ),
            "product_38_publish_authorization_boundary_report": (
                product_38_publish_authorization_boundary_report
            ),
            "product_38_operator_review_packet_final": (
                product_38_operator_review_packet_final
            ),
            "product_38_authorization_decision_guard": (
                product_38_authorization_decision_guard
            ),
            "batch_approval_overview": batch_approval_overview,
        },
        "manual_image_selection": manual_selection,
        "readiness_overview": readiness_overview,
        "auto_approval_gate": auto_approval_gate,
        "image_localization_plan": image_localization_plan,
        "ozon_main_image_generation_plan": ozon_main_image_generation_plan,
        "image_execution_readiness_gate": image_execution_readiness_gate,
        "image_mvp_automation_gap_routing": image_mvp_automation_gap_routing,
        "image_adapter_readiness_check": image_adapter_readiness_check,
        "image_execution_plan_v2": image_execution_plan_v2,
        "image_real_execution_dry_run_package": image_real_execution_dry_run_package,
        "image_autonomous_execution_policy": image_autonomous_execution_policy,
        "autonomous_image_execution_simulation": autonomous_image_execution_simulation,
        "autonomous_image_exception_gate": autonomous_image_exception_gate,
        "autonomous_image_execution_manifest": autonomous_image_execution_manifest,
        "image_output_artifact_contracts": image_output_artifact_contracts,
        "image_output_manifest_schema": image_output_manifest_schema,
        "listing_image_payload_schema": listing_image_payload_schema,
        "image_payload_preflight_check": image_payload_preflight_check,
        "guarded_listing_image_payload_preview": guarded_listing_image_payload_preview,
        "image_payload_to_preflight_bridge": image_payload_to_preflight_bridge,
        "image_preflight_integration_check": image_preflight_integration_check,
        "image_preflight_compatibility_summary": image_preflight_compatibility_summary,
        "image_mvp_autonomous_readiness_summary": (
            image_mvp_autonomous_readiness_summary
        ),
        "image_mvp_completion_report": image_mvp_completion_report,
        "real_adapter_implementation_authorization_gate": (
            real_adapter_implementation_authorization_gate
        ),
        "goal_image_mvp_phase_boundary_report": goal_image_mvp_phase_boundary_report,
        "mock_image_adapter_validation_report": mock_image_adapter_validation_report,
        "mock_adapter_contract_readiness_closure_report": (
            mock_adapter_contract_readiness_closure_report
        ),
        "real_adapter_implementation_authorization_plan": (
            real_adapter_implementation_authorization_plan
        ),
        "goal_image_mvp_final_planning_state_report": (
            goal_image_mvp_final_planning_state_report
        ),
        "product_38_listing_readiness_reconciliation_report": (
            product_38_listing_readiness_reconciliation_report
        ),
        "product_38_publish_authorization_boundary_report": (
            product_38_publish_authorization_boundary_report
        ),
        "product_38_operator_review_packet_final": (
            product_38_operator_review_packet_final
        ),
        "product_38_authorization_decision_guard": (
            product_38_authorization_decision_guard
        ),
        "batch_approval_overview": batch_approval_overview,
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
        overview = report.get("readiness_overview")
        if not isinstance(overview, dict):
            overview = {}
        pricing_status = overview.get("pricing_status") if isinstance(overview.get("pricing_status"), dict) else {}
        market_status = (
            overview.get("market_evidence_status")
            if isinstance(overview.get("market_evidence_status"), dict)
            else {}
        )
        gate_status = overview.get("gate_status") if isinstance(overview.get("gate_status"), dict) else {}
        auto_approval_gate = (
            report.get("auto_approval_gate")
            if isinstance(report.get("auto_approval_gate"), dict)
            else overview.get("auto_approval_gate")
        )
        if not isinstance(auto_approval_gate, dict):
            auto_approval_gate = {}
        image_localization_plan = (
            report.get("image_localization_plan")
            if isinstance(report.get("image_localization_plan"), dict)
            else overview.get("image_localization_plan")
        )
        if not isinstance(image_localization_plan, dict):
            image_localization_plan = {}
        ozon_main_image_generation_plan = (
            report.get("ozon_main_image_generation_plan")
            if isinstance(report.get("ozon_main_image_generation_plan"), dict)
            else overview.get("ozon_main_image_generation_plan")
        )
        if not isinstance(ozon_main_image_generation_plan, dict):
            ozon_main_image_generation_plan = {}
        image_execution_readiness_gate = (
            report.get("image_execution_readiness_gate")
            if isinstance(report.get("image_execution_readiness_gate"), dict)
            else overview.get("image_execution_readiness_gate")
        )
        if not isinstance(image_execution_readiness_gate, dict):
            image_execution_readiness_gate = {}
        batch_approval_overview = report.get("batch_approval_overview")
        if not isinstance(batch_approval_overview, dict):
            summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
            batch_approval_overview = summary.get("batch_approval_overview")
        if not isinstance(batch_approval_overview, dict):
            batch_approval_overview = {}
        status_counts = batch_approval_overview.get("status_counts")
        if not isinstance(status_counts, dict):
            status_counts = {}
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
                "",
                "## Readiness Overview",
                f"- pricing_input_missing: `{pricing_status.get('pricing_input_missing') or []}`",
                f"- missing_market_avg_price: `{bool(market_status.get('missing_market_avg_price'))}`",
                f"- blockers_count: `{int(gate_status.get('blockers_count') or 0)}`",
                f"- auto_approval_status: `{auto_approval_gate.get('approval_status')}`",
                f"- batch_auto_listing_candidate: `{bool(auto_approval_gate.get('batch_auto_listing_candidate'))}`",
                f"- auto_execution_allowed: `{bool(auto_approval_gate.get('execution_allowed'))}`",
                f"- image_localization_status: `{image_localization_plan.get('status')}`",
                f"- ozon_main_image_generation_status: `{ozon_main_image_generation_plan.get('status')}`",
                f"- image_execution_status: `{image_execution_readiness_gate.get('status')}`",
                f"- image_execution_allowed: `{bool(image_execution_readiness_gate.get('execution_allowed'))}`",
                "",
                "## Batch Approval Overview",
                f"- AUTO_APPROVED: `{int(status_counts.get('AUTO_APPROVED') or 0)}`",
                f"- NEEDS_REVIEW: `{int(status_counts.get('NEEDS_REVIEW') or 0)}`",
                f"- BLOCKED: `{int(status_counts.get('BLOCKED') or 0)}`",
                f"- UNKNOWN: `{int(status_counts.get('UNKNOWN') or 0)}`",
                f"- batch_auto_listing_candidate_count: `{int(batch_approval_overview.get('batch_auto_listing_candidate_count') or 0)}`",
                f"- execution_allowed_count: `{int(batch_approval_overview.get('execution_allowed_count') or 0)}`",
                f"- execution_forced_disabled: `{bool(batch_approval_overview.get('execution_forced_disabled'))}`",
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
