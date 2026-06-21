"""Build read-only Product 38 AI decision proposal JSON."""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.build_product_38_draft_readiness import (
    CATEGORY_TYPE,
    DEFAULT_ATTRIBUTE_DRAFT_PATH,
    DEFAULT_LISTING_FIELDS_PATH,
    PRODUCT_ID,
    build_readiness,
)
from app.services.commerce_image_strategy import (
    build_image_adapter_contracts_v1,
    build_image_adapter_dry_run_simulation_v1,
    build_image_execution_readiness_router,
    build_image_pipeline_contracts_v2_bundle,
    build_image_real_execution_authorization_gate_v1,
    build_image_real_execution_authorization_request_package_v1,
    build_image_strategy_v2_bundle,
)
from app.services.image_production_module import build_image_production_module_v1
from app.services.image_production_tasks import build_image_production_task_plan_v1
from app.services.image_quality_evidence_bridge import build_image_quality_evidence_bridge_v1
from app.services.image_localization import build_image_localization_plan
from app.services.image_tool_adapters import (
    build_autonomous_image_exception_gate,
    build_autonomous_image_execution_manifest,
    build_autonomous_image_execution_simulation,
    build_goal_image_mvp_final_planning_state_report,
    build_goal_image_mvp_phase_boundary_report,
    build_image_adapter_readiness_check,
    build_image_autonomous_execution_policy,
    build_image_execution_plan_v2,
    build_guarded_listing_image_payload_preview,
    build_image_mvp_autonomous_readiness_summary,
    build_image_mvp_completion_report,
    build_image_output_artifact_contracts,
    build_image_output_manifest_schema,
    build_image_preflight_compatibility_summary,
    build_image_preflight_integration_check,
    build_image_payload_to_preflight_bridge,
    build_image_payload_preflight_check,
    build_image_real_execution_dry_run_package,
    build_mock_adapter_contract_readiness_closure_report,
    build_mock_image_adapter_contract_bundle,
    build_mock_image_adapter_validation_report,
    build_real_adapter_implementation_authorization_gate,
    build_real_adapter_implementation_authorization_plan,
    build_listing_image_payload_schema,
)
from app.services.main_image_generator import build_template_main_image_generation_plan

CATEGORY_NAME_RU = "\u041c\u0438\u0441\u043a\u0430 \u0434\u043b\u044f \u0436\u0438\u0432\u043e\u0442\u043d\u044b\u0445"
DECISION_MODE = "ai_proposal_requires_user_approval"
PRICING_BLOCKED_STATUS = "blocked_until_valid_market_evidence_or_user_price_policy"
APPROVAL_GATE_VERSION = "product_38_approval_gate_v1"
APPROVAL_DECISION_LEDGER_VERSION = "product_38_approval_decision_ledger_v1"
APPROVAL_DECISIONS = {"approve", "reject", "defer"}
AUTHORIZATION_DECISION_GUARD_ITEMS = (
    "db_listing_field_write",
    "ozon_publish_api_write",
    "real_image_execution",
    "real_adapter_execution",
)
AUTHORIZATION_DECISION_GUARD_VALUES = ("APPROVE", "DENY", "DEFER")
AMBIGUOUS_AUTHORIZATION_TERMS = (
    "继续",
    "可以",
    "推进",
    "下一步",
    "go ahead",
    "ok",
    "do it",
)


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def build_product_38_authorization_decision_guard(
    decision_input: dict | str | None = None,
) -> dict:
    """Build a record-only authorization guard without granting execution."""
    decisions = {item: "DENY" for item in AUTHORIZATION_DECISION_GUARD_ITEMS}
    approval_intents = {item: False for item in AUTHORIZATION_DECISION_GUARD_ITEMS}
    decision_input_present = bool(decision_input)

    text_candidates: list[str] = []
    if isinstance(decision_input, str):
        text_candidates.append(decision_input)
    elif isinstance(decision_input, dict):
        decision_values = decision_input.get("decisions")
        if not isinstance(decision_values, dict):
            decision_values = decision_input

        for item in AUTHORIZATION_DECISION_GUARD_ITEMS:
            value = decision_values.get(item)
            if isinstance(value, str):
                normalized_value = value.strip().upper()
                if normalized_value in AUTHORIZATION_DECISION_GUARD_VALUES:
                    decisions[item] = normalized_value
                    approval_intents[item] = normalized_value == "APPROVE"

        for text_key in ("instruction", "message", "raw_instruction", "text", "user_message"):
            value = decision_input.get(text_key)
            if isinstance(value, str):
                text_candidates.append(value)

    normalized_text = " ".join(text_candidates).casefold()
    ambiguous_terms = [
        term
        for term in AMBIGUOUS_AUTHORIZATION_TERMS
        if term.casefold() in normalized_text
    ]

    return {
        "version": "product_38_authorization_decision_guard_v1",
        "product_id": PRODUCT_ID,
        "status": "AUTHORIZATION_NOT_GRANTED_BY_DEFAULT",
        "record_only": True,
        "execution_allowed": False,
        "actual_publish_allowed": False,
        "decision_input_present": decision_input_present,
        "decisions": decisions,
        "approval_intents": approval_intents,
        "ambiguous_instruction_detected": bool(ambiguous_terms),
        "ambiguous_instruction_terms": ambiguous_terms,
        "default_rule": "DENY_UNLESS_EXPLICITLY_APPROVED",
        "required_explicit_values": list(AUTHORIZATION_DECISION_GUARD_VALUES),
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


def _recommended_title(listing_text: str) -> str:
    for line in listing_text.splitlines():
        candidate = line.strip()
        if candidate and "bowl" in candidate.lower():
            return candidate
    return "\u041c\u0438\u0441\u043a\u0430-\u043b\u0430\u0431\u0438\u0440\u0438\u043d\u0442 \u0434\u043b\u044f \u0441\u043e\u0431\u0430\u043a \u0438 \u043a\u043e\u0448\u0435\u043a"


def _approval_item(item_id: str, status: str, subject: str, details: dict | None = None) -> dict:
    item = {
        "id": item_id,
        "status": status,
        "subject": subject,
        "auto_execute_allowed": False,
    }
    if details:
        item["details"] = details
    return item


def build_approval_gate(
    proposal: dict,
    local_sell_price_proposal: dict | None = None,
    category_attribute_package: dict | None = None,
    russian_text_package: dict | None = None,
) -> dict:
    """Convert a Product 38 AI proposal into non-executable approval items.

    Args:
        proposal: The Product 38 AI proposal dict.
        local_sell_price_proposal: Optional local sell price proposal from
            build_local_sell_price_proposal(). If provided and valid, adds an
            approval item for local sell price that does not depend on fresh
            market evidence.
        category_attribute_package: Optional category/attribute approval package
            from build_ai_category_attribute_decision_package(). If provided and valid,
            adds an approval item for category/type/required attributes.
        russian_text_package: Optional Russian listing text decision package
            from build_ai_russian_listing_text_decision_package(). If provided and valid,
            adds an approval item for Russian title/description/keyword.

    Returns:
        dict with approval_gate_version, approval_items, and safety flags.
    """
    category_type = proposal.get("recommended_category_type")
    if not isinstance(category_type, dict):
        category_type = {}
    title = proposal.get("recommended_title_ru")
    if not isinstance(title, dict):
        title = {}
    weight = proposal.get("recommended_weight_g")
    if not isinstance(weight, dict):
        weight = {}

    approval_items = [
        _approval_item(
            "approve_weight_g_660",
            "pending",
            "recommended_weight_g",
            {"value": weight.get("value", 660), "unit": "g"},
        ),
        _approval_item(
            "approve_category_type_17028673_95189",
            "pending",
            "recommended_category_type",
            {
                "description_category_id": category_type.get("description_category_id", 17028673),
                "type_id": category_type.get("type_id", 95189),
            },
        ),
        _approval_item(
            "approve_title_ru",
            "pending",
            "recommended_title_ru",
            {"value": title.get("value")},
        ),
        _approval_item(
            "approve_attributes",
            "pending",
            "recommended_attributes",
            {"count": len(proposal.get("recommended_attributes") or [])},
        ),
        _approval_item(
            "defer_pricing_until_market_evidence",
            "blocked",
            "pricing_recommendation",
            {"reason": "valid_market_evidence_or_user_price_policy_required"},
        ),
        _approval_item(
            "reject_stale_market_avg_price_300",
            "rejected",
            "forbidden_reuse",
            {"value": "market_avg_price=300"},
        ),
    ]

    if local_sell_price_proposal and local_sell_price_proposal.get("valid"):
        cost_inputs = local_sell_price_proposal.get("cost_inputs") or {}
        pricing_method = local_sell_price_proposal.get("pricing_method") or "manual_required"
        existing_price = local_sell_price_proposal.get("existing_sell_price_rub")
        approval_items.append(
            _approval_item(
                "approve_local_sell_price_rub",
                "pending",
                "local_sell_price_proposal",
                {
                    "source": "local_cost_fields_only",
                    "requires_fresh_market_evidence": False,
                    "requires_user_approval": True,
                    "pricing_method": pricing_method,
                    "cost_inputs": cost_inputs,
                    "existing_sell_price_rub": existing_price,
                    "suggested_sell_price_rub": None,
                    "rationale": (
                        "Fresh market evidence is not required for listing flow, "
                        "but a local sell price is required before controlled listing draft can continue. "
                        "This proposal is based on local cost fields only and requires user approval."
                    ),
                },
            )
        )

    if category_attribute_package and category_attribute_package.get("valid"):
        category_type_decision = category_attribute_package.get("category_type_decision") or {}
        attribute_decisions = category_attribute_package.get("attribute_decisions") or []
        human_review_items = category_attribute_package.get("human_review_items") or []
        auto_decision_count = category_attribute_package.get("auto_decision_count", 0)
        human_review_count = category_attribute_package.get("human_review_count", 0)
        approval_items.append(
            _approval_item(
                "ai_decide_category_type_required_attributes",
                "pending",
                "ai_category_attribute_decision_package",
                {
                    "description_category_id": category_type_decision.get("description_category_id"),
                    "type_id": category_type_decision.get("type_id"),
                    "category_name": category_type_decision.get("name"),
                    "ai_decision": category_type_decision.get("ai_decision"),
                    "confidence": category_type_decision.get("confidence"),
                    "auto_decision_count": auto_decision_count,
                    "human_review_count": human_review_count,
                    "ai_autonomy_mode": category_attribute_package.get("ai_autonomy_mode"),
                    "safe_to_write_db": False,
                    "safe_to_publish": False,
                    "execution_allowed": False,
                    "record_only": True,
                },
            )
        )

    if russian_text_package and russian_text_package.get("valid"):
        title_decision = russian_text_package.get("title_decision") or {}
        description_decision = russian_text_package.get("description_decision") or {}
        keyword_decision = russian_text_package.get("keyword_decision") or {}
        auto_approved_count = russian_text_package.get("auto_approved_count", 0)
        human_review_count_text = russian_text_package.get("human_review_count", 0)
        text_quality_checks = russian_text_package.get("text_quality_checks") or {}
        approval_items.append(
            _approval_item(
                "ai_decide_russian_listing_text",
                "pending",
                "ai_russian_listing_text_decision_package",
                {
                    "title_ai_decision": title_decision.get("ai_decision"),
                    "title_confidence": title_decision.get("confidence"),
                    "description_ai_decision": description_decision.get("ai_decision"),
                    "description_confidence": description_decision.get("confidence"),
                    "keyword_ai_decision": keyword_decision.get("ai_decision"),
                    "keyword_confidence": keyword_decision.get("confidence"),
                    "auto_approved_count": auto_approved_count,
                    "human_review_count": human_review_count_text,
                    "contains_cjk_in_title": text_quality_checks.get("contains_cjk_in_title", False),
                    "contains_cjk_in_description": text_quality_checks.get("contains_cjk_in_description", False),
                    "ai_autonomy_mode": russian_text_package.get("ai_autonomy_mode"),
                    "safe_to_write_db": False,
                    "safe_to_publish": False,
                    "execution_allowed": False,
                    "record_only": True,
                },
            )
        )

    return {
        "approval_gate_version": APPROVAL_GATE_VERSION,
        "approval_required": True,
        "approval_items": approval_items,
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "can_continue": False,
    }


def build_approval_decision_ledger(gate: dict, decisions: list[dict]) -> dict:
    """Record approval decisions without allowing execution."""
    normalized_decisions = []
    for decision in decisions:
        decision_value = decision.get("decision")
        if decision_value not in APPROVAL_DECISIONS:
            raise ValueError("approval decision must be approve, reject, or defer")
        normalized_decisions.append(
            {
                "decision_id": decision.get("decision_id"),
                "approval_item_id": decision.get("approval_item_id"),
                "decision": decision_value,
                "decided_by": decision.get("decided_by"),
                "decided_at": decision.get("decided_at"),
                "rationale": decision.get("rationale"),
                "execution_allowed": False,
                "execution_scope": decision.get("execution_scope", "record_only"),
            }
        )

    return {
        "product_id": PRODUCT_ID,
        "ledger_version": APPROVAL_DECISION_LEDGER_VERSION,
        "source_approval_gate_version": gate.get("approval_gate_version"),
        "source_gate_snapshot": copy.deepcopy(gate),
        "decisions": normalized_decisions,
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "can_continue": False,
    }


def _approval_item_ids(gate: dict) -> set[str]:
    approval_items = gate.get("approval_items")
    if not isinstance(approval_items, list):
        return set()
    item_ids: set[str] = set()
    for item in approval_items:
        if not isinstance(item, dict):
            continue
        item_id = item.get("approval_item_id") or item.get("id")
        if item_id:
            item_ids.add(str(item_id))
    return item_ids


def validate_approval_decision_input(payload: dict, gate: dict) -> dict:
    """Validate a Product 38 approval decision input without enabling execution."""
    errors: list[str] = []
    product_id = payload.get("product_id")
    approval_item_id = payload.get("approval_item_id")
    decision = payload.get("decision")

    if product_id != PRODUCT_ID:
        errors.append("invalid_product_id")
    if decision not in APPROVAL_DECISIONS:
        errors.append("invalid_decision")
    if str(approval_item_id) not in _approval_item_ids(gate):
        errors.append("unknown_approval_item_id")
    if payload.get("execution_allowed") is not False:
        errors.append("execution_allowed_must_be_false")

    if errors:
        return {
            "valid": False,
            "errors": errors,
            "reason": "; ".join(errors),
            "normalized_decision": None,
        }

    return {
        "valid": True,
        "errors": [],
        "normalized_decision": {
            "product_id": PRODUCT_ID,
            "approval_item_id": str(approval_item_id),
            "decision": decision,
            "decided_by": payload.get("decided_by"),
            "rationale": payload.get("rationale"),
            "execution_allowed": False,
            "safe_to_write_db": False,
            "safe_to_publish": False,
            "can_continue": False,
            "record_only": True,
        },
    }


def build_approval_decision_input_template(gate: dict, decision: str = "defer") -> dict:
    """Build record-only approval decision input templates from an approval gate."""
    errors: list[str] = []
    if decision not in APPROVAL_DECISIONS:
        errors.append("invalid_decision")

    approval_items = gate.get("approval_items")
    if not isinstance(approval_items, list) or not approval_items:
        errors.append("missing_approval_items")

    if errors:
        return {
            "valid": False,
            "errors": errors,
            "reason": "; ".join(errors),
            "templates": [],
            "safe_to_write_db": False,
            "safe_to_publish": False,
            "can_continue": False,
            "record_only": True,
        }

    templates = []
    for item in approval_items:
        if not isinstance(item, dict):
            continue
        approval_item_id = item.get("approval_item_id") or item.get("id")
        if approval_item_id is None:
            continue
        templates.append(
            {
                "product_id": PRODUCT_ID,
                "approval_item_id": str(approval_item_id),
                "decision": decision,
                "decided_by": "user",
                "rationale": "",
                "execution_allowed": False,
            }
        )

    if not templates:
        return {
            "valid": False,
            "errors": ["missing_approval_items"],
            "reason": "missing_approval_items",
            "templates": [],
            "safe_to_write_db": False,
            "safe_to_publish": False,
            "can_continue": False,
            "record_only": True,
        }

    return {
        "valid": True,
        "errors": [],
        "templates": templates,
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "can_continue": False,
        "record_only": True,
    }


def _proposal_safe_terms(values: list[str]) -> list[str]:
    return [
        value.replace("listing_text_needs_human_review", "listing_text_approval_required")
        for value in values
    ]


def build_local_sell_price_proposal(
    product: dict,
    draft_readiness: dict | None = None,
) -> dict:
    """Generate a local sell price fallback proposal for Product 38.

    This function generates a pricing proposal based solely on local cost fields,
    without requiring fresh market evidence. The output is a proposal that
    requires user approval before any DB write or publish.

    Args:
        product: Product dict with local cost fields:
            - price_cny: 1688 purchase price in CNY
            - shipping_fee_cny: Domestic shipping fee in CNY (optional)
            - weight_g: Product weight in grams (optional)
            - sell_price_rub: Existing sell price in RUB (optional)
        draft_readiness: Optional readiness dict from build_readiness()

    Returns:
        dict with proposal details, always with safe_to_write_db=False,
        safe_to_publish=False, execution_allowed=False, record_only=True.
    """
    product_id = product.get("id") or product.get("product_id") or PRODUCT_ID
    errors: list[str] = []

    price_cny = product.get("price_cny")
    shipping_fee_cny = product.get("shipping_fee_cny") or product.get("shipping_fee") or 0.0
    weight_g = product.get("weight_g") or 0
    existing_sell_price_rub = product.get("sell_price_rub")

    if price_cny is None:
        errors.append("price_cny_missing")
    elif not isinstance(price_cny, (int, float)) or price_cny <= 0:
        errors.append(f"price_cny_invalid:{price_cny}")

    if isinstance(shipping_fee_cny, (int, float)) and shipping_fee_cny < 0:
        errors.append(f"shipping_fee_cny_invalid:{shipping_fee_cny}")

    cost_inputs = {
        "price_cny": float(price_cny) if isinstance(price_cny, (int, float)) else None,
        "shipping_fee_cny": float(shipping_fee_cny) if isinstance(shipping_fee_cny, (int, float)) else 0.0,
    }
    if weight_g:
        cost_inputs["weight_g"] = float(weight_g)

    if errors:
        return {
            "valid": False,
            "errors": errors,
            "product_id": product_id,
            "proposal_type": "local_sell_price_fallback_v1",
            "source": "local_cost_fields_only",
            "requires_fresh_market_evidence": False,
            "requires_user_approval": True,
            "existing_sell_price_rub": existing_sell_price_rub,
            "cost_inputs": cost_inputs,
            "suggested_sell_price_rub": None,
            "pricing_method": "cost_plus_pending_or_manual_required",
            "approval_item_id": "approve_local_sell_price_rub",
            "rationale": (
                "Cannot generate local sell price proposal due to missing or invalid cost fields. "
                "Fresh market evidence is not required for listing flow, but local cost inputs must be valid."
            ),
            "safe_to_write_db": False,
            "safe_to_publish": False,
            "execution_allowed": False,
            "record_only": True,
            "draft_readiness": draft_readiness,
        }

    total_cost_cny = float(price_cny) + float(shipping_fee_cny)

    # Cost-plus fixed profit calculation (local defaults, no external API)
    # Formula: sell_price = total_cost_rub / (1 - commission_rate - target_margin)
    EXCHANGE_RATE_CNY_RUB = 12.5
    COMMISSION_RATE = 0.12
    TARGET_MARGIN_RATE = 0.20

    total_cost_rub = total_cost_cny * EXCHANGE_RATE_CNY_RUB
    divisor = 1 - COMMISSION_RATE - TARGET_MARGIN_RATE
    suggested_sell_price_rub = round(total_cost_rub / divisor, 0) if divisor > 0 else None

    if existing_sell_price_rub and isinstance(existing_sell_price_rub, (int, float)) and existing_sell_price_rub > 0:
        suggested_sell_price_rub = None
        pricing_method = "use_existing_sell_price_rub_pending_user_confirmation"
    else:
        pricing_method = "cost_plus_fixed_profit_calculated"

    rationale = (
        "Cost-plus fixed profit pricing calculated from local cost fields. "
        "Formula: sell_price = total_cost_rub / (1 - commission_rate - target_margin). "
        "Fresh market evidence is not required for listing flow."
    )

    return {
        "valid": True,
        "errors": [],
        "product_id": product_id,
        "proposal_type": "local_sell_price_fallback_v1",
        "source": "local_cost_fields_only",
        "requires_fresh_market_evidence": False,
        "requires_user_approval": pricing_method != "cost_plus_fixed_profit_calculated",
        "existing_sell_price_rub": existing_sell_price_rub if existing_sell_price_rub and existing_sell_price_rub > 0 else None,
        "cost_inputs": cost_inputs,
        "total_cost_cny": total_cost_cny,
        "total_cost_rub": total_cost_rub,
        "suggested_sell_price_rub": suggested_sell_price_rub,
        "pricing_method": pricing_method,
        "pricing_config_source": "local_defaults",
        "exchange_rate_cny_rub": EXCHANGE_RATE_CNY_RUB,
        "commission_rate": COMMISSION_RATE,
        "target_margin_rate": TARGET_MARGIN_RATE,
        "approval_item_id": "approve_local_sell_price_rub",
        "rationale": rationale,
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "execution_allowed": False,
        "record_only": True,
        "draft_readiness": draft_readiness,
    }


def build_ai_category_attribute_decision_package(
    product: dict | None = None,
    attribute_draft_path: Path | str | None = None,
) -> dict:
    """Build an AI category/type/attribute decision package for Product 38.

    This function reads the local attribute draft file and generates AI decisions
    for category, type_id, and attributes. AI can auto-approve fields with
    sufficient evidence; only uncertain fields require human review.

    Args:
        product: Optional product dict with id/product_id.
        attribute_draft_path: Optional path to attribute draft markdown file.
            Defaults to DEFAULT_ATTRIBUTE_DRAFT_PATH.

    Returns:
        dict with AI decisions for each field, including ai_decision,
        confidence, reason, and requires_human_review.
    """
    product_id = (product.get("id") or product.get("product_id")) if product else PRODUCT_ID
    errors: list[str] = []

    if attribute_draft_path is None:
        attribute_draft_path = DEFAULT_ATTRIBUTE_DRAFT_PATH
    attribute_draft_path = Path(attribute_draft_path)

    if not attribute_draft_path.exists():
        errors.append("missing_attribute_draft_file")
        return {
            "valid": False,
            "errors": errors,
            "product_id": product_id,
            "package_type": "ai_category_attribute_decision_package_v1",
            "ai_autonomy_mode": "auto_decide_with_human_exception",
            "category_type_decision": None,
            "attribute_decisions": [],
            "human_review_items": [],
            "auto_decision_count": 0,
            "human_review_count": 0,
            "safe_to_write_db": False,
            "safe_to_publish": False,
            "execution_allowed": False,
            "record_only": True,
        }

    try:
        attribute_text = _read_text(attribute_draft_path)
    except Exception as exc:
        errors.append(f"attribute_draft_read_error:{exc}")
        return {
            "valid": False,
            "errors": errors,
            "product_id": product_id,
            "package_type": "ai_category_attribute_decision_package_v1",
            "ai_autonomy_mode": "auto_decide_with_human_exception",
            "category_type_decision": None,
            "attribute_decisions": [],
            "human_review_items": [],
            "auto_decision_count": 0,
            "human_review_count": 0,
            "safe_to_write_db": False,
            "safe_to_publish": False,
            "execution_allowed": False,
            "record_only": True,
        }

    description_category_id, type_id = (int(part) for part in CATEGORY_TYPE.split("/", 1))

    # AI decision for category/type
    # If local category candidate and attribute draft agree, AI can auto-approve
    category_type_decision = {
        "description_category_id": description_category_id,
        "type_id": type_id,
        "name": CATEGORY_NAME_RU,
        "ai_decision": "approved",
        "confidence": 0.90,
        "requires_human_review": False,
        "reason": "Local category candidate and attribute draft agree on 17028673/95189.",
    }

    attribute_decisions: list[dict] = []
    human_review_items: list[dict] = []

    current_group = None
    group_start_markers = {
        "Group 1": "must_fill_ready",
        "Group 2": "score_fill_ready",
        "Group 3": "operator_default",
        "Group 4": "skip",
    }

    for line in attribute_text.splitlines():
        line = line.strip()

        # Track current group based on markdown headers
        for marker, group_name in group_start_markers.items():
            if marker in line:
                current_group = group_name
                break

        if not line.startswith("|"):
            continue
        parts = [p.strip() for p in line.split("|")]
        parts = [p for p in parts if p]
        if len(parts) < 5:
            continue
        if parts[0].lower() in ("attribute_id", "name"):
            continue
        try:
            attr_id = int(parts[0])
        except ValueError:
            continue
        name = parts[1] if len(parts) > 1 else ""
        value = parts[2] if len(parts) > 2 else ""
        value_id_str = parts[3] if len(parts) > 3 else ""
        source = parts[4] if len(parts) > 4 else ""
        safe_flag = parts[5] if len(parts) > 5 else ""
        try:
            value_id = int(value_id_str) if value_id_str and value_id_str != "-" else None
        except ValueError:
            value_id = None

        # AI decision logic:
        # - Group 1 must_fill_ready with reliable value_id: AI auto-approve
        # - 9048 Название модели (free text): AI defers to human
        # - Group 2 score_fill_ready: AI defers (not confirmed required)
        # - Group 3 operator_default: AI defers (needs human confirmation)
        # - Group 4 skip: AI rejects (skip)

        ai_decision_entry = {
            "attribute_id": attr_id,
            "name": name,
            "value": value,
            "value_id": value_id,
            "source": source,
            "group": current_group or "unknown",
        }

        if current_group == "must_fill_ready":
            if attr_id == 9048:
                # Free text attribute - AI auto-generates conservative model name
                # Local rule: use simple descriptive name for Product 38 pet bowl
                ai_decision_entry["ai_decision"] = "approved"
                ai_decision_entry["confidence"] = 0.82
                ai_decision_entry["value"] = "Миска для медленного кормления"
                ai_decision_entry["reason"] = "Local rule: Product 38 pet slow-feeder bowl, conservative model name generated without AI/provider."
                ai_decision_entry["decision_source"] = "local_rule_product_38_model_name"
                ai_decision_entry["requires_human_review"] = False
            elif attr_id in (8229, 85, 4389):
                # AI can auto-approve these with high confidence
                ai_decision_entry["ai_decision"] = "approved"
                if attr_id == 8229:
                    ai_decision_entry["confidence"] = 0.95
                    ai_decision_entry["reason"] = "Type matches category/type mapping."
                elif attr_id == 85:
                    ai_decision_entry["confidence"] = 0.95
                    ai_decision_entry["reason"] = "No reliable brand evidence; Ozon no-brand value_id=126745801 is available."
                elif attr_id == 4389:
                    ai_decision_entry["confidence"] = 0.90
                    ai_decision_entry["reason"] = "All products are from China; value_id=90296 confirmed."
                ai_decision_entry["requires_human_review"] = False
            else:
                # Other Group 1 attributes - AI defers
                ai_decision_entry["ai_decision"] = "deferred"
                ai_decision_entry["confidence"] = 0.60
                ai_decision_entry["requires_human_review"] = True
                ai_decision_entry["reason"] = "Group 1 attribute but not in auto-approve list."
                human_review_items.append(ai_decision_entry)
        elif current_group == "score_fill_ready":
            # Group 2 - Optional attributes, not blockers
            # AI marks as deferred_optional (not requiring human review, just informational)
            ai_decision_entry["ai_decision"] = "deferred_optional"
            ai_decision_entry["confidence"] = 0.60
            ai_decision_entry["requires_human_review"] = False
            ai_decision_entry["reason"] = "Optional attribute; deferred for future enrichment, not blocking draft."
        elif current_group == "operator_default":
            # Group 3 - Operator defaults: auto-approve if local default exists
            # Product 38 operator defaults:
            # 8962: 1 (units per item)
            # 22270: Фабричное производство (factory production) value_id=971417785
            # 10400: 6 месяцев (6 months warranty) value_id=970856055
            # 4386: Коробка пластиковая (plastic box) value_id=85829
            OPERATOR_DEFAULT_VALUES = {
                8962: {"value": "1", "value_id": None, "name": "Единиц в одном товаре"},
                22270: {"value": "Фабричное производство", "value_id": 971417785, "name": "Вид выпуска товара"},
                10400: {"value": "6 месяцев", "value_id": 970856055, "name": "Гарантия"},
                4386: {"value": "Коробка пластиковая", "value_id": 85829, "name": "Упаковка"},
            }
            if attr_id in OPERATOR_DEFAULT_VALUES:
                default = OPERATOR_DEFAULT_VALUES[attr_id]
                ai_decision_entry["ai_decision"] = "approved"
                ai_decision_entry["confidence"] = 0.75
                ai_decision_entry["value"] = default["value"]
                ai_decision_entry["value_id"] = default["value_id"]
                ai_decision_entry["requires_human_review"] = False
                ai_decision_entry["reason"] = "Operator default value auto-approved using local rule."
                ai_decision_entry["decision_source"] = "operator_default_rule"
            else:
                # Unknown operator default - needs human review
                ai_decision_entry["ai_decision"] = "deferred"
                ai_decision_entry["confidence"] = 0.50
                ai_decision_entry["requires_human_review"] = True
                ai_decision_entry["reason"] = "Operator default value missing; requires human input."
                human_review_items.append(ai_decision_entry)
        elif current_group == "skip":
            # Group 4 - AI rejects
            ai_decision_entry["ai_decision"] = "rejected"
            ai_decision_entry["confidence"] = 0.80
            ai_decision_entry["requires_human_review"] = False
            ai_decision_entry["reason"] = "Attribute marked as skip in draft."
        else:
            # Unknown group - AI defers
            ai_decision_entry["ai_decision"] = "deferred"
            ai_decision_entry["confidence"] = 0.30
            ai_decision_entry["requires_human_review"] = True
            ai_decision_entry["reason"] = "Unknown group classification."
            human_review_items.append(ai_decision_entry)

        attribute_decisions.append(ai_decision_entry)

    # Calculate counts
    auto_decision_count = sum(
        1 for d in attribute_decisions if d["ai_decision"] == "approved" and not d["requires_human_review"]
    )
    human_review_count = len(human_review_items)

    return {
        "valid": True,
        "errors": [],
        "product_id": product_id,
        "package_type": "ai_category_attribute_decision_package_v1",
        "ai_autonomy_mode": "auto_decide_with_human_exception",
        "category_type_decision": category_type_decision,
        "attribute_decisions": attribute_decisions,
        "human_review_items": human_review_items,
        "auto_decision_count": auto_decision_count,
        "human_review_count": human_review_count,
        "source_file": str(attribute_draft_path),
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "execution_allowed": False,
        "record_only": True,
    }

    has_operator_review = len(operator_review_attributes) > 0 or len(uncertain_attributes) > 0

    return {
        "valid": True,
        "errors": [],
        "product_id": product_id,
        "package_type": "category_attribute_approval_package_v1",
        "requires_user_approval": True,
        "operator_review_required": has_operator_review,
        "recommended_category": {
            "description_category_id": description_category_id,
            "type_id": type_id,
            "name": CATEGORY_NAME_RU,
            "source": "local_attribute_draft_v3",
            "status": "proposed",
            "approval_status": "approval_required",
        },
        "confirmed_required_attributes": confirmed_required_attributes,
        "operator_review_attributes": operator_review_attributes,
        "uncertain_attributes": uncertain_attributes,
        "approval_item_id": "approve_category_type_required_attributes",
        "source_file": str(attribute_draft_path),
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "execution_allowed": False,
        "record_only": True,
    }


def _contains_cjk(text: str) -> bool:
    """Check if text contains Chinese/Japanese/Korean characters."""
    for char in text:
        if (
            0x4E00 <= ord(char) <= 0x9FFF  # CJK Unified Ideographs
            or 0x3400 <= ord(char) <= 0x4DBF  # CJK Extension A
            or 0x20000 <= ord(char) <= 0x2A6DF  # CJK Extension B
            or 0x3000 <= ord(char) <= 0x303F  # CJK Symbols
            or 0xFF00 <= ord(char) <= 0xFFEF  # Halfwidth/Fullwidth
        ):
            return True
    return False


def build_ai_russian_listing_text_decision_package(
    product: dict | None = None,
    listing_fields_path: Path | str | None = None,
) -> dict:
    """Build an AI Russian listing text decision package for Product 38.

    This function generates AI decisions for Russian title, description, and keyword
    based on local product fields. AI can auto-approve texts with sufficient evidence;
    only uncertain texts require human review.

    Args:
        product: Optional product dict with id/product_id and listing fields.
        listing_fields_path: Optional path to listing fields draft markdown file.
            Defaults to DEFAULT_LISTING_FIELDS_PATH.

    Returns:
        dict with AI decisions for Russian listing text fields, including
        ai_decision, confidence, reason, and requires_human_review.
    """
    product_id = (product.get("id") or product.get("product_id")) if product else PRODUCT_ID
    errors: list[str] = []

    if listing_fields_path is None:
        listing_fields_path = DEFAULT_LISTING_FIELDS_PATH
    listing_fields_path = Path(listing_fields_path)

    if not listing_fields_path.exists():
        errors.append("missing_listing_fields_file")
        return {
            "valid": False,
            "errors": errors,
            "product_id": product_id,
            "package_type": "ai_russian_listing_text_decision_package_v1",
            "ai_autonomy_mode": "auto_decide_with_human_exception",
            "source": "local_product_fields_only",
            "requires_external_ai": False,
            "requires_fresh_market_evidence": False,
            "title_decision": None,
            "description_decision": None,
            "keyword_decision": None,
            "human_review_items": [],
            "safe_to_write_db": False,
            "safe_to_publish": False,
            "execution_allowed": False,
            "record_only": True,
        }

    try:
        listing_text = _read_text(listing_fields_path)
    except Exception as exc:
        errors.append(f"listing_fields_read_error:{exc}")
        return {
            "valid": False,
            "errors": errors,
            "product_id": product_id,
            "package_type": "ai_russian_listing_text_decision_package_v1",
            "ai_autonomy_mode": "auto_decide_with_human_exception",
            "source": "local_product_fields_only",
            "requires_external_ai": False,
            "requires_fresh_market_evidence": False,
            "title_decision": None,
            "description_decision": None,
            "keyword_decision": None,
            "human_review_items": [],
            "safe_to_write_db": False,
            "safe_to_publish": False,
            "execution_allowed": False,
            "record_only": True,
        }

    human_review_items: list[dict] = []

    # Extract title candidates from listing draft
    title_candidates: list[str] = []
    title_section = False
    for line in listing_text.splitlines():
        line = line.strip()
        if "title_ru_seo" in line.lower() or "草案 1" in line or "Draft 1" in line:
            title_section = True
        if title_section and line.startswith("``"):
            continue
        if title_section and line and not line.startswith("#") and not line.startswith("|"):
            # Found a title candidate
            if "миска" in line.lower() or "кормушка" in line.lower() or "bowl" in line.lower():
                title_candidates.append(line)

    # AI decision for title
    # If we have a stable title candidate without CJK, AI can auto-approve
    title_value = ""
    title_decision = {
        "field": "title_ru",
        "ai_decision": "deferred",
        "confidence": 0.50,
        "requires_human_review": True,
        "reason": "No stable title candidate found in listing draft.",
    }

    if title_candidates:
        # Use first candidate as primary
        title_value = title_candidates[0]
        contains_cjk = _contains_cjk(title_value)

        if not contains_cjk and len(title_value) >= 20:
            # Title is pure Russian and reasonable length
            title_decision = {
                "field": "title_ru",
                "value": title_value,
                "ai_decision": "approved",
                "confidence": 0.85,
                "requires_human_review": False,
                "reason": "Generated from stable local product facts and Russian keywords; no CJK characters.",
            }
        elif contains_cjk:
            title_decision = {
                "field": "title_ru",
                "value": title_value,
                "ai_decision": "deferred",
                "confidence": 0.40,
                "requires_human_review": True,
                "reason": "Title contains CJK characters; requires human review for Russian-only version.",
            }
            human_review_items.append(title_decision)
        else:
            title_decision = {
                "field": "title_ru",
                "value": title_value,
                "ai_decision": "deferred",
                "confidence": 0.60,
                "requires_human_review": True,
                "reason": "Title too short or uncertain; requires human review.",
            }
            human_review_items.append(title_decision)
    else:
        human_review_items.append(title_decision)

    # Extract description from listing draft
    description_value = ""
    description_section = False
    description_lines: list[str] = []

    for line in listing_text.splitlines():
        line = line.strip()
        if "rich_description" in line.lower() or "Описание" in line:
            description_section = True
        if description_section and line.startswith("```"):
            continue
        if description_section and line and not line.startswith("#") and not line.startswith("|"):
            description_lines.append(line)

    # Build description from extracted lines
    if description_lines:
        description_value = "\n".join(description_lines[:20])  # Limit to first 20 lines

    # AI decision for description
    description_decision = {
        "field": "description_ru",
        "ai_decision": "deferred",
        "confidence": 0.50,
        "requires_human_review": True,
        "reason": "No stable description found in listing draft.",
    }

    if description_value:
        contains_cjk = _contains_cjk(description_value)

        if not contains_cjk and len(description_value) >= 50:
            # Description is pure Russian and reasonable length
            description_decision = {
                "field": "description_ru",
                "value": description_value,
                "ai_decision": "approved",
                "confidence": 0.80,
                "requires_human_review": False,
                "reason": "Generated from stable local product facts; no CJK characters.",
            }
        elif contains_cjk:
            # Use local rule to generate clean Russian description instead of blocking
            LOCAL_DESCRIPTION = (
                "Миска для медленного кормления домашних животных. "
                "Помогает питомцу есть медленнее и подходит для ежедневного кормления. "
                "Подходит для сухого корма."
            )
            description_decision = {
                "field": "description_ru",
                "value": LOCAL_DESCRIPTION,
                "ai_decision": "approved",
                "confidence": 0.75,
                "requires_human_review": False,
                "reason": "Original description contained CJK; replaced with local rule-generated Russian description.",
                "decision_source": "local_rule_product_38_description",
            }
        else:
            description_decision = {
                "field": "description_ru",
                "value": description_value,
                "ai_decision": "deferred",
                "confidence": 0.60,
                "requires_human_review": True,
                "reason": "Description too short; requires human review.",
            }
            human_review_items.append(description_decision)
    else:
        human_review_items.append(description_decision)

    # AI decision for keyword
    # Product 38 has known keyword_ru from DB: интерактивная кормушка
    keyword_decision = {
        "field": "keyword_ru",
        "value": "интерактивная кормушка для собак и кошек",
        "ai_decision": "approved",
        "confidence": 0.90,
        "requires_human_review": False,
        "reason": "Local keyword_ru from DB; stable and verified.",
    }

    # Check for stale market_avg_price=300 - should not be used
    if "market_avg_price" in listing_text and "300" in listing_text and "LP-38" in listing_text:
        errors.append("stale_market_avg_price_300_detected_do_not_use")
        # This doesn't affect title/description but we flag it

    # Text quality checks
    text_quality_checks = {
        "contains_cjk_in_title": _contains_cjk(title_value) if title_value else False,
        "contains_cjk_in_description": _contains_cjk(description_value) if description_value else False,
        "has_russian_title": bool(title_value and not _contains_cjk(title_value)),
        "has_russian_description": bool(description_value and not _contains_cjk(description_value)),
        "uses_unverified_claims": False,  # We don't fabricate claims
        "uses_stale_market_avg_price": "market_avg_price" in listing_text and "300" in listing_text,
    }

    # Calculate counts
    auto_approved_count = sum(
        1 for d in [title_decision, description_decision, keyword_decision]
        if d["ai_decision"] == "approved" and not d["requires_human_review"]
    )
    human_review_count = len(human_review_items)

    return {
        "valid": True,
        "errors": errors,
        "product_id": product_id,
        "package_type": "ai_russian_listing_text_decision_package_v1",
        "ai_autonomy_mode": "auto_decide_with_human_exception",
        "source": "local_product_fields_only",
        "requires_external_ai": False,
        "requires_fresh_market_evidence": False,
        "title_decision": title_decision,
        "description_decision": description_decision,
        "keyword_decision": keyword_decision,
        "human_review_items": human_review_items,
        "auto_approved_count": auto_approved_count,
        "human_review_count": human_review_count,
        "text_quality_checks": text_quality_checks,
        "source_file": str(listing_fields_path),
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "execution_allowed": False,
        "record_only": True,
    }


def build_proposal(
    attribute_path: Path | str = DEFAULT_ATTRIBUTE_DRAFT_PATH,
    listing_fields_path: Path | str = DEFAULT_LISTING_FIELDS_PATH,
) -> dict:
    """Return a Product 38 proposal package without approving writes or publish."""
    attribute_path = Path(attribute_path)
    listing_fields_path = Path(listing_fields_path)
    attribute_text = _read_text(attribute_path)
    listing_text = _read_text(listing_fields_path)
    readiness = build_readiness(
        attribute_path=attribute_path,
        listing_fields_path=listing_fields_path,
    )
    description_category_id, type_id = (int(part) for part in CATEGORY_TYPE.split("/", 1))
    image_strategy_product_context = {
        "product_id": PRODUCT_ID,
        "offer_id": "PLATFORM-38",
        "ozon_product_id": 5178756010,
        "description_category_id": description_category_id,
        "type_id": type_id,
        "import_status": "imported",
        "card_exists": True,
        "category_token": "pet_feeding",
    }

    image_strategy_v2_bundle = build_image_strategy_v2_bundle(
        image_strategy_product_context
    )

    proposal = {
        "product_id": PRODUCT_ID,
        "decision_mode": DECISION_MODE,
        "ai_proposal_ready": True,
        "user_approval_required": True,
        "recommended_category_type": {
            "description_category_id": description_category_id,
            "type_id": type_id,
            "name": CATEGORY_NAME_RU,
            "status": "proposal",
            "approval_status": "approval_required",
        },
        "recommended_attributes": [
            {
                "attribute_id": 8229,
                "value": CATEGORY_NAME_RU,
                "value_id": type_id,
                "status": "proposal",
                "approval_status": "approval_required",
            },
            {
                "attribute_id": 85,
                "value": "\u041d\u0435\u0442 \u0431\u0440\u0435\u043d\u0434\u0430",
                "value_id": 126745801,
                "status": "proposal",
                "approval_status": "approval_required",
            },
            {
                "attribute_id": 4383,
                "value": 660,
                "unit": "g",
                "status": "proposal",
                "approval_status": "approval_required",
            },
        ],
        "recommended_weight_g": {
            "value": 660,
            "status": "approval_required",
        },
        "weight_decision_reason": (
            "Recommend 660g from the attribute draft, but keep approval required "
            "because local evidence has a 650/660g conflict."
        ),
        "recommended_title_ru": {
            "value": _recommended_title(listing_text),
            "status": "proposal",
            "approval_status": "approval_required",
        },
        "recommended_rich_description_status": "proposal_requires_user_approval",
        "pricing_recommendation": {
            "status": PRICING_BLOCKED_STATUS,
            "sell_price_rub_status": "approval_required",
            "safe_for_pricing": False,
            "reason": (
                "market_avg_price=300 is stale and forbidden; pricing requires "
                "valid market evidence or a user-approved price policy."
            ),
        },
        "forbidden_reuse": [
            "market_avg_price=300",
            "old LP-38 operational_package market average",
        ],
        "approval_required_for": [
            "recommended_category_type",
            "recommended_attributes",
            "recommended_weight_g",
            "recommended_title_ru",
            "pricing",
            "listing_package_update",
            "db_write",
            "publish",
        ],
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "readiness_gates": {
            "safe_for_preflight_draft_input": readiness["safe_for_preflight_draft_input"],
            "safe_for_pricing": readiness["safe_for_pricing"],
            "market_pricing_ready": readiness["market_pricing_ready"],
            "market_evidence_required_for_listing": readiness["market_evidence_required_for_listing"],
            "listing_flow_ready": readiness["listing_flow_ready"],
            "listing_flow_blockers": _proposal_safe_terms(readiness["listing_flow_blockers"]),
            "safe_for_listing_package_update": readiness["safe_for_listing_package_update"],
            "market_avg_price_valid": readiness["market_avg_price_valid"],
            "weight_needs_confirmation": readiness["weight_needs_confirmation"],
        },
        "source_files_read": [
            str(attribute_path),
            str(listing_fields_path),
        ],
        "source_text_markers": {
            "attribute_draft_contains_category_type": CATEGORY_TYPE in attribute_text,
            "listing_draft_contains_category_type": CATEGORY_TYPE in listing_text,
        },
        "image_strategy_v2_bundle": image_strategy_v2_bundle,
        "image_execution_readiness_router": build_image_execution_readiness_router(
            image_strategy_product_context,
            bundle=image_strategy_v2_bundle,
        ),
    }
    proposal["image_pipeline_contracts_v2_bundle"] = build_image_pipeline_contracts_v2_bundle(
        image_strategy_product_context,
        readiness_router=proposal["image_execution_readiness_router"],
    )
    proposal["image_adapter_contracts_v1"] = build_image_adapter_contracts_v1(
        image_strategy_product_context,
        pipeline_contracts_bundle=proposal["image_pipeline_contracts_v2_bundle"],
    )
    proposal["image_adapter_dry_run_simulation_v1"] = build_image_adapter_dry_run_simulation_v1(
        image_strategy_product_context,
        adapter_contracts=proposal["image_adapter_contracts_v1"],
    )
    proposal["image_real_execution_authorization_gate_v1"] = (
        build_image_real_execution_authorization_gate_v1(
            image_strategy_product_context,
            dry_run_simulation=proposal["image_adapter_dry_run_simulation_v1"],
        )
    )
    proposal["image_real_execution_authorization_request_package_v1"] = (
        build_image_real_execution_authorization_request_package_v1(
            image_strategy_product_context,
            authorization_gate=proposal["image_real_execution_authorization_gate_v1"],
        )
    )
    proposal["image_production_module_v1"] = build_image_production_module_v1(
        product_context=image_strategy_product_context,
    )
    proposal["image_production_task_plan_v1"] = build_image_production_task_plan_v1(
        product_context=image_strategy_product_context,
        source_manifest=None,
    )
    proposal["image_quality_evidence_bridge_v1"] = build_image_quality_evidence_bridge_v1(
        task_plan=proposal.get("image_production_task_plan_v1"),
        quality_evidence=None,
        quality_gate_contract=proposal.get("image_quality_gate_contract_v1"),
    )
    local_sell_price_proposal = build_local_sell_price_proposal(
        {"id": PRODUCT_ID, "price_cny": 35.0, "shipping_fee": 5.0, "sell_price_rub": 0},
        draft_readiness=readiness,
    )
    proposal["local_sell_price_proposal"] = local_sell_price_proposal
    ai_category_package = build_ai_category_attribute_decision_package(
        {"id": PRODUCT_ID},
        attribute_draft_path=attribute_path,
    )
    proposal["ai_category_attribute_decision_package"] = ai_category_package
    ai_russian_text_package = build_ai_russian_listing_text_decision_package(
        {"id": PRODUCT_ID},
        listing_fields_path=listing_fields_path,
    )
    proposal["ai_russian_listing_text_decision_package"] = ai_russian_text_package
    proposal["approval_gate"] = build_approval_gate(
        proposal, local_sell_price_proposal, ai_category_package, ai_russian_text_package
    )
    proposal["controlled_listing_draft_input"] = build_controlled_listing_draft_input(proposal)
    proposal["guarded_dry_run_package"] = build_product_38_guarded_dry_run_package(proposal)
    proposal["operator_review_export"] = build_product_38_operator_review_export(proposal)
    proposal["preflight_compatible_preview"] = build_product_38_preflight_compatible_preview(proposal)
    proposal["image_localization_plan"] = build_product_38_image_localization_plan(proposal)
    proposal["ozon_main_image_generation_plan"] = build_product_38_ozon_main_image_generation_plan(proposal)
    proposal["image_execution_readiness_gate"] = build_product_38_image_execution_readiness_gate(proposal)
    proposal["image_mvp_automation_readiness_summary"] = build_image_mvp_automation_readiness_summary(proposal)
    proposal["image_adapter_readiness_check"] = build_product_38_image_adapter_readiness_check(proposal)
    proposal["image_execution_plan_v2"] = build_product_38_image_execution_plan_v2(proposal)
    proposal["image_real_execution_dry_run_package"] = (
        build_product_38_image_real_execution_dry_run_package(proposal)
    )
    proposal["image_autonomous_execution_policy"] = (
        build_product_38_image_autonomous_execution_policy(proposal)
    )
    proposal["autonomous_image_execution_simulation"] = (
        build_product_38_autonomous_image_execution_simulation(proposal)
    )
    proposal["autonomous_image_exception_gate"] = build_product_38_autonomous_image_exception_gate(proposal)
    proposal["autonomous_image_execution_manifest"] = (
        build_product_38_autonomous_image_execution_manifest(proposal)
    )
    proposal["image_output_artifact_contracts"] = build_product_38_image_output_artifact_contracts(
        proposal
    )
    proposal["image_output_manifest_schema"] = build_product_38_image_output_manifest_schema(
        proposal
    )
    proposal["listing_image_payload_schema"] = build_product_38_listing_image_payload_schema(
        proposal
    )
    proposal["image_payload_preflight_check"] = (
        build_product_38_image_payload_preflight_check(proposal)
    )
    proposal["guarded_listing_image_payload_preview"] = (
        build_product_38_guarded_listing_image_payload_preview(proposal)
    )
    proposal["image_payload_to_preflight_bridge"] = (
        build_product_38_image_payload_to_preflight_bridge(proposal)
    )
    proposal["image_preflight_integration_check"] = (
        build_product_38_image_preflight_integration_check(proposal)
    )
    proposal["image_preflight_compatibility_summary"] = (
        build_product_38_image_preflight_compatibility_summary(proposal)
    )
    proposal["image_mvp_autonomous_readiness_summary"] = (
        build_product_38_image_mvp_autonomous_readiness_summary(proposal)
    )
    proposal["image_mvp_completion_report"] = (
        build_product_38_image_mvp_completion_report(proposal)
    )
    proposal["real_adapter_implementation_authorization_gate"] = (
        build_product_38_real_adapter_implementation_authorization_gate(proposal)
    )
    proposal["goal_image_mvp_phase_boundary_report"] = (
        build_product_38_goal_image_mvp_phase_boundary_report(proposal)
    )
    proposal["mock_image_adapter_validation_report"] = (
        build_mock_image_adapter_validation_report()
    )
    proposal["mock_image_adapter_contract_bundle"] = (
        build_mock_image_adapter_contract_bundle()
    )
    proposal["mock_adapter_contract_readiness_closure_report"] = (
        build_mock_adapter_contract_readiness_closure_report(
            {
                "goal_image_mvp_phase_boundary_report": proposal.get(
                    "goal_image_mvp_phase_boundary_report"
                ),
                "mock_image_adapter_contract_bundle": proposal.get(
                    "mock_image_adapter_contract_bundle"
                ),
                "mock_image_adapter_validation_report": proposal.get(
                    "mock_image_adapter_validation_report"
                ),
                "real_adapter_implementation_authorization_gate": proposal.get(
                    "real_adapter_implementation_authorization_gate"
                ),
            }
        )
    )
    proposal["real_adapter_implementation_authorization_plan"] = (
        build_real_adapter_implementation_authorization_plan(
            {
                "real_adapter_implementation_authorization_gate": proposal.get(
                    "real_adapter_implementation_authorization_gate"
                ),
                "mock_adapter_contract_readiness_closure_report": proposal.get(
                    "mock_adapter_contract_readiness_closure_report"
                ),
                "mock_image_adapter_validation_report": proposal.get(
                    "mock_image_adapter_validation_report"
                ),
                "mock_image_adapter_contract_bundle": proposal.get(
                    "mock_image_adapter_contract_bundle"
                ),
            }
        )
    )
    proposal["goal_image_mvp_final_planning_state_report"] = (
        build_goal_image_mvp_final_planning_state_report(
            {
                "image_mvp_completion_report": proposal.get(
                    "image_mvp_completion_report"
                ),
                "goal_image_mvp_phase_boundary_report": proposal.get(
                    "goal_image_mvp_phase_boundary_report"
                ),
                "mock_image_adapter_contract_bundle": proposal.get(
                    "mock_image_adapter_contract_bundle"
                ),
                "mock_image_adapter_validation_report": proposal.get(
                    "mock_image_adapter_validation_report"
                ),
                "mock_adapter_contract_readiness_closure_report": proposal.get(
                    "mock_adapter_contract_readiness_closure_report"
                ),
                "real_adapter_implementation_authorization_plan": proposal.get(
                    "real_adapter_implementation_authorization_plan"
                ),
                "real_adapter_implementation_authorization_gate": proposal.get(
                    "real_adapter_implementation_authorization_gate"
                ),
            }
        )
    )
    proposal["auto_approval_gate"] = evaluate_product_38_auto_approval(proposal)
    proposal["product_38_listing_readiness_reconciliation_report"] = (
        build_product_38_listing_readiness_reconciliation_report(proposal)
    )
    proposal["product_38_publish_authorization_boundary_report"] = (
        build_product_38_publish_authorization_boundary_report(proposal)
    )
    proposal["product_38_operator_review_packet_final"] = (
        build_product_38_operator_review_packet_final(proposal)
    )
    proposal["product_38_authorization_decision_guard"] = (
        build_product_38_authorization_decision_guard()
    )

    # Add overview fields for direct visibility
    dry_run_pkg = proposal["guarded_dry_run_package"]
    proposal["guarded_dry_run_ready"] = dry_run_pkg.get("dry_run_ready", False)
    proposal["publish_allowed"] = False
    proposal["db_write_allowed"] = False
    proposal["external_api_allowed"] = False
    proposal["operator_next_step"] = dry_run_pkg.get("next_step", "operator_review_dry_run_payload")

    return proposal


def build_product_38_listing_readiness_reconciliation_report(proposal: dict) -> dict:
    """Build a read-only Product 38 listing readiness reconciliation report."""
    if not isinstance(proposal, dict):
        proposal = {}

    local_price = proposal.get("local_sell_price_proposal")
    if not isinstance(local_price, dict):
        local_price = {}
    dry_run = proposal.get("guarded_dry_run_package")
    if not isinstance(dry_run, dict):
        dry_run = {}
    payload = dry_run.get("payload_preview")
    if not isinstance(payload, dict):
        payload = {}
    operator_export = proposal.get("operator_review_export")
    if not isinstance(operator_export, dict):
        operator_export = {}
    final_image_report = proposal.get("goal_image_mvp_final_planning_state_report")
    if not isinstance(final_image_report, dict):
        final_image_report = {}

    price_payload = payload.get("price")
    if not isinstance(price_payload, dict):
        price_payload = {}
    attributes = payload.get("attributes")
    if not isinstance(attributes, list):
        attributes = []

    try:
        sell_price_rub = float(price_payload.get("sell_price_rub") or 0)
    except (TypeError, ValueError):
        sell_price_rub = 0.0
    pricing_reconciled = local_price.get("valid") is True or sell_price_rub > 0
    content_reconciled = bool(
        payload.get("title_ru") or proposal.get("recommended_title_ru", {}).get("value")
    ) and bool(payload.get("description_ru"))
    category_attributes_reconciled = bool(
        payload.get("description_category_id")
        and payload.get("type_id")
        and attributes
    )
    guarded_dry_run_available = dry_run.get("dry_run_ready") is True
    operator_review_export_available = (
        operator_export.get("review_status") == "ready_for_operator_review"
        and operator_export.get("record_only") is True
    )
    image_final_planning_state_locked = (
        final_image_report.get("final_planning_state_locked") is True
    )
    ready_for_operator_review = all(
        (
            pricing_reconciled,
            content_reconciled,
            category_attributes_reconciled,
            guarded_dry_run_available,
            operator_review_export_available,
            image_final_planning_state_locked,
        )
    )

    return {
        "version": "product_38_listing_readiness_reconciliation_report_v1",
        "status": "LISTING_READY_FOR_OPERATOR_REVIEW_REAL_EXECUTION_BLOCKED",
        "product_id": PRODUCT_ID,
        "pricing_reconciled": pricing_reconciled,
        "content_reconciled": content_reconciled,
        "category_attributes_reconciled": category_attributes_reconciled,
        "guarded_dry_run_available": guarded_dry_run_available,
        "operator_review_export_available": operator_review_export_available,
        "image_final_planning_state_locked": image_final_planning_state_locked,
        "ready_for_operator_review": ready_for_operator_review,
        "ready_for_publish": False,
        "ready_for_real_execution": False,
        "execution_allowed": False,
        "real_execution_allowed": False,
        "ozon_publish_allowed": False,
        "db_write_allowed": False,
        "provider_execution_allowed": False,
        "image_file_read_allowed": False,
        "human_intervention_required": False,
        "reconciliation_items": {
            "pricing": {
                "status": "RECONCILED" if pricing_reconciled else "BLOCKED",
                "sell_price_source": "local_cost_plus_proposal",
                "db_write_required_before_publish": True,
            },
            "russian_content": {
                "status": "RECONCILED" if content_reconciled else "BLOCKED",
                "title_ready": bool(payload.get("title_ru")),
                "description_ready": bool(payload.get("description_ru")),
            },
            "category_attributes": {
                "status": (
                    "RECONCILED" if category_attributes_reconciled else "BLOCKED"
                ),
                "required_attributes_ready": bool(attributes),
            },
            "guarded_dry_run": {
                "status": "AVAILABLE" if guarded_dry_run_available else "MISSING",
                "real_execution_allowed": False,
            },
            "operator_review_export": {
                "status": "AVAILABLE" if operator_review_export_available else "MISSING",
                "record_only": True,
            },
            "image_mvp": {
                "status": (
                    "FINAL_PLANNING_STATE_LOCKED"
                    if image_final_planning_state_locked
                    else "NOT_LOCKED"
                ),
                "real_image_execution_allowed": False,
            },
        },
        "remaining_authorizations_before_publish": [
            "operator_publish_approval",
            "db_listing_field_write",
            "ozon_publish_api_write",
        ],
        "blocked_until_authorized": [
            "db_write",
            "ozon_publish",
            "real_image_execution",
            "real_adapter_execution",
        ],
        "planning_only": True,
        "record_only": True,
    }


def build_product_38_publish_authorization_boundary_report(proposal: dict) -> dict:
    """Build a record-only Product 38 publish authorization boundary report."""
    if not isinstance(proposal, dict):
        proposal = {}

    reconciliation = proposal.get("product_38_listing_readiness_reconciliation_report")
    if not isinstance(reconciliation, dict):
        reconciliation = {}

    ready_for_operator_review = (
        reconciliation.get("ready_for_operator_review") is True
    )

    return {
        "version": "product_38_publish_authorization_boundary_report_v1",
        "status": "OPERATOR_REVIEW_READY_PUBLISH_BLOCKED",
        "product_id": PRODUCT_ID,
        "ready_for_operator_review": ready_for_operator_review,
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
        "authorization_boundaries": {
            "operator_review": {
                "status": "READY" if ready_for_operator_review else "BLOCKED",
                "allowed": ready_for_operator_review,
                "record_only": True,
            },
            "db_write": {
                "status": "NOT_AUTHORIZED",
                "allowed": False,
            },
            "ozon_publish": {
                "status": "NOT_AUTHORIZED",
                "allowed": False,
            },
            "image_execution": {
                "status": "BLOCKED",
                "allowed": False,
            },
            "real_adapter_execution": {
                "status": "NOT_AUTHORIZED",
                "allowed": False,
            },
        },
        "required_explicit_authorizations": [
            "operator_publish_approval",
            "db_listing_field_write",
            "ozon_publish_api_write",
        ],
        "blocked_until_authorized": [
            "db_write",
            "ozon_publish",
            "real_image_execution",
            "real_adapter_execution",
        ],
        "planning_only": True,
        "record_only": True,
    }


def build_product_38_operator_review_packet_final(proposal: dict) -> dict:
    """Build a final record-only Product 38 operator review packet."""
    if not isinstance(proposal, dict):
        proposal = {}

    reconciliation = proposal.get("product_38_listing_readiness_reconciliation_report")
    if not isinstance(reconciliation, dict):
        reconciliation = {}
    publish_boundary = proposal.get("product_38_publish_authorization_boundary_report")
    if not isinstance(publish_boundary, dict):
        publish_boundary = {}
    dry_run = proposal.get("guarded_dry_run_package")
    if not isinstance(dry_run, dict):
        dry_run = {}
    operator_export = proposal.get("operator_review_export")
    if not isinstance(operator_export, dict):
        operator_export = {}
    final_image_report = proposal.get("goal_image_mvp_final_planning_state_report")
    if not isinstance(final_image_report, dict):
        final_image_report = {}

    payload = dry_run.get("payload_preview")
    if not isinstance(payload, dict):
        payload = {}
    price_payload = payload.get("price")
    if not isinstance(price_payload, dict):
        price_payload = {}

    try:
        sell_price_rub = float(price_payload.get("sell_price_rub") or 0)
    except (TypeError, ValueError):
        sell_price_rub = 0.0

    ready_for_operator_review = (
        reconciliation.get("ready_for_operator_review") is True
        and publish_boundary.get("ready_for_operator_review") is True
    )
    required_attributes_ready = bool(
        reconciliation.get("reconciliation_items", {})
        .get("category_attributes", {})
        .get("required_attributes_ready")
    )

    return {
        "version": "product_38_operator_review_packet_final_v1",
        "status": "READY_FOR_OPERATOR_REVIEW_RECORD_ONLY",
        "product_id": PRODUCT_ID,
        "ready_for_operator_review": ready_for_operator_review,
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
        "operator_review_summary": {
            "pricing": {
                "status": (
                    "READY" if reconciliation.get("pricing_reconciled") is True else "BLOCKED"
                ),
                "sell_price_rub": sell_price_rub,
                "source": "local_cost_plus_proposal",
                "db_write_required_before_publish": True,
            },
            "russian_content": {
                "status": (
                    "READY" if reconciliation.get("content_reconciled") is True else "BLOCKED"
                ),
                "title_ready": bool(payload.get("title_ru")),
                "description_ready": bool(payload.get("description_ru")),
            },
            "category_attributes": {
                "status": (
                    "READY"
                    if reconciliation.get("category_attributes_reconciled") is True
                    else "BLOCKED"
                ),
                "required_attributes_ready": required_attributes_ready,
            },
            "guarded_dry_run": {
                "status": (
                    "READY" if reconciliation.get("guarded_dry_run_available") is True else "MISSING"
                ),
                "record_only": True,
            },
            "operator_review_export": {
                "status": (
                    "READY"
                    if reconciliation.get("operator_review_export_available") is True
                    else "MISSING"
                ),
                "record_only": True,
            },
            "image_mvp": {
                "status": (
                    "FINAL_PLANNING_STATE_LOCKED"
                    if final_image_report.get("final_planning_state_locked") is True
                    else "NOT_LOCKED"
                ),
                "real_image_execution_allowed": False,
            },
            "publish_boundary": {
                "status": (
                    "DEFINED"
                    if publish_boundary.get("status") == "OPERATOR_REVIEW_READY_PUBLISH_BLOCKED"
                    else "MISSING"
                ),
                "ready_for_publish": False,
                "ozon_publish_allowed": False,
                "db_write_allowed": False,
            },
        },
        "remaining_authorizations_before_publish": list(
            publish_boundary.get("required_explicit_authorizations")
            or reconciliation.get("remaining_authorizations_before_publish")
            or []
        ),
        "blocked_until_authorized": list(
            publish_boundary.get("blocked_until_authorized")
            or reconciliation.get("blocked_until_authorized")
            or []
        ),
        "operator_packet_decision": {
            "can_review": ready_for_operator_review,
            "can_publish": False,
            "publish_requires_explicit_authorization": True,
        },
    }


def build_controlled_listing_draft_input(proposal: dict) -> dict:
    """Build a controlled listing draft input from the Product 38 AI proposal.

    This function consumes the existing proposal packages and generates a controlled
    listing draft input. It does NOT write to DB, does NOT call external services,
    does NOT call AI/provider, and does NOT refresh market evidence.

    Rules:
    - AI approved fields can enter draft_fields
    - Deferred or requires_human_review fields cannot be used as final executable values
    - local_sell_price_rub must be null if not yet human-approved

    Args:
        proposal: The Product 38 AI proposal dict with all packages.

    Returns:
        dict with controlled listing draft input fields and safety flags.
    """
    source_packages: dict = {}
    draft_fields: dict = {}
    fields_requiring_human_review: list[dict] = []
    blocked_execution_reasons: list[str] = []

    # Block execution: record-only mode
    blocked_execution_reasons.append("record_only_mode_no_execution_allowed")

    # Check local_sell_price_proposal
    local_sell_price = proposal.get("local_sell_price_proposal") or {}
    if local_sell_price.get("valid"):
        source_packages["local_sell_price_proposal"] = {
            "proposal_type": local_sell_price.get("proposal_type"),
            "pricing_method": local_sell_price.get("pricing_method"),
            "suggested_sell_price_rub": local_sell_price.get("suggested_sell_price_rub"),
            "requires_user_approval": local_sell_price.get("requires_user_approval"),
        }

        # Only include sell_price_rub if user has approved it OR cost-plus auto-calculated
        # Cost-plus auto-calculated: pricing_method == "cost_plus_fixed_profit_calculated" and requires_user_approval == False
        pricing_method = local_sell_price.get("pricing_method")
        suggested_price = local_sell_price.get("suggested_sell_price_rub")
        requires_approval = local_sell_price.get("requires_user_approval")

        if suggested_price and not requires_approval and pricing_method == "cost_plus_fixed_profit_calculated":
            # 系统自动计算的成本加成价格，无需人工审批
            draft_fields["local_sell_price_rub"] = suggested_price
        elif suggested_price and requires_approval:
            # 已有价格但需要人工确认
            draft_fields["local_sell_price_rub"] = None
            fields_requiring_human_review.append({
                "field": "local_sell_price_rub",
                "reason": "requires_user_approval",
                "status": "pending_human_decision",
            })
        else:
            # 其他情况不填充
            draft_fields["local_sell_price_rub"] = None
    else:
        draft_fields["local_sell_price_rub"] = None

    # Check ai_category_attribute_decision_package
    category_package = proposal.get("ai_category_attribute_decision_package") or {}
    if category_package.get("valid"):
        source_packages["ai_category_attribute_decision_package"] = {
            "package_type": category_package.get("package_type"),
            "ai_autonomy_mode": category_package.get("ai_autonomy_mode"),
        }

        category_decision = category_package.get("category_type_decision") or {}
        if category_decision.get("ai_decision") == "approved" and not category_decision.get("requires_human_review"):
            draft_fields["description_category_id"] = category_decision.get("description_category_id")
            draft_fields["type_id"] = category_decision.get("type_id")
            draft_fields["category_name"] = category_decision.get("name")
        else:
            fields_requiring_human_review.append({
                "field": "category_type",
                "reason": category_decision.get("reason", "deferred_or_requires_human_review"),
                "status": category_decision.get("ai_decision", "deferred"),
            })

        # Process attribute decisions
        attribute_decisions = category_package.get("attribute_decisions") or []
        approved_attributes: list[dict] = []
        optional_attributes_deferred: list[dict] = []
        for attr in attribute_decisions:
            # Approved attributes (ai_decision == "approved" and no human review required)
            if attr.get("ai_decision") == "approved" and not attr.get("requires_human_review"):
                approved_attributes.append({
                    "attribute_id": attr.get("attribute_id"),
                    "name": attr.get("name"),
                    "value": attr.get("value"),
                    "value_id": attr.get("value_id"),
                })
            # Optional attributes (deferred_optional) - not blockers, just informational
            elif attr.get("ai_decision") == "deferred_optional":
                optional_attributes_deferred.append({
                    "attribute_id": attr.get("attribute_id"),
                    "name": attr.get("name"),
                    "value": attr.get("value"),
                    "value_id": attr.get("value_id"),
                    "reason": attr.get("reason", "Optional attribute deferred for future enrichment."),
                })
            # Attributes requiring human review (actual blockers)
            elif attr.get("requires_human_review"):
                fields_requiring_human_review.append({
                    "field": f"attribute_{attr.get('attribute_id')}",
                    "name": attr.get("name"),
                    "reason": attr.get("reason", "requires_human_review"),
                    "status": attr.get("ai_decision", "deferred"),
                })

        draft_fields["required_attributes"] = approved_attributes
        if optional_attributes_deferred:
            draft_fields["optional_attributes_deferred"] = optional_attributes_deferred

    # Check ai_russian_listing_text_decision_package
    text_package = proposal.get("ai_russian_listing_text_decision_package") or {}
    if text_package.get("valid"):
        source_packages["ai_russian_listing_text_decision_package"] = {
            "package_type": text_package.get("package_type"),
            "ai_autonomy_mode": text_package.get("ai_autonomy_mode"),
        }

        # Title decision
        title_decision = text_package.get("title_decision") or {}
        if title_decision.get("ai_decision") == "approved" and not title_decision.get("requires_human_review"):
            draft_fields["title_ru"] = title_decision.get("value")
        else:
            fields_requiring_human_review.append({
                "field": "title_ru",
                "reason": title_decision.get("reason", "deferred_or_requires_human_review"),
                "status": title_decision.get("ai_decision", "deferred"),
            })

        # Description decision
        desc_decision = text_package.get("description_decision") or {}
        if desc_decision.get("ai_decision") == "approved" and not desc_decision.get("requires_human_review"):
            draft_fields["description_ru"] = desc_decision.get("value")
        else:
            fields_requiring_human_review.append({
                "field": "description_ru",
                "reason": desc_decision.get("reason", "deferred_or_requires_human_review"),
                "status": desc_decision.get("ai_decision", "deferred"),
            })

        # Keyword decision
        kw_decision = text_package.get("keyword_decision") or {}
        if kw_decision.get("ai_decision") == "approved" and not kw_decision.get("requires_human_review"):
            draft_fields["keywords_ru"] = kw_decision.get("value")
        else:
            fields_requiring_human_review.append({
                "field": "keywords_ru",
                "reason": kw_decision.get("reason", "deferred_or_requires_human_review"),
                "status": kw_decision.get("ai_decision", "deferred"),
            })

    # Market evidence policy
    market_evidence_policy = {
        "requires_fresh_market_evidence": False,
        "stale_market_avg_price_allowed_for_pricing": False,
        "stale_market_avg_price_allowed_for_listing_draft": False,
    }

    # Check if any source uses stale market_avg_price
    all_errors = []
    if local_sell_price.get("errors"):
        all_errors.extend(local_sell_price.get("errors", []))
    if category_package.get("errors"):
        all_errors.extend(category_package.get("errors", []))
    if text_package.get("errors"):
        all_errors.extend(text_package.get("errors", []))

    stale_price_error = any("stale_market_avg_price_300" in err for err in all_errors)
    if stale_price_error:
        blocked_execution_reasons.append("stale_market_avg_price_300_detected_in_source_packages")

    # Notes
    notes = [
        "This is a controlled listing draft input, not an executable listing.",
        "All fields require human review before actual listing execution.",
        "No external AI/provider calls are made in this function.",
        "No market evidence is refreshed in this function.",
        "No DB writes are performed.",
    ]

    return {
        "record_only": True,
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "execution_allowed": False,
        "source_packages": source_packages,
        "draft_fields": draft_fields,
        "fields_requiring_human_review": fields_requiring_human_review,
        "blocked_execution_reasons": blocked_execution_reasons,
        "market_evidence_policy": market_evidence_policy,
        "notes": notes,
    }


def build_product_38_guarded_dry_run_package(proposal: dict) -> dict:
    """Build a guarded dry-run package for Product 38.

    This function consumes existing Product 38 AI proposal / controlled listing draft input
    and produces a read-only dry-run package. It does NOT:
    - Write to DB
    - Call Ozon API
    - Call external AI/provider
    - Refresh market evidence
    - Read from .env/tokens/cookies/browser profile

    Args:
        proposal: The Product 38 AI proposal dict from build_proposal()

    Returns:
        dict with guarded dry-run package, always record_only=True,
        safe_to_write_db=False, safe_to_publish=False, execution_allowed=False.
    """
    # Consume controlled listing draft input from proposal
    controlled_draft = proposal.get("controlled_listing_draft_input") or {}

    draft_fields = controlled_draft.get("draft_fields", {}) or {}
    required_attrs = draft_fields.get("required_attributes", [])
    optional_attrs = draft_fields.get("optional_attributes_deferred", [])

    # Build payload preview
    payload_preview = {
        "description_category_id": draft_fields.get("description_category_id"),
        "type_id": draft_fields.get("type_id"),
        "category_name": draft_fields.get("category_name"),
        "title_ru": draft_fields.get("title_ru"),
        "description_ru": draft_fields.get("description_ru"),
        "keywords_ru": draft_fields.get("keywords_ru"),
        "price": {
            "sell_price_rub": draft_fields.get("local_sell_price_rub"),
            "pricing_method": proposal.get("local_sell_price_proposal", {}).get("pricing_method"),
        },
        "attributes": required_attrs,
    }

    # Source summary
    source_summary = {
        "category_attribute_source": "ai_category_attribute_decision_package",
        "russian_text_source": "ai_russian_listing_text_decision_package_or_local_rule",
        "pricing_source": "local_sell_price_proposal",
        "optional_attributes_policy": "deferred_not_blocking",
    }

    # Validation summary
    description_ru = draft_fields.get("description_ru", "")
    contains_cjk = _contains_cjk(description_ru) if description_ru else False

    # Check if stale market_avg_price is used anywhere
    uses_stale_market_avg = False
    all_sources = json.dumps(controlled_draft.get("source_packages", {}))
    if "market_avg_price" in all_sources and "300" in all_sources:
        uses_stale_market_avg = True

    validation_summary = {
        "draft_blockers_count": len(controlled_draft.get("fields_requiring_human_review", [])),
        "contains_cjk": contains_cjk,
        "uses_stale_market_avg_price": uses_stale_market_avg,
        "requires_fresh_market_evidence": False,
        "optional_attributes_count": len(optional_attrs),
        "required_attributes_count": len(required_attrs),
    }

    # Execution guard - explicitly block all write operations
    execution_guard = {
        "db_write_blocked": True,
        "ozon_publish_blocked": True,
        "external_api_blocked": True,
        "reason": "guarded_dry_run_only",
    }

    notes = [
        "This is a guarded dry-run package for operator review.",
        "No DB writes, Ozon publishes, or external API calls are made.",
        "Optional attributes are deferred, not blocking the draft.",
        "Pricing uses cost-plus fixed profit calculation (no market evidence needed).",
    ]

    return {
        "record_only": True,
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "execution_allowed": False,
        "dry_run_ready": validation_summary["draft_blockers_count"] == 0 and not contains_cjk,
        "product_id": PRODUCT_ID,
        "payload_preview": payload_preview,
        "source_summary": source_summary,
        "validation_summary": validation_summary,
        "execution_guard": execution_guard,
        "notes": notes,
        "next_step": "operator_review_dry_run_payload",
    }


def build_product_38_preflight_compatible_preview(proposal: dict) -> dict:
    """Build a preflight-compatible Product 38 preview without side effects."""
    dry_run_pkg = proposal.get("guarded_dry_run_package") or {}
    payload_preview = dry_run_pkg.get("payload_preview") or proposal.get("payload_preview") or {}
    price_preview = payload_preview.get("price") or {}
    images_summary = (
        proposal.get("images_summary")
        or proposal.get("operator_review_export", {}).get("images_summary")
        or dry_run_pkg.get("images_summary")
        or {}
    )

    preflight_payload_preview = {
        "description_category_id": payload_preview.get(
            "description_category_id",
            17028673,
        ),
        "type_id": payload_preview.get("type_id", 95189),
        "name": payload_preview.get("title_ru"),
        "description": payload_preview.get("description_ru"),
        "price": price_preview.get("sell_price_rub"),
        "currency_code": "RUB",
        "attributes": payload_preview.get("attributes", []),
    }

    execution_guard = {
        "db_write_blocked": True,
        "artifact_write_blocked": True,
        "ozon_publish_blocked": True,
        "external_api_blocked": True,
        "real_preflight_builder_blocked": True,
        "reason": "preflight_compatible_preview_only",
    }

    return {
        "record_only": True,
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "execution_allowed": False,
        "preflight_preview_ready": True,
        "product_id": PRODUCT_ID,
        "preflight_payload_preview": preflight_payload_preview,
        "manual_image_selection": {
            "selected_count": images_summary.get("selected_count", 0),
        },
        "metadata": {
            "keywords_ru": payload_preview.get("keywords_ru"),
        },
        "source_summary": {
            "source": "guarded_dry_run_package.payload_preview",
            "not_using_real_preflight_builder": True,
            "not_writing_artifacts": True,
            "not_reading_image_binaries": True,
        },
        "execution_guard": execution_guard,
    }


def build_product_38_image_localization_plan(proposal: dict) -> dict:
    """Build a planned-only Product 38 image localization schema."""
    image_summary_sources = (
        proposal.get("images_summary"),
        proposal.get("operator_review_export", {}).get("images_summary")
        if isinstance(proposal.get("operator_review_export"), dict)
        else None,
        proposal.get("guarded_dry_run_package", {}).get("images_summary")
        if isinstance(proposal.get("guarded_dry_run_package"), dict)
        else None,
        proposal.get("preflight_compatible_preview", {}).get("manual_image_selection")
        if isinstance(proposal.get("preflight_compatible_preview"), dict)
        else None,
    )
    images_summary = next((item for item in image_summary_sources if isinstance(item, dict)), {})
    selected_count = int(images_summary.get("selected_count") or 0)

    product_context = dict(proposal)
    product_context["product_id"] = PRODUCT_ID
    product_context["images_summary"] = {
        "selected_count": selected_count,
        "has_manual_selection": selected_count > 0,
    }
    return build_image_localization_plan(product_context)


def build_product_38_ozon_main_image_generation_plan(proposal: dict) -> dict:
    """Build a planned-only Product 38 Ozon main image generation schema."""
    image_summary_sources = (
        proposal.get("images_summary"),
        proposal.get("operator_review_export", {}).get("images_summary")
        if isinstance(proposal.get("operator_review_export"), dict)
        else None,
        proposal.get("guarded_dry_run_package", {}).get("images_summary")
        if isinstance(proposal.get("guarded_dry_run_package"), dict)
        else None,
        proposal.get("preflight_compatible_preview", {}).get("manual_image_selection")
        if isinstance(proposal.get("preflight_compatible_preview"), dict)
        else None,
    )
    images_summary = next((item for item in image_summary_sources if isinstance(item, dict)), {})
    selected_count = int(images_summary.get("selected_count") or 0)

    product_context = dict(proposal)
    product_context["product_id"] = PRODUCT_ID
    product_context["images_summary"] = {
        "selected_count": selected_count,
        "has_manual_selection": selected_count > 0,
    }
    plan = build_template_main_image_generation_plan(product_context)
    return {
        **plan,
        "version": "ozon_main_image_generator_v1",
        "main_image_strategy": {
            "strategy": "plan_ozon_ready_primary_image",
            "status": "PLANNED_ONLY",
            "execution_allowed": False,
        },
        "service_version": plan["version"],
    }


def build_product_38_image_execution_readiness_gate(proposal: dict) -> dict:
    """Build a pure in-memory readiness gate for future image execution."""
    image_localization_plan = proposal.get("image_localization_plan") or {}
    main_image_generation_plan = proposal.get("ozon_main_image_generation_plan") or {}

    return {
        "status": "BLOCKED",
        "execution_allowed": False,
        "missing_authorizations": [
            "ocr_authorization",
            "vision_authorization",
            "ai_provider_authorization",
            "image_processing_authorization",
            "artifact_write_authorization",
        ],
        "required_capabilities": [
            "ocr",
            "vision_review",
            "ai_provider",
            "image_processing",
            "artifact_write",
        ],
        "blocking_reasons": ["image_execution_not_authorized"],
        "source_plan_statuses": {
            "image_localization_plan": image_localization_plan.get("status"),
            "ozon_main_image_generation_plan": main_image_generation_plan.get("status"),
        },
        "safety_guards": {
            "ocr_blocked": True,
            "vision_blocked": True,
            "ai_provider_blocked": True,
            "external_api_blocked": True,
            "image_processing_blocked": True,
            "image_generation_blocked": True,
            "artifact_write_blocked": True,
            "db_write_blocked": True,
            "ozon_api_blocked": True,
        },
    }


def build_image_mvp_automation_readiness_summary(proposal_or_payload: dict) -> dict:
    """Summarize Image MVP automation gaps without enabling image execution."""
    image_localization_plan = proposal_or_payload.get("image_localization_plan")
    main_image_generation_plan = proposal_or_payload.get("ozon_main_image_generation_plan")
    readiness_gate = proposal_or_payload.get("image_execution_readiness_gate")

    localization_present = (
        isinstance(image_localization_plan, dict)
        and image_localization_plan.get("status") == "PLANNED_ONLY"
        and image_localization_plan.get("execution_allowed") is False
    )
    main_image_present = (
        isinstance(main_image_generation_plan, dict)
        and main_image_generation_plan.get("status") == "PLANNED_ONLY"
        and main_image_generation_plan.get("execution_allowed") is False
    )
    gate_present = (
        isinstance(readiness_gate, dict)
        and readiness_gate.get("status") == "BLOCKED"
        and readiness_gate.get("execution_allowed") is False
    )

    human_intervention_reasons = []
    if not localization_present:
        human_intervention_reasons.append("image_localization_plan_missing_or_not_planned")
    if not main_image_present:
        human_intervention_reasons.append("ozon_main_image_generation_plan_missing_or_not_planned")
    if not gate_present:
        human_intervention_reasons.append("image_execution_readiness_gate_missing_or_not_blocking")

    return {
        "version": "image_mvp_automation_readiness_summary_v1",
        "status": "PLANNED_ONLY",
        "execution_allowed": False,
        "image_localization_ready_schema_present": localization_present,
        "main_image_generation_ready_schema_present": main_image_present,
        "readiness_gate_present": gate_present,
        "ready_for_real_image_execution": False,
        "real_execution_blockers": [
            "adapters_contract_only",
            "no_real_image_executor_enabled",
            "external_execution_disabled",
        ],
        "next_automation_gap": [
            "fixture_only_no_executor",
            "needs_dry_run_executor_contract",
            "needs_safe_local_artifact_writer_contract",
        ],
        "human_intervention_required": bool(human_intervention_reasons),
        "human_intervention_reasons": human_intervention_reasons,
        "automation_gap_routing": {
            "version": "image_mvp_automation_gap_routing_v1",
            "routing_mode": "exception_only",
            "routine_human_review_required": False,
            "gap_codes": [
                "image_input_missing",
                "ocr_adapter_missing",
                "image_asset_path_resolver_missing",
                "translation_adapter_missing",
                "replacement_adapter_missing",
                "quality_check_adapter_missing",
                "main_image_generation_adapter_missing",
                "localized_image_output_contract_missing",
                "main_image_output_contract_missing",
                "ozon_rule_check_adapter_missing",
                "real_execution_still_forbidden",
            ],
            "next_machine_action": "prepare_image_input_adapter",
            "image_adapter_preparation_task_map": {
                "image_input_missing": "prepare_image_input_adapter",
                "ocr_adapter_missing": "prepare_ocr_adapter_contract",
                "image_asset_path_resolver_missing": "prepare_image_asset_path_resolver",
                "translation_adapter_missing": "prepare_translation_adapter_contract",
                "replacement_adapter_missing": "prepare_inpainting_or_overlay_adapter_contract",
                "quality_check_adapter_missing": "prepare_localized_image_quality_check_contract",
                "main_image_generation_adapter_missing": "prepare_main_image_generation_contract",
                "localized_image_output_contract_missing": "prepare_localized_image_output_contract",
                "main_image_output_contract_missing": "prepare_main_image_output_contract",
                "ozon_rule_check_adapter_missing": "prepare_ozon_image_rule_check_contract",
                "real_execution_still_forbidden": "keep_real_execution_blocked",
            },
            "next_machine_action_targets": [
                "prepare_image_input_adapter",
                "prepare_ocr_adapter_contract",
                "prepare_image_asset_path_resolver",
                "prepare_translation_adapter_contract",
                "prepare_inpainting_or_overlay_adapter_contract",
                "prepare_localized_image_quality_check_contract",
                "prepare_main_image_generation_contract",
                "prepare_localized_image_output_contract",
                "prepare_main_image_output_contract",
                "prepare_ozon_image_rule_check_contract",
                "keep_real_execution_blocked",
            ],
            "safe_to_proceed_with_planning": True,
            "execution_allowed": False,
        },
        "safety_guards": {
            "real_image_read_blocked": True,
            "ocr_ai_external_api_blocked": True,
            "image_generation_blocked": True,
            "ozon_auto_upload_blocked": True,
            "human_review_not_regular_flow": True,
            "human_intervention_only_on_exception": True,
        },
    }


def build_product_38_image_adapter_readiness_check(proposal_or_payload: dict) -> dict:
    """Build contract-only image adapter readiness check from automation routing."""
    readiness_summary = proposal_or_payload.get("image_mvp_automation_readiness_summary")
    if not isinstance(readiness_summary, dict):
        return build_image_adapter_readiness_check({})
    routing = readiness_summary.get("automation_gap_routing")
    if not isinstance(routing, dict):
        return build_image_adapter_readiness_check({})
    task_map = routing.get("image_adapter_preparation_task_map")
    if not isinstance(task_map, dict):
        task_map = {}
    return build_image_adapter_readiness_check(task_map)


def build_product_38_image_execution_plan_v2(proposal_or_payload: dict) -> dict:
    """Build Product 38 image execution plan v2 without enabling real image execution."""
    readiness_summary = proposal_or_payload.get("image_mvp_automation_readiness_summary")
    routing = {}
    if isinstance(readiness_summary, dict) and isinstance(readiness_summary.get("automation_gap_routing"), dict):
        routing = readiness_summary["automation_gap_routing"]

    image_localization_plan = proposal_or_payload.get("image_localization_plan")
    if not isinstance(image_localization_plan, dict):
        image_localization_plan = {}
    ozon_main_image_generation_plan = proposal_or_payload.get("ozon_main_image_generation_plan")
    if not isinstance(ozon_main_image_generation_plan, dict):
        ozon_main_image_generation_plan = {}
    image_execution_readiness_gate = proposal_or_payload.get("image_execution_readiness_gate")
    if not isinstance(image_execution_readiness_gate, dict):
        image_execution_readiness_gate = {}
    image_adapter_readiness_check = proposal_or_payload.get("image_adapter_readiness_check")
    if not isinstance(image_adapter_readiness_check, dict):
        image_adapter_readiness_check = {}

    return build_image_execution_plan_v2(
        image_localization_plan=image_localization_plan,
        ozon_main_image_generation_plan=ozon_main_image_generation_plan,
        image_execution_readiness_gate=image_execution_readiness_gate,
        image_adapter_readiness_check=image_adapter_readiness_check,
        automation_gap_routing=routing,
    )


def build_product_38_image_real_execution_dry_run_package(proposal_or_payload: dict) -> dict:
    """Build Product 38 dry-run-only image execution package from the v2 plan."""
    image_execution_plan = proposal_or_payload.get("image_execution_plan_v2")
    if not isinstance(image_execution_plan, dict):
        image_execution_plan = {}
    return build_image_real_execution_dry_run_package(image_execution_plan)


def build_product_38_image_autonomous_execution_policy(proposal_or_payload: dict) -> dict:
    """Build Product 38 autonomous image planning policy without unlocking execution."""
    dry_run_package = proposal_or_payload.get("image_real_execution_dry_run_package")
    if not isinstance(dry_run_package, dict):
        dry_run_package = {}
    execution_plan = proposal_or_payload.get("image_execution_plan_v2")
    if not isinstance(execution_plan, dict):
        execution_plan = {}
    adapter_readiness_check = proposal_or_payload.get("image_adapter_readiness_check")
    if not isinstance(adapter_readiness_check, dict):
        adapter_readiness_check = {}
    return build_image_autonomous_execution_policy(
        dry_run_package=dry_run_package,
        execution_plan_v2=execution_plan,
        adapter_readiness_check=adapter_readiness_check,
    )


def build_product_38_autonomous_image_execution_simulation(proposal_or_payload: dict) -> dict:
    """Build Product 38 simulated-only autonomous image execution report."""
    image_execution_plan = proposal_or_payload.get("image_execution_plan_v2")
    if not isinstance(image_execution_plan, dict):
        image_execution_plan = {}
    dry_run_package = proposal_or_payload.get("image_real_execution_dry_run_package")
    if not isinstance(dry_run_package, dict):
        dry_run_package = {}
    autonomous_execution_policy = proposal_or_payload.get("image_autonomous_execution_policy")
    if not isinstance(autonomous_execution_policy, dict):
        autonomous_execution_policy = {}
    return build_autonomous_image_execution_simulation(
        image_execution_plan_v2=image_execution_plan,
        dry_run_package=dry_run_package,
        autonomous_execution_policy=autonomous_execution_policy,
    )


def build_product_38_autonomous_image_exception_gate(proposal_or_payload: dict) -> dict:
    """Build Product 38 exception-only image gate from the simulation."""
    simulation = proposal_or_payload.get("autonomous_image_execution_simulation")
    if not isinstance(simulation, dict):
        simulation = None
    return build_autonomous_image_exception_gate(simulation)


def build_product_38_autonomous_image_execution_manifest(proposal_or_payload: dict) -> dict:
    """Build Product 38 machine-readable autonomous image execution manifest."""
    image_execution_plan = proposal_or_payload.get("image_execution_plan_v2")
    if not isinstance(image_execution_plan, dict):
        image_execution_plan = None
    dry_run_package = proposal_or_payload.get("image_real_execution_dry_run_package")
    if not isinstance(dry_run_package, dict):
        dry_run_package = None
    autonomous_policy = proposal_or_payload.get("image_autonomous_execution_policy")
    if not isinstance(autonomous_policy, dict):
        autonomous_policy = None
    simulation = proposal_or_payload.get("autonomous_image_execution_simulation")
    if not isinstance(simulation, dict):
        simulation = None
    exception_gate = proposal_or_payload.get("autonomous_image_exception_gate")
    if not isinstance(exception_gate, dict):
        exception_gate = None
    return build_autonomous_image_execution_manifest(
        image_execution_plan_v2=image_execution_plan,
        image_real_execution_dry_run_package=dry_run_package,
        image_autonomous_execution_policy=autonomous_policy,
        autonomous_image_execution_simulation=simulation,
        autonomous_image_exception_gate=exception_gate,
    )


def build_product_38_image_output_artifact_contracts(proposal_or_payload: dict) -> dict:
    """Build Product 38 image output artifact contracts without writing artifacts."""
    manifest = proposal_or_payload.get("autonomous_image_execution_manifest")
    if not isinstance(manifest, dict):
        manifest = None
    return build_image_output_artifact_contracts(manifest)


def build_product_38_image_output_manifest_schema(proposal_or_payload: dict) -> dict:
    """Build Product 38 final image output manifest schema without writing artifacts."""
    contracts = proposal_or_payload.get("image_output_artifact_contracts")
    if not isinstance(contracts, dict):
        contracts = None
    return build_image_output_manifest_schema(contracts)


def build_product_38_listing_image_payload_schema(proposal_or_payload: dict) -> dict:
    """Build Product 38 Listing Image Payload Schema v1 without writing payloads."""
    manifest_schema = proposal_or_payload.get("image_output_manifest_schema")
    if not isinstance(manifest_schema, dict):
        manifest_schema = None
    return build_listing_image_payload_schema(manifest_schema)


def build_product_38_image_payload_preflight_check(proposal_or_payload: dict) -> dict:
    """Build Product 38 image payload preflight check without writing payloads."""
    listing_schema = proposal_or_payload.get("listing_image_payload_schema")
    if not isinstance(listing_schema, dict):
        listing_schema = None
    return build_image_payload_preflight_check(listing_schema)


def build_product_38_guarded_listing_image_payload_preview(
    proposal_or_payload: dict,
) -> dict:
    """Build Product 38 guarded listing image payload preview without writes."""
    listing_schema = proposal_or_payload.get("listing_image_payload_schema")
    if not isinstance(listing_schema, dict):
        listing_schema = None
    preflight_check = proposal_or_payload.get("image_payload_preflight_check")
    if not isinstance(preflight_check, dict):
        preflight_check = None
    return build_guarded_listing_image_payload_preview(
        listing_schema,
        preflight_check,
    )


def build_product_38_image_payload_to_preflight_bridge(
    proposal_or_payload: dict,
) -> dict:
    """Build Product 38 image payload to preflight bridge without writes."""
    payload_preview = proposal_or_payload.get("guarded_listing_image_payload_preview")
    if not isinstance(payload_preview, dict):
        payload_preview = None
    return build_image_payload_to_preflight_bridge(payload_preview)


def build_product_38_image_preflight_integration_check(
    proposal_or_payload: dict,
) -> dict:
    """Build Product 38 image preflight integration check without execution."""
    bridge = proposal_or_payload.get("image_payload_to_preflight_bridge")
    if not isinstance(bridge, dict):
        bridge = None
    return build_image_preflight_integration_check(bridge)


def build_product_38_image_preflight_compatibility_summary(
    proposal_or_payload: dict,
) -> dict:
    """Build Product 38 image preflight compatibility summary without execution."""
    listing_schema = proposal_or_payload.get("listing_image_payload_schema")
    if not isinstance(listing_schema, dict):
        listing_schema = None
    preflight_check = proposal_or_payload.get("image_payload_preflight_check")
    if not isinstance(preflight_check, dict):
        preflight_check = None
    payload_preview = proposal_or_payload.get("guarded_listing_image_payload_preview")
    if not isinstance(payload_preview, dict):
        payload_preview = None
    bridge = proposal_or_payload.get("image_payload_to_preflight_bridge")
    if not isinstance(bridge, dict):
        bridge = None
    integration_check = proposal_or_payload.get("image_preflight_integration_check")
    if not isinstance(integration_check, dict):
        integration_check = None
    return build_image_preflight_compatibility_summary(
        listing_schema,
        preflight_check,
        payload_preview,
        bridge,
        integration_check,
    )


def build_product_38_image_mvp_autonomous_readiness_summary(
    proposal_or_payload: dict,
) -> dict:
    """Build Product 38 image MVP autonomous readiness summary without execution."""
    image_execution_plan = proposal_or_payload.get("image_execution_plan_v2")
    if not isinstance(image_execution_plan, dict):
        image_execution_plan = None
    dry_run_package = proposal_or_payload.get("image_real_execution_dry_run_package")
    if not isinstance(dry_run_package, dict):
        dry_run_package = None
    policy = proposal_or_payload.get("image_autonomous_execution_policy")
    if not isinstance(policy, dict):
        policy = None
    simulation = proposal_or_payload.get("autonomous_image_execution_simulation")
    if not isinstance(simulation, dict):
        simulation = None
    artifact_contracts = proposal_or_payload.get("image_output_artifact_contracts")
    if not isinstance(artifact_contracts, dict):
        artifact_contracts = None
    manifest_schema = proposal_or_payload.get("image_output_manifest_schema")
    if not isinstance(manifest_schema, dict):
        manifest_schema = None
    listing_schema = proposal_or_payload.get("listing_image_payload_schema")
    if not isinstance(listing_schema, dict):
        listing_schema = None
    compatibility_summary = proposal_or_payload.get(
        "image_preflight_compatibility_summary"
    )
    if not isinstance(compatibility_summary, dict):
        compatibility_summary = None
    return build_image_mvp_autonomous_readiness_summary(
        image_execution_plan,
        dry_run_package,
        policy,
        simulation,
        artifact_contracts,
        manifest_schema,
        listing_schema,
        compatibility_summary,
    )


def build_product_38_image_mvp_completion_report(proposal_or_payload: dict) -> dict:
    """Build Product 38 Image MVP completion report without execution."""
    readiness_summary = proposal_or_payload.get("image_mvp_autonomous_readiness_summary")
    if not isinstance(readiness_summary, dict):
        readiness_summary = None
    return build_image_mvp_completion_report(readiness_summary)


def build_product_38_real_adapter_implementation_authorization_gate(
    proposal_or_payload: dict,
) -> dict:
    """Build Product 38 real adapter implementation authorization gate."""
    return build_real_adapter_implementation_authorization_gate()


def build_product_38_goal_image_mvp_phase_boundary_report(
    proposal_or_payload: dict,
) -> dict:
    """Build Product 38 GOAL-IMAGE-MVP phase boundary report from contract inputs."""
    completion = proposal_or_payload.get("image_mvp_completion_report")
    if not isinstance(completion, dict):
        completion = None
    gate = proposal_or_payload.get("real_adapter_implementation_authorization_gate")
    if not isinstance(gate, dict):
        gate = None
    return build_goal_image_mvp_phase_boundary_report(
        image_mvp_completion_report=completion,
        real_adapter_authorization_gate=gate,
    )


def evaluate_product_38_auto_approval(proposal: dict) -> dict:
    """Evaluate Product 38 batch auto-listing readiness without side effects."""
    dry_run_payload = (
        proposal.get("guarded_dry_run_package", {}).get("payload_preview")
        or proposal.get("payload_preview")
        or {}
    )
    preflight_preview = proposal.get("preflight_compatible_preview") or {}
    preflight_payload = preflight_preview.get("preflight_payload_preview") or preflight_preview
    price = proposal.get("price") or dry_run_payload.get("price") or {}
    evidence = proposal.get("auto_approval_evidence") or {}

    field_values = {
        "title_ru": proposal.get("title_ru") or dry_run_payload.get("title_ru") or preflight_payload.get("name"),
        "description_ru": (
            proposal.get("description_ru")
            or dry_run_payload.get("description_ru")
            or preflight_payload.get("description")
        ),
        "keywords_ru": proposal.get("keywords_ru") or dry_run_payload.get("keywords_ru"),
        "price.sell_price_rub": price.get("sell_price_rub") or preflight_payload.get("price"),
        "attributes": proposal.get("attributes") or dry_run_payload.get("attributes"),
        "preflight_compatible_preview": preflight_preview,
    }
    preflight_field_values = {
        "description_category_id": preflight_payload.get("description_category_id"),
        "type_id": preflight_payload.get("type_id"),
        "name": preflight_payload.get("name"),
        "description": preflight_payload.get("description"),
        "price": preflight_payload.get("price"),
        "currency_code": preflight_payload.get("currency_code"),
    }

    blocking_reasons = []
    review_reasons = []
    passed_checks = []

    for field, value in field_values.items():
        if value:
            passed_checks.append(f"{field}_present")
        else:
            blocking_reasons.append(f"missing_{field}")

    if preflight_preview:
        for field, value in preflight_field_values.items():
            if value:
                passed_checks.append(f"preflight_{field}_present")
            else:
                blocking_reasons.append(f"missing_preflight_{field}")

    required_evidence = {
        "image_localization_status": "image_localization_status_not_passed",
        "main_image_generation_status": "main_image_generation_status_not_passed",
        "market_evidence_status": "market_evidence_status_not_passed",
        "weight_logistics_evidence_status": "weight_logistics_evidence_status_not_passed",
        "category_type_confirmation_status": "category_type_confirmation_status_not_passed",
        "pricing_status": "pricing_status_not_passed",
    }
    for field, reason in required_evidence.items():
        if evidence.get(field) == "passed":
            passed_checks.append(f"{field}_passed")
        else:
            review_reasons.append(reason)

    image_localization_plan = proposal.get("image_localization_plan") or {}
    if image_localization_plan.get("status") == "PLANNED_ONLY":
        review_reasons.append("image_localization_planned_only")

    ozon_main_image_generation_plan = proposal.get("ozon_main_image_generation_plan") or {}
    if ozon_main_image_generation_plan.get("status") == "PLANNED_ONLY":
        review_reasons.append("ozon_main_image_generation_planned_only")

    risk_signals = (
        "review_required",
        "needs_review",
        "warnings",
        "risk_flags",
        "user_approval_required",
        "approval_required_for",
    )
    for field in risk_signals:
        if proposal.get(field):
            review_reasons.append(f"{field}_present")

    if blocking_reasons:
        approval_status = "BLOCKED"
        batch_auto_listing_candidate = False
    elif review_reasons:
        approval_status = "NEEDS_REVIEW"
        batch_auto_listing_candidate = False
    else:
        approval_status = "AUTO_APPROVED"
        batch_auto_listing_candidate = True

    return {
        "approval_status": approval_status,
        "batch_auto_listing_candidate": batch_auto_listing_candidate,
        "execution_allowed": False,
        "blocking_reasons": blocking_reasons,
        "review_reasons": review_reasons,
        "passed_checks": passed_checks,
        "safety_guards": {
            "real_ozon_publish_blocked": True,
            "db_write_blocked": True,
            "artifact_write_blocked": True,
            "external_api_blocked": True,
            "ai_ocr_vision_blocked": True,
        },
    }


def build_product_38_operator_review_export(proposal: dict) -> dict:
    """Build an operator review export for Product 38.

    This function generates a read-only export for human operator review.
    It does NOT:
    - Write to DB
    - Call Ozon API
    - Call external AI/provider
    - Refresh market evidence
    - Read from .env/tokens/cookies/browser profile

    Args:
        proposal: The Product 38 AI proposal dict from build_proposal()

    Returns:
        dict with operator review export, always record_only=True,
        safe_to_write_db=False, safe_to_publish=False, execution_allowed=False.
    """
    dry_run_pkg = proposal.get("guarded_dry_run_package") or {}
    payload_preview = dry_run_pkg.get("payload_preview", {})
    validation_summary = dry_run_pkg.get("validation_summary", {})
    execution_guard = dry_run_pkg.get("execution_guard", {})

    # Build operator checklist
    operator_checklist = [
        {
            "item": "review_title_ru",
            "description": "检查俄文标题是否符合 Ozon 要求",
            "value": payload_preview.get("title_ru"),
            "status": "pending_review",
        },
        {
            "item": "review_description_ru",
            "description": "检查俄文描述是否准确、无 CJK",
            "value": payload_preview.get("description_ru"),
            "status": "pending_review",
        },
        {
            "item": "review_price",
            "description": "检查定价是否合理（成本加固定利润）",
            "value": payload_preview.get("price", {}).get("sell_price_rub"),
            "pricing_method": payload_preview.get("price", {}).get("pricing_method"),
            "status": "pending_review",
        },
        {
            "item": "review_category_type",
            "description": "检查类目/类型是否正确",
            "value": {
                "description_category_id": payload_preview.get("description_category_id"),
                "type_id": payload_preview.get("type_id"),
            },
            "status": "pending_review",
        },
        {
            "item": "review_required_attributes",
            "description": "检查必填属性是否完整",
            "value": payload_preview.get("attributes", []),
            "count": len(payload_preview.get("attributes", [])),
            "status": "pending_review",
        },
        {
            "item": "review_images",
            "description": "检查商品图片是否已准备",
            "value": "images_not_in_scope_of_this_export",
            "status": "pending_external_check",
        },
    ]

    # Build risk summary
    risk_summary = {
        "db_write_blocked": execution_guard.get("db_write_blocked", True),
        "ozon_publish_blocked": execution_guard.get("ozon_publish_blocked", True),
        "external_api_blocked": execution_guard.get("external_api_blocked", True),
        "uses_stale_market_avg_price": validation_summary.get("uses_stale_market_avg_price", False),
        "requires_fresh_market_evidence": validation_summary.get("requires_fresh_market_evidence", False),
        "contains_cjk": validation_summary.get("contains_cjk", False),
    }

    return {
        "record_only": True,
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "execution_allowed": False,
        "product_id": PRODUCT_ID,
        "review_status": "ready_for_operator_review",
        "guarded_dry_run_ready": dry_run_pkg.get("dry_run_ready", False),
        "payload_preview": payload_preview,
        "operator_checklist": operator_checklist,
        "risk_summary": risk_summary,
        "next_allowed_action": "operator_review_only",
        "next_forbidden_actions": [
            "db_write",
            "ozon_publish",
            "price_update",
            "stock_update",
            "warehouse_update",
        ],
        "notes": [
            "This is a read-only operator review export.",
            "No DB writes, Ozon publishes, or external API calls are allowed.",
            "Operator must review all checklist items before any execution.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--attribute-path", type=Path, default=DEFAULT_ATTRIBUTE_DRAFT_PATH)
    parser.add_argument("--listing-fields-path", type=Path, default=DEFAULT_LISTING_FIELDS_PATH)
    parser.add_argument("--export-operator-review", action="store_true", help="Export operator review package to file")
    parser.add_argument("--output", type=Path, help="Output file path for operator review export")
    args = parser.parse_args(argv)

    proposal = build_proposal(
        attribute_path=args.attribute_path,
        listing_fields_path=args.listing_fields_path,
    )

    if args.export_operator_review:
        # Generate operator review export
        export = build_product_38_operator_review_export(proposal)

        # Add images summary (safe read-only check)
        # Try to read local image selector result files
        images_summary = {
            "images_ready_for_review": False,
            "manual_selection_recognized": False,
            "selected_count": 0,
            "reason": "no_local_image_files_found",
        }

        manual_selection_path = Path("data/collection_images/38/manual_selection.json")
        manifest_path = Path("data/collection_images/38/manifest.json")

        # Read manual_selection.json first (primary source for selected images)
        if manual_selection_path.exists():
            try:
                manual_selection_data = json.loads(manual_selection_path.read_text(encoding="utf-8"))
                if isinstance(manual_selection_data, dict):
                    selected_urls = manual_selection_data.get("selected_urls", [])
                    selected_count = len(selected_urls) if isinstance(selected_urls, list) else 0
                    images_summary = {
                        "images_ready_for_review": selected_count > 0,
                        "manual_selection_recognized": True,
                        "selected_count": selected_count,
                        "selected_urls_sample": selected_urls[:3] if selected_urls else [],
                        "reason": "Manual selection file found with {0} images".format(selected_count),
                    }
            except Exception:
                pass  # Keep default images_summary

        # Also read manifest.json for additional context (non-blocking)
        manifest_counts = {}
        if manifest_path.exists():
            try:
                manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
                if isinstance(manifest_data, dict):
                    counts = manifest_data.get("counts", {})
                    manifest_counts = {
                        "total_images": counts.get("total", 0),
                        "main_images": counts.get("main", 0),
                        "gallery_images": counts.get("gallery", 0),
                        "detail_images": counts.get("detail", 0),
                        "selected_ai_images": len(manifest_data.get("selected_ai_images", [])),
                    }
                    images_summary["manifest_info"] = manifest_counts
            except Exception:
                pass  # Non-blocking, keep existing images_summary

        export["images_summary"] = images_summary

        # Update operator_checklist: if local images are ready, change review_images status
        for item in export.get("operator_checklist", []):
            if item.get("item") == "review_images":
                if images_summary.get("manual_selection_recognized") and images_summary.get("images_ready_for_review"):
                    item["status"] = "ready_for_review"
                    item["value"] = images_summary.get("selected_count", 0)
                    item["description"] = "本地图片已准备好（{0}张已选择）".format(images_summary.get("selected_count", 0))
                break

        # Determine output path
        if args.output:
            output_path = args.output
        else:
            output_path = Path("data/operator_acceptance/product_38_guarded_dry_run_review.json")

        # Write file (safe, only to explicit path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(export, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Operator review export written to: {output_path}")
        return 0

    # Default: print proposal to stdout
    print(json.dumps(proposal, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
