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

CATEGORY_NAME_RU = "\u041c\u0438\u0441\u043a\u0430 \u0434\u043b\u044f \u0436\u0438\u0432\u043e\u0442\u043d\u044b\u0445"
DECISION_MODE = "ai_proposal_requires_user_approval"
PRICING_BLOCKED_STATUS = "blocked_until_valid_market_evidence_or_user_price_policy"
APPROVAL_GATE_VERSION = "product_38_approval_gate_v1"
APPROVAL_DECISION_LEDGER_VERSION = "product_38_approval_decision_ledger_v1"
APPROVAL_DECISIONS = {"approve", "reject", "defer"}


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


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


def build_approval_gate(proposal: dict, local_sell_price_proposal: dict | None = None) -> dict:
    """Convert a Product 38 AI proposal into non-executable approval items.

    Args:
        proposal: The Product 38 AI proposal dict.
        local_sell_price_proposal: Optional local sell price proposal from
            build_local_sell_price_proposal(). If provided and valid, adds an
            approval item for local sell price that does not depend on fresh
            market evidence.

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

    suggested_sell_price_rub = None
    pricing_method = "manual_required"

    if existing_sell_price_rub and isinstance(existing_sell_price_rub, (int, float)) and existing_sell_price_rub > 0:
        suggested_sell_price_rub = None
        pricing_method = "use_existing_sell_price_rub_pending_user_confirmation"
    else:
        pricing_method = "manual_required_or_cost_plus_pending"

    rationale = (
        "Fresh market evidence is not required for listing flow, but a local sell price is required "
        "before controlled listing draft can continue. "
        "This proposal is based on local cost fields only and requires user approval."
    )

    return {
        "valid": True,
        "errors": [],
        "product_id": product_id,
        "proposal_type": "local_sell_price_fallback_v1",
        "source": "local_cost_fields_only",
        "requires_fresh_market_evidence": False,
        "requires_user_approval": True,
        "existing_sell_price_rub": existing_sell_price_rub if existing_sell_price_rub and existing_sell_price_rub > 0 else None,
        "cost_inputs": cost_inputs,
        "total_cost_cny": total_cost_cny,
        "suggested_sell_price_rub": suggested_sell_price_rub,
        "pricing_method": pricing_method,
        "approval_item_id": "approve_local_sell_price_rub",
        "rationale": rationale,
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "execution_allowed": False,
        "record_only": True,
        "draft_readiness": draft_readiness,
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
    }
    local_sell_price_proposal = build_local_sell_price_proposal(
        {"id": PRODUCT_ID, "price_cny": 35.0, "shipping_fee": 5.0, "sell_price_rub": 0},
        draft_readiness=readiness,
    )
    proposal["local_sell_price_proposal"] = local_sell_price_proposal
    proposal["approval_gate"] = build_approval_gate(proposal, local_sell_price_proposal)
    return proposal


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--attribute-path", type=Path, default=DEFAULT_ATTRIBUTE_DRAFT_PATH)
    parser.add_argument("--listing-fields-path", type=Path, default=DEFAULT_LISTING_FIELDS_PATH)
    args = parser.parse_args(argv)

    proposal = build_proposal(
        attribute_path=args.attribute_path,
        listing_fields_path=args.listing_fields_path,
    )
    print(json.dumps(proposal, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
