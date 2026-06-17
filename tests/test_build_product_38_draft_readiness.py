from tools.build_product_38_draft_readiness import build_readiness


ATTRIBUTE_DRAFT = """
# Product 38 Corrected Attribute Draft v3

**Category/Type**: 17028673/95189

## Group 1: must_fill_ready
| attribute_id | safe_to_write |
| 8229 | yes |

## Group 2: score_fill_ready
| attribute_id | safe_to_write |
| 4383 | yes |

## Group 3: operator_default
needs operator confirmation

- no DB writes
- no external API calls
"""


LISTING_DRAFT = """
# Product 38 listing fields draft

**Product ID**: 38
**Category/Type**: 17028673/95189

| market_avg_price | 300 RUB | data/listing_preflight/LP-38-20260616141440/operational_package.json |
| existing_sell_price_rub | 0 | DB collected_products.sell_price_rub |

**Status**: needs_human_decision
cost-plus suggestion is around 5.38x market avg.
title_ru_seo needs_human_confirm.
rich_description needs_human_review.
weight_g has two sources: DB: 660g, vision: 650g/660g.
"""


LISTING_DRAFT_READY_EXCEPT_STALE_MARKET = """
# Product 38 listing fields draft

**Product ID**: 38
**Category/Type**: 17028673/95189

| market_avg_price | 300 RUB | data/listing_preflight/LP-38-20260616141440/operational_package.json |
| approved_manual_price_policy | cost_plus_manual_review | operator |

**Status**: ready_for_human_confirmation
title_ru_seo ready.
rich_description ready.
weight_g confirmed: 660g.
"""


def test_product_38_draft_readiness_blocks_pricing_but_allows_preflight_draft_input(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")

    readiness = build_readiness(attribute_path=attribute_path, listing_fields_path=listing_path)

    assert readiness["product_id"] == 38
    assert readiness["category_type_ready"] is True
    assert readiness["attribute_draft_ready"] is True
    assert readiness["listing_text_needs_human_review"] is True
    assert readiness["market_avg_price_valid"] is False
    assert readiness["sell_price_rub_ready"] is False
    assert readiness["pricing_blocked"] is True
    assert readiness["safe_for_pricing"] is False
    assert readiness["market_pricing_ready"] is False
    assert readiness["market_evidence_required_for_listing"] is False
    assert readiness["listing_flow_ready"] is False
    assert "listing_text_needs_human_review" in readiness["listing_flow_blockers"]
    assert "weight_g_needs_confirmation" in readiness["listing_flow_blockers"]
    assert "stale_market_avg_price_300_not_reusable" not in readiness["listing_flow_blockers"]
    assert readiness["safe_for_listing_package_update"] is False
    assert readiness["safe_for_preflight_draft_input"] is True
    assert readiness["weight_needs_confirmation"] is True
    assert "stale_market_avg_price_300_not_reusable" in readiness["blockers"]
    assert "sell_price_rub_needs_human_decision" in readiness["blockers"]
    assert "weight_g_needs_confirmation" in readiness["warnings"]


def test_product_38_stale_market_price_does_not_block_listing_flow_by_itself(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT_READY_EXCEPT_STALE_MARKET, encoding="utf-8")

    readiness = build_readiness(attribute_path=attribute_path, listing_fields_path=listing_path)

    assert readiness["market_avg_price_valid"] is False
    assert readiness["safe_for_pricing"] is False
    assert readiness["market_pricing_ready"] is False
    assert readiness["safe_for_preflight_draft_input"] is True
    assert readiness["safe_for_listing_package_update"] is True
    assert readiness["listing_flow_ready"] is True
    assert readiness["listing_flow_blockers"] == []
    assert readiness["market_evidence_required_for_listing"] is False
    assert "stale_market_avg_price_300_not_reusable" in readiness["blockers"]
    assert "stale_market_avg_price_300_not_reusable" not in readiness["listing_flow_blockers"]
