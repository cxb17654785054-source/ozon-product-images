"""Build read-only Product 38 AI decision proposal JSON."""
from __future__ import annotations

import argparse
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


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _recommended_title(listing_text: str) -> str:
    for line in listing_text.splitlines():
        candidate = line.strip()
        if candidate and "bowl" in candidate.lower():
            return candidate
    return "\u041c\u0438\u0441\u043a\u0430-\u043b\u0430\u0431\u0438\u0440\u0438\u043d\u0442 \u0434\u043b\u044f \u0441\u043e\u0431\u0430\u043a \u0438 \u043a\u043e\u0448\u0435\u043a"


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

    return {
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
