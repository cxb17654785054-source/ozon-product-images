"""Build read-only Product 38 draft readiness JSON."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

DEFAULT_ATTRIBUTE_DRAFT_PATH = Path("data/product_38_attribute_draft_v3.md")
DEFAULT_LISTING_FIELDS_PATH = Path("data/product_38_listing_fields_draft.md")
PRODUCT_ID = 38
CATEGORY_TYPE = "17028673/95189"


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _contains_any(text: str, needles: tuple[str, ...]) -> bool:
    folded = text.lower()
    return any(needle.lower() in folded for needle in needles)


def build_readiness(
    attribute_path: Path | str = DEFAULT_ATTRIBUTE_DRAFT_PATH,
    listing_fields_path: Path | str = DEFAULT_LISTING_FIELDS_PATH,
) -> dict:
    """Return readiness flags from the two Product 38 draft markdown files."""
    attribute_text = _read_text(Path(attribute_path))
    listing_text = _read_text(Path(listing_fields_path))
    combined_text = f"{attribute_text}\n{listing_text}"

    category_type_ready = CATEGORY_TYPE in attribute_text and CATEGORY_TYPE in listing_text
    attribute_draft_ready = all(
        marker in attribute_text
        for marker in (
            "must_fill_ready",
            "score_fill_ready",
            "operator_default",
        )
    )
    listing_text_needs_human_review = _contains_any(
        listing_text,
        ("needs_human_confirm", "needs_human_review"),
    )
    stale_market_avg_price = (
        "market_avg_price" in listing_text
        and "300" in listing_text
        and "LP-38-20260616141440" in listing_text
    )
    sell_price_rub_ready = not _contains_any(
        listing_text,
        ("existing_sell_price_rub | 0", "needs_human_decision"),
    )
    weight_needs_confirmation = _contains_any(
        listing_text,
        ("DB: 660g, vision: 650g/660g", "weight_g has two sources"),
    )

    blockers: list[str] = []
    warnings: list[str] = []
    if not category_type_ready:
        blockers.append("category_type_not_ready")
    if not attribute_draft_ready:
        blockers.append("attribute_draft_not_ready")
    if stale_market_avg_price:
        blockers.append("stale_market_avg_price_300_not_reusable")
    if not sell_price_rub_ready:
        blockers.append("sell_price_rub_needs_human_decision")
    if listing_text_needs_human_review:
        warnings.append("listing_text_needs_human_review")
    if weight_needs_confirmation:
        warnings.append("weight_g_needs_confirmation")
    if _contains_any(combined_text, ("operator_default", "operator confirmation")):
        warnings.append("operator_defaults_need_confirmation")

    market_avg_price_valid = not stale_market_avg_price
    pricing_blocked = not market_avg_price_valid or not sell_price_rub_ready
    safe_for_preflight_draft_input = category_type_ready and attribute_draft_ready
    safe_for_pricing = not pricing_blocked
    listing_flow_blockers: list[str] = []
    if not category_type_ready:
        listing_flow_blockers.append("category_type_not_ready")
    if not attribute_draft_ready:
        listing_flow_blockers.append("attribute_draft_not_ready")
    if listing_text_needs_human_review:
        listing_flow_blockers.append("listing_text_needs_human_review")
    if weight_needs_confirmation:
        listing_flow_blockers.append("weight_g_needs_confirmation")
    listing_flow_ready = not listing_flow_blockers
    safe_for_listing_package_update = (
        safe_for_preflight_draft_input
        and not listing_text_needs_human_review
        and not weight_needs_confirmation
    )

    return {
        "product_id": PRODUCT_ID,
        "category_type_ready": category_type_ready,
        "attribute_draft_ready": attribute_draft_ready,
        "listing_text_needs_human_review": listing_text_needs_human_review,
        "pricing_blocked": pricing_blocked,
        "market_avg_price_valid": market_avg_price_valid,
        "sell_price_rub_ready": sell_price_rub_ready,
        "weight_needs_confirmation": weight_needs_confirmation,
        "safe_for_preflight_draft_input": safe_for_preflight_draft_input,
        "safe_for_pricing": safe_for_pricing,
        "market_pricing_ready": safe_for_pricing,
        "market_evidence_required_for_listing": False,
        "listing_flow_ready": listing_flow_ready,
        "listing_flow_blockers": listing_flow_blockers,
        "safe_for_listing_package_update": safe_for_listing_package_update,
        "blockers": blockers,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--attribute-path", type=Path, default=DEFAULT_ATTRIBUTE_DRAFT_PATH)
    parser.add_argument("--listing-fields-path", type=Path, default=DEFAULT_LISTING_FIELDS_PATH)
    args = parser.parse_args(argv)

    readiness = build_readiness(
        attribute_path=args.attribute_path,
        listing_fields_path=args.listing_fields_path,
    )
    print(json.dumps(readiness, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
