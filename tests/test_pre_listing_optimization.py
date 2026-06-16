import json

import pytest

from app.models.collected_product import CollectedProduct
from app.services.listing_fact_package import build_listing_fact_package
from app.services.listing_preflight import build_preflight_package
from app.services.pre_listing_optimization import (
    PreListingOptimizationError,
    build_pre_listing_optimization_package,
)


RU_TITLE = "Лежанка для кошек мягкая с бортиками 52 см"
RU_DESCRIPTION = (
    "Мягкая лежанка для кошек и небольших собак подходит для ежедневного отдыха дома. "
    "Бортики помогают питомцу устроиться удобнее, а наполнитель из полиэфирного волокна "
    "сохраняет форму при регулярном использовании. Размер 52 x 52 x 22 см подходит для "
    "спальни, гостиной или тихого угла. Материалы: полиэстер, PP хлопок и губка. "
    "Вес с упаковкой около 650 г. Рекомендуется бережная чистка без агрессивных средств. "
) * 3


def make_product(**overrides):
    data = {
        "id": 42,
        "name": "宠物猫窝柔软方形垫子带围边",
        "category": "pet",
        "keyword_ru": "лежанка для кошек",
        "price_cny": 25,
        "weight_g": 650,
        "length_cm": 52,
        "width_cm": 52,
        "height_cm": 22,
        "sell_price_rub": 1490,
        "supplier": "Ningbo Pet Factory",
        "url_1688": "https://detail.1688.com/offer/example.html",
        "main_image": "https://example.com/main.jpg",
        "images": json.dumps([f"https://example.com/{idx}.jpg" for idx in range(6)], ensure_ascii=False),
        "sku_options": json.dumps(["blue", "gray"], ensure_ascii=False),
        "sku_prices": json.dumps([25, 27], ensure_ascii=False),
        "sku_selected_index": 0,
        "main_sku_name": "blue",
        "main_sku_price": 25,
        "sku_yinliu_flags": json.dumps([False, False], ensure_ascii=False),
        "title_ru_seo": RU_TITLE,
        "rich_description": RU_DESCRIPTION,
        "topic_tags": json.dumps(["мягкие бортики", "размер 52 см", "для дома"], ensure_ascii=False),
        "ozon_category_id": 123456,
        "ozon_attributes": json.dumps(
            {
                "_type_id": 98765,
                "_required_attribute_ids": [85, 8229, 9048],
                "85": {"dictionary_value_id": 971082156},
                "8229": "полиэстер",
                "9048": "52 x 52 x 22 см",
                "1001": "для кошек",
                "1002": "мягкая",
                "1003": "с бортиками",
                "1004": "голубой",
                "1005": "650 г",
                "1006": "OwnBrand",
                "1007": "всесезонный",
            },
            ensure_ascii=False,
        ),
        "pipeline_status": "completed",
        "verdict": "recommend",
        "pipeline_result": json.dumps(
            {
                "passed": True,
                "steps": [
                    {
                        "step": 1,
                        "pass": True,
                        "data": {
                            "keyword": "лежанка для кошек",
                            "search_count": 4200,
                            "seller_count": 22,
                            "conversion_rate": 3.6,
                            "avg_price_rub": 1490,
                            "data_source": "ozon_seller_cdp",
                            "keyword_candidates": [
                                {"keyword": "лежанка для кошек", "source": "ozon_seller"},
                                {"keyword": "мягкая лежанка для кошек", "source": "ozon_seller"},
                            ],
                        },
                    },
                    {
                        "step": 3,
                        "pass": True,
                        "data": {
                            "keyword": "лежанка для кошек",
                            "search_count": 4200,
                            "seller_count": 22,
                            "conversion_rate": 3.6,
                            "market_avg_price": 1490,
                            "avg_review_count": 120,
                            "avg_rating": 4.2,
                            "data_source": "ozon_seller_api",
                            "competitors": [
                                {"title": "лежанка для кошек с бортиками", "price_rub": 1390},
                            ],
                        },
                    },
                    {
                        "step": 4,
                        "pass": True,
                        "data": {
                            "sell_price": 1490,
                            "profit_rub": 410,
                            "margin_rate": 31.2,
                            "cost_breakdown": {"purchase_cny": 25, "logistics_cny": 8.5},
                        },
                    },
                    {
                        "step": 5,
                        "pass": True,
                        "data": {
                            "product_id": 42,
                            "supplier": "Ningbo Pet Factory",
                            "url_1688": "https://detail.1688.com/offer/example.html",
                            "sku_count": 2,
                            "current_price_cny": 25,
                        },
                    },
                ],
                "final_recommendation": {
                    "final_score": 82,
                    "grade": "strong_recommend",
                    "summary": {
                        "keyword": "лежанка для кошек",
                        "search_count": 4200,
                        "seller_count": 22,
                        "margin_rate": 31.2,
                        "profit_rub": 410,
                        "sell_price": 1490,
                    },
                },
            },
            ensure_ascii=False,
        ),
    }
    data.update(overrides)
    return CollectedProduct(**data)


def product_with_pipeline_updates(
    *,
    market_updates=None,
    profit_updates=None,
    supply_updates=None,
    product_updates=None,
):
    product = make_product(**(product_updates or {}))
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step["step"] in {1, 3} and market_updates:
            step["data"].update(market_updates)
        if step["step"] == 4 and profit_updates:
            step["data"].update(profit_updates)
        if step["step"] == 5 and supply_updates:
            step["data"].update(supply_updates)
    summary = pipeline["final_recommendation"]["summary"]
    if market_updates:
        for source, target in {
            "search_count": "search_count",
            "seller_count": "seller_count",
            "conversion_rate": "conversion_rate",
            "market_avg_price": "market_avg_price",
        }.items():
            if source in market_updates:
                summary[target] = market_updates[source]
    if profit_updates:
        for source, target in {
            "margin_rate": "margin_rate",
            "profit_rub": "profit_rub",
            "sell_price": "sell_price",
        }.items():
            if source in profit_updates:
                summary[target] = profit_updates[source]
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)
    return product


def test_legacy_approved_without_market_price_keeps_market_risk_without_listing_blocker():
    product = make_product(
        verdict="approved",
        pipeline_result=json.dumps(
            {
                "competitors": {
                    "data_unavailable": True,
                    "competitor_count": 0,
                    "avg_price": 0,
                    "search_volume": 578370,
                    "recommendation": "manual research required",
                },
                "recommendation": {"action": "approve"},
            },
            ensure_ascii=False,
        ),
    )

    package = build_pre_listing_optimization_package(product)

    assert package["ready_for_preflight"] is True
    assert package["diff_classification"] == "needs_market_data"
    assert "market_avg_price" in package["market_evidence"]["missing_fields"]
    assert not any("Ozon market evidence" in blocker for blocker in package["blockers"])
    assert any("Ozon market evidence" in warning for warning in package["warnings"])


def test_professional_operational_package_contains_factual_optimization_assets():
    package = build_pre_listing_optimization_package(make_product())

    assert package["ready_for_preflight"] is True
    assert package["gates"]["market_evidence"] is True
    assert package["gates"]["cost"] is True
    assert package["gates"]["sku_stability"] is True
    assert package["gates"]["supplier_stability"] is True
    assert package["gates"]["ozon_search_volume"] is True
    assert package["gates"]["ozon_competition"] is True
    assert package["gates"]["ozon_price_band"] is True
    assert package["gates"]["ozon_review_risk"] is True
    assert package["gates"]["profit_model"] is True
    assert package["gates"]["blue_ocean"] is True
    assert package["gates"]["risk_score"] is True
    assert package["gates"]["selling_points"] is True
    assert package["gates"]["keywords"] is True
    assert package["gates"]["image_plan"] is True
    assert 3 <= len(package["selling_points"]) <= 6
    assert all(point["source_fields"] for point in package["selling_points"])
    assert package["keyword_plan"]["primary_keyword"] == "лежанка для кошек"
    assert package["keyword_plan"]["title_terms"]
    assert package["keyword_plan"]["description_terms"]
    assert package["keyword_plan"]["forbidden_terms"]
    assert len(package["image_plan"]["detail_images"]) >= 5
    assert package["operator_review"]["why_russian_user_needs_it"]
    assert package["operator_review"]["why_we_can_compete"]
    assert package["operator_review"]["why_images_can_convert"]
    assert package["cost_evidence"]["passed"] is True
    assert package["cost_evidence"]["purchase_price_cny"] == 25
    assert package["sku_stability_evidence"]["passed"] is True
    assert package["sku_stability_evidence"]["selected_price_cny"] == 25
    assert package["supplier_stability_evidence"]["passed"] is True
    assert package["supplier_stability_evidence"]["score"] == 60
    assert package["ozon_search_volume_evidence"]["passed"] is True
    assert package["ozon_search_volume_evidence"]["score"] == 100
    assert package["ozon_search_volume_evidence"]["search_volume_band"] == "strong"
    assert package["ozon_competition_evidence"]["passed"] is True
    assert package["ozon_competition_evidence"]["score"] == 100
    assert package["ozon_competition_evidence"]["competition_band"] == "low"
    assert package["ozon_price_band_evidence"]["passed"] is True
    assert package["ozon_price_band_evidence"]["score"] == 100
    assert package["ozon_price_band_evidence"]["price_band"] == "strong"
    assert package["ozon_review_risk_evidence"]["passed"] is True
    assert package["ozon_review_risk_evidence"]["score"] == 80
    assert package["ozon_review_risk_evidence"]["review_risk_band"] == "acceptable"
    assert package["profit_model_evidence"]["passed"] is True
    assert package["profit_model_evidence"]["score"] == 100
    assert package["profit_model_evidence"]["cost_breakdown"]["commission_rub"] > 0
    assert package["profit_model_evidence"]["cost_breakdown"]["return_loss_rub"] > 0
    assert package["profit_model_evidence"]["cost_breakdown"]["exchange_loss_rub"] > 0
    assert package["profit_model_evidence"]["cost_breakdown"]["packaging_cost_rub"] > 0
    assert package["pricing_readiness_evidence"] == {
        "pricing_ready": True,
        "pricing_input_missing": [],
        "suggested_price_rub": None,
        "reason": "pricing inputs are present; suggested_price_rub is not generated by pre-listing evidence",
        "existing_sell_price_rub": 1490,
    }
    assert package["blue_ocean_evidence"]["passed"] is True
    assert package["blue_ocean_evidence"]["blue_ocean_band"] in {"acceptable", "strong"}
    assert package["risk_score_evidence"]["passed"] is True
    assert package["risk_score_evidence"]["risk_band"] in {"low", "medium"}
    assert package["recommendation_evidence"]["recommendation"] == "recommend"
    assert package["recommendation_evidence"]["top_recommend_reasons"]
    assert package["recommendation_evidence"]["top_reject_reasons"] == []
    assert package["recommendation_evidence"]["repair_suggestions"] == []
    assert package["recommendation_evidence"]["next_operator_action"] == "run_guarded_preflight"
    assert not package["compliance_report"]["blockers"]


def test_ozon_search_volume_gate_warns_on_weak_local_market_demand():
    package = build_pre_listing_optimization_package(product_with_pipeline_updates(market_updates={"search_count": 120}))

    assert package["gates"]["ozon_search_volume"] is True
    assert package["gates"]["market_demand"] is True
    assert package["ozon_search_volume_evidence"]["blocker_codes"] == []
    assert package["ozon_search_volume_evidence"]["warning_codes"] == [
        "ozon_search_volume_below_configured_minimum"
    ]
    assert not any("search_count 120" in blocker for blocker in package["blockers"])
    assert not any("Ozon search count 120" in blocker for blocker in package["blockers"])
    assert any("Ozon search count 120" in warning for warning in package["warnings"])


def test_ozon_competition_gate_warns_on_saturated_local_market():
    package = build_pre_listing_optimization_package(product_with_pipeline_updates(market_updates={"seller_count": 180}))

    assert package["ready_for_preflight"] is True
    assert package["gates"]["ozon_competition"] is True
    assert package["gates"]["competition"] is True
    assert package["ozon_competition_evidence"]["blocker_codes"] == [
        "ozon_competition_above_configured_maximum"
    ]
    assert not any("Ozon seller count 180" in blocker for blocker in package["blockers"])
    assert any("Ozon seller count 180" in warning for warning in package["warnings"])


def test_ozon_price_band_gate_warns_on_price_outside_local_market_band():
    package = build_pre_listing_optimization_package(
        product_with_pipeline_updates(profit_updates={"sell_price": 2200})
    )

    assert package["ready_for_preflight"] is True
    assert package["gates"]["ozon_price_band"] is True
    assert package["ozon_price_band_evidence"]["blocker_codes"] == []
    assert package["ozon_price_band_evidence"]["warning_codes"] == [
        "ozon_price_above_configured_market_band"
    ]
    assert not any("Ozon sell price 2200" in blocker for blocker in package["blockers"])
    assert any("Ozon sell price 2200" in warning for warning in package["warnings"])


def test_ozon_review_risk_gate_warns_on_missing_local_rating_evidence():
    package = build_pre_listing_optimization_package(
        product_with_pipeline_updates(market_updates={"avg_review_count": 0, "avg_rating": 0})
    )

    assert package["ready_for_preflight"] is True
    assert package["gates"]["ozon_review_risk"] is True
    assert package["ozon_review_risk_evidence"]["blocker_codes"] == []
    assert package["ozon_review_risk_evidence"]["warning_codes"] == [
        "ozon_review_count_missing",
        "ozon_rating_missing",
    ]
    assert package["risk_score_evidence"]["risk_band"] == "medium"
    assert package["blockers"] == []


def test_profit_model_gate_records_unprofitable_local_cost_stack_as_ops_risk():
    package = build_pre_listing_optimization_package(
        product_with_pipeline_updates(profit_updates={"sell_price": 520})
    )

    assert package["ready_for_preflight"] is True
    assert package["gates"]["profit_model"] is False
    assert package["profit_model_evidence"]["blocker_codes"] == [
        "profit_model_profit_below_configured_minimum",
        "profit_model_margin_below_configured_minimum",
    ]
    assert not any("Profit model rejected" in blocker for blocker in package["blockers"])
    assert any("Profit model rejected" in risk for risk in package["ignored_by_listing_gate"])


def test_commercial_gate_failures_are_not_listing_hard_blockers():
    package = build_pre_listing_optimization_package(
        product_with_pipeline_updates(
            product_updates={"sell_price_rub": 0},
            profit_updates={"sell_price": 0, "profit_rub": 0, "margin_rate": 0},
        )
    )

    assert package["ready_for_preflight"] is False
    assert package["gates"]["profit"] is False
    assert package["gates"]["profit_model"] is False
    assert package["gates"]["blue_ocean"] is False
    assert package["gates"]["risk_score"] is False

    blocker_text = "\n".join(package["blockers"])
    assert "Local sell price is missing from pricing evidence." in package["blockers"]
    assert "Profit evidence is not strong enough" not in blocker_text
    assert "Profit model rejected" not in blocker_text
    assert "Blue ocean score rejected" not in blocker_text
    assert "Risk score rejected" not in blocker_text

    ignored_text = "\n".join(package["ignored_by_listing_gate"])
    ops_risk_text = "\n".join(package["ops_risk"])
    assert "Profit evidence is not strong enough" in ops_risk_text
    assert "profit_model_sell_price_missing" in ignored_text
    assert "Blue ocean score rejected" in ignored_text
    assert "Risk score rejected" in ignored_text


def test_pricing_readiness_blocks_suggestion_when_weight_missing_and_keeps_price_blocker():
    package = build_pre_listing_optimization_package(
        product_with_pipeline_updates(
            product_updates={"weight_g": 0, "sell_price_rub": 0},
            profit_updates={"sell_price": 0, "profit_rub": 0, "margin_rate": 0},
        )
    )

    evidence = package["pricing_readiness_evidence"]

    assert evidence["pricing_ready"] is False
    assert "weight_g" in evidence["pricing_input_missing"]
    assert evidence["suggested_price_rub"] is None
    assert evidence["reason"] == "missing weight_g blocks reliable pricing suggestion"
    assert "profit_model_sell_price_missing" in package["profit_model_evidence"]["blocker_codes"]
    assert "ozon_sell_price_missing" in package["ozon_price_band_evidence"]["blocker_codes"]


def test_blue_ocean_gate_warns_when_review_moat_is_too_high():
    package = build_pre_listing_optimization_package(
        product_with_pipeline_updates(market_updates={"avg_review_count": 5000, "avg_rating": 4.8})
    )

    assert package["ready_for_preflight"] is True
    assert package["gates"]["blue_ocean"] is True
    assert package["blue_ocean_evidence"]["blocker_codes"] == []
    assert package["blue_ocean_evidence"]["warning_codes"] == ["blue_ocean_ozon_review_risk_failed"]
    assert package["gates"]["risk_score"] is True
    assert "risk_score_ozon_review_risk_failed" in package["risk_score_evidence"]["warning_codes"]
    assert not any("Blue ocean score rejected" in blocker for blocker in package["blockers"])
    assert package["recommendation_evidence"]["recommendation"] == "recommend"
    assert package["recommendation_evidence"]["top_reject_reasons"] == []
    assert package["recommendation_evidence"]["next_operator_action"] == "run_guarded_preflight"


def test_recommendation_evidence_routes_unknown_review_moat_to_guarded_preflight():
    package = build_pre_listing_optimization_package(
        product_with_pipeline_updates(market_updates={"avg_review_count": 0, "avg_rating": 0})
    )

    assert package["ready_for_preflight"] is True
    assert package["recommendation_evidence"]["recommendation"] == "recommend"
    assert package["recommendation_evidence"]["top_reject_reasons"] == []
    assert package["recommendation_evidence"]["repair_suggestions"] == []
    assert package["recommendation_evidence"]["next_operator_action"] == "run_guarded_preflight"


def test_supplier_stability_gate_blocks_missing_supplier_identity():
    package = build_pre_listing_optimization_package(make_product(supplier=""))

    assert package["ready_for_preflight"] is False
    assert package["gates"]["supplier_stability"] is False
    assert any("supplier identity" in blocker.lower() for blocker in package["blockers"])


def test_market_keyword_must_align_with_collected_product_facts():
    product = make_product(
        name="跨境爆品不倒翁猫玩具羽毛铃铛发声耐抓耐咬宠物玩具猫咪自嗨解闷",
    )
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step["step"] in {1, 3}:
            step["data"]["keyword"] = "пеленки для животных"
    pipeline["final_recommendation"]["summary"]["keyword"] = "пеленки для животных"
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)

    package = build_pre_listing_optimization_package(product)

    assert package["ready_for_preflight"] is True
    assert package["gates"]["market_keyword_alignment"] is True
    assert not any("market keyword" in blocker.lower() for blocker in package["blockers"])
    assert any("market keyword" in warning.lower() for warning in package["warnings"])


def test_russian_content_must_include_verified_market_keyword():
    product = make_product(
        name="跨境爆品不倒翁猫玩具羽毛铃铛发声耐抓耐咬宠物玩具猫咪自嗨解闷",
        title_ru_seo="Пеленки для животных впитывающие для дома",
        rich_description=RU_DESCRIPTION,
    )
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step["step"] in {1, 3}:
            step["data"]["keyword"] = "игрушка для кошек"
    pipeline["final_recommendation"]["summary"]["keyword"] = "игрушка для кошек"
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)

    package = build_pre_listing_optimization_package(product)

    assert package["ready_for_preflight"] is True
    assert package["gates"]["content_keyword_alignment"] is True
    assert not any("verified market keyword" in blocker.lower() for blocker in package["blockers"])
    assert any("verified market keyword" in warning.lower() for warning in package["warnings"])


def test_keyword_plan_without_search_volume_backing_warns_instead_of_blocking():
    product = product_with_pipeline_updates(
        market_updates={
            "keyword": "",
            "search_count": 0,
            "seller_count": 0,
            "conversion_rate": 0,
            "market_avg_price": 0,
        }
    )
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step["step"] == 1:
            step["data"]["keyword_candidates"] = [
                {"keyword": "мягкая лежанка для кошек", "source": "generated", "topvisor_search_volume": 0}
            ]
    pipeline["final_recommendation"]["summary"]["keyword"] = ""
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)

    package = build_pre_listing_optimization_package(product)

    assert package["ready_for_preflight"] is True
    assert package["gates"]["keywords"] is True
    assert package["keyword_plan"]["search_volume_backed"] is False
    assert package["keyword_plan"]["primary_keyword_source"] == "unverified_fallback"
    assert not any("search-volume-backed keyword" in blocker for blocker in package["blockers"])
    assert any("search-volume-backed keyword" in warning for warning in package["warnings"])
    assert any("search-volume-backed keyword" in warning for warning in package["market_risk"])


def test_keyword_plan_uses_topvisor_positive_keyword_for_content_optimization():
    product = make_product(
        title_ru_seo="Мягкая лежанка для кошек с бортиками 52 см",
        rich_description=RU_DESCRIPTION.replace("лежанка для кошек", "мягкая лежанка для кошек"),
    )
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step["step"] == 1:
            step["data"]["keyword"] = ""
            step["data"]["search_count"] = 0
            step["data"]["keyword_candidates"] = [
                {"keyword": "лежанка для кошек", "source": "generated", "topvisor_search_volume": 0},
                {"keyword": "мягкая лежанка для кошек", "source": "topvisor_exact", "topvisor_search_volume": 1800},
            ]
        if step["step"] == 3:
            step["data"]["keyword"] = ""
            step["data"]["search_count"] = 0
    pipeline["final_recommendation"]["summary"]["keyword"] = ""
    pipeline["final_recommendation"]["summary"]["search_count"] = 0
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)

    package = build_pre_listing_optimization_package(product)

    assert package["keyword_plan"]["primary_keyword"] == "мягкая лежанка для кошек"
    assert package["keyword_plan"]["primary_keyword_source"] == "topvisor_exact"
    assert package["keyword_plan"]["topvisor_search_volume"] == 1800
    assert package["keyword_plan"]["search_volume_backed"] is True
    assert package["gates"]["content_keyword_alignment"] is True


def test_keyword_plan_rejects_generic_topvisor_phrase_as_primary_core_keyword():
    product = make_product(
        title_ru_seo="Игрушка для собак и кошек интерактивная 14 см",
        rich_description=RU_DESCRIPTION.replace("лежанка для кошек", "игрушка для собак"),
        keyword_ru="игрушка для собак",
    )
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step["step"] == 1:
            step["data"]["keyword_candidates"] = [
                {"keyword": "для кошек", "source": "topvisor_related", "topvisor_search_volume": 578370},
                {"keyword": "игрушка для собак", "source": "topvisor_exact", "topvisor_search_volume": 8712},
            ]
        if step["step"] == 3:
            step["data"]["keyword"] = "игрушка для собак"
            step["data"]["search_count"] = 8712
            step["data"]["data_source"] = "ozon_seller_cdp"
    pipeline["final_recommendation"]["summary"]["keyword"] = "игрушка для собак"
    pipeline["final_recommendation"]["summary"]["search_count"] = 8712
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)

    package = build_pre_listing_optimization_package(product)

    assert package["keyword_plan"]["primary_keyword"] == "игрушка для собак"
    assert package["keyword_plan"]["core_terms"][0]["term"] == "игрушка для собак"
    assert package["keyword_plan"]["title_terms"][0] == "игрушка для собак"


def test_keyword_plan_excludes_conflicting_audience_terms_from_listing_assets():
    product = make_product(
        title_ru_seo="Игрушка для собак интерактивная 14 см",
        rich_description=RU_DESCRIPTION.replace("лежанка для кошек", "игрушка для собак"),
        keyword_ru="игрушка для собак",
    )
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step["step"] == 1:
            step["data"]["keyword_candidates"] = [
                {"keyword": "игрушка для собак", "source": "topvisor_exact", "topvisor_search_volume": 8712},
                {"keyword": "для кошек", "source": "topvisor_related", "topvisor_search_volume": 578370},
                {"keyword": "игрушка для собак 14 см", "source": "topvisor_related", "topvisor_search_volume": 640},
            ]
        if step["step"] == 3:
            step["data"]["keyword"] = "игрушка для собак"
            step["data"]["search_count"] = 8712
            step["data"]["data_source"] = "ozon_seller_cdp"
    pipeline["final_recommendation"]["summary"]["keyword"] = "игрушка для собак"
    pipeline["final_recommendation"]["summary"]["search_count"] = 8712
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)

    package = build_pre_listing_optimization_package(product)

    keyword_plan = package["keyword_plan"]
    image_plan = package["image_plan"]
    assert keyword_plan["primary_keyword"] == "игрушка для собак"
    assert "для кошек" in [item["term"] for item in keyword_plan["attribute_terms"]]
    assert "для кошек" not in keyword_plan["listing_asset_usage"]["title"]
    assert "для кошек" not in keyword_plan["listing_asset_usage"]["description"]
    assert "для кошек" not in keyword_plan["listing_asset_usage"]["details"]
    assert "для кошек" not in keyword_plan["listing_asset_usage"]["image_text"]
    assert "для кошек" not in image_plan["hero_image"]["overlay_text_terms"]
    assert "для кошек" not in image_plan["hero_image"]["prompt"]


def test_keyword_plan_classifies_search_volume_backed_terms_for_listing_assets():
    product = make_product(
        title_ru_seo="Мягкая лежанка для кошек с бортиками 52 см",
        rich_description=RU_DESCRIPTION.replace("лежанка для кошек", "мягкая лежанка для кошек"),
    )
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step["step"] == 1:
            step["data"]["keyword_candidates"] = [
                {"keyword": "мягкая лежанка для кошек", "source": "topvisor_exact", "topvisor_search_volume": 1800},
                {"keyword": "лежанка для кошек с бортиками", "source": "topvisor_related", "topvisor_search_volume": 640},
                {"keyword": "лежанка для кошек 52 см", "source": "topvisor_related", "topvisor_search_volume": 390},
                {"keyword": "для спальни", "source": "generated", "topvisor_search_volume": 0},
            ]
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)

    package = build_pre_listing_optimization_package(product)
    keyword_plan = package["keyword_plan"]

    assert keyword_plan["core_terms"][0]["term"] == "мягкая лежанка для кошек"
    assert keyword_plan["core_terms"][0]["search_volume_backed"] is True
    assert any(item["term"] == "лежанка для кошек с бортиками" for item in keyword_plan["attribute_terms"])
    assert any(item["term"] == "лежанка для кошек 52 см" for item in keyword_plan["modifier_terms"])
    assert all(item["source"] != "generated" for item in keyword_plan["core_terms"])
    assert keyword_plan["listing_asset_usage"]["title"][0] == "мягкая лежанка для кошек"
    assert "мягкая лежанка для кошек" in keyword_plan["listing_asset_usage"]["image_text"]


def test_keyword_plan_classified_terms_must_have_positive_search_volume():
    product = make_product()
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step["step"] == 1:
            step["data"]["keyword_candidates"] = [
                {"keyword": "мягкая лежанка для кошек", "source": "topvisor_exact", "topvisor_search_volume": 1800},
                {"keyword": "лежанка для кошек с бортиками", "source": "topvisor_related", "topvisor_search_volume": 640},
                {"keyword": "лежанка для кошек без объема", "source": "topvisor_exact", "topvisor_search_volume": 0},
            ]
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)

    package = build_pre_listing_optimization_package(product)
    classified_terms = (
        package["keyword_plan"]["core_terms"]
        + package["keyword_plan"]["attribute_terms"]
        + package["keyword_plan"]["modifier_terms"]
        + package["keyword_plan"]["scenario_terms"]
        + package["keyword_plan"]["pain_point_terms"]
    )

    assert classified_terms
    assert all(item["search_volume"] > 0 for item in classified_terms)
    assert all(item["search_volume_backed"] is True for item in classified_terms)
    assert "лежанка для кошек без объема" not in [item["term"] for item in classified_terms]


def test_keyword_plan_classifies_scenario_and_pain_point_terms_from_verified_sources():
    product = make_product(
        title_ru_seo="Мягкая лежанка для кошек с бортиками для дома",
        rich_description=RU_DESCRIPTION.replace("лежанка для кошек", "мягкая лежанка для кошек"),
    )
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step["step"] == 1:
            step["data"]["keyword_candidates"] = [
                {"keyword": "мягкая лежанка для кошек", "source": "topvisor_exact", "topvisor_search_volume": 1800},
                {"keyword": "лежанка для кошек для дома", "source": "topvisor_related", "topvisor_search_volume": 520},
                {"keyword": "лежанка для кошек от тревоги", "source": "topvisor_related", "topvisor_search_volume": 310},
            ]
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)

    package = build_pre_listing_optimization_package(product)
    keyword_plan = package["keyword_plan"]

    assert any(item["term"] == "лежанка для кошек для дома" for item in keyword_plan["scenario_terms"])
    assert any(item["term"] == "лежанка для кошек от тревоги" for item in keyword_plan["pain_point_terms"])
    assert all(item["search_volume"] > 0 and item["source"].startswith("topvisor") for item in keyword_plan["scenario_terms"])
    assert all(item["search_volume"] > 0 and item["source"].startswith("topvisor") for item in keyword_plan["pain_point_terms"])
    assert "лежанка для кошек для дома" in keyword_plan["listing_asset_usage"]["details"]


def test_title_quality_keyword_position_warns_instead_of_blocking():
    product = make_product(
        title_ru_seo="Мягкая с бортиками 52 см лежанка для кошек",
    )

    package = build_pre_listing_optimization_package(product)

    assert package["ready_for_preflight"] is True
    assert package["gates"]["title_quality"] is True
    assert package["title_quality"]["blocker_codes"] == ["title_primary_keyword_not_at_front"]
    assert not any("core keyword" in blocker.lower() for blocker in package["blockers"])
    assert any("core keyword" in warning.lower() for warning in package["warnings"])


def test_audience_conflict_between_verified_keyword_and_title_warns_listing():
    product = make_product(
        title_ru_seo="Игрушка для кошек интерактивная с пером",
        rich_description=RU_DESCRIPTION.replace("лежанка для кошек", "игрушка для собак"),
    )
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step["step"] in {1, 3}:
            step["data"]["keyword"] = "игрушка для собак"
            step["data"]["keyword_candidates"] = [
                {"keyword": "игрушка для собак", "source": "topvisor_exact", "topvisor_search_volume": 2400},
            ]
    pipeline["final_recommendation"]["summary"]["keyword"] = "игрушка для собак"
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)

    package = build_pre_listing_optimization_package(product)

    assert package["ready_for_preflight"] is True
    assert package["gates"]["title_quality"] is True
    assert "title_audience_conflicts_with_verified_keyword" in package["title_quality"]["blocker_codes"]
    assert not any("audience" in blocker.lower() for blocker in package["blockers"])
    assert any("audience" in warning.lower() for warning in package["warnings"])


def test_professional_attributes_must_be_100_percent_complete():
    attrs = json.loads(make_product().ozon_attributes)
    attrs.pop("1006")
    attrs.pop("1007")
    product = make_product(ozon_attributes=json.dumps(attrs, ensure_ascii=False))

    package = build_pre_listing_optimization_package(product)

    assert package["ready_for_preflight"] is False
    assert package["gates"]["attributes"] is False
    assert package["attribute_package"]["professional_completeness_percent"] < 100
    assert package["attribute_package"]["missing_professional_attribute_groups"] == ["season"]
    assert package["attribute_package"]["not_applicable_professional_attribute_groups"] == []
    assert any("100% professional attributes" in blocker for blocker in package["blockers"])


def test_listing_fact_package_records_source_backed_professional_facts():
    package = build_pre_listing_optimization_package(make_product())
    fact_package = package["listing_fact_package"]

    assert package["gates"]["listing_facts"] is True
    assert fact_package["passed"] is True
    assert fact_package["completeness_percent"] == 100
    assert set(fact_package["required_groups"]) == {"brand", "material", "size", "season", "target_audience"}
    for group in fact_package["required_groups"]:
        fact = fact_package["facts"][group]
        assert fact["value"]
        assert fact["source_field"]
        assert fact["source_type"] in {"operator_no_brand_policy", "ozon_attribute", "collected_product"}
        assert fact["confidence"] >= 0.7
        assert fact["trusted_for_listing"] is True
    assert fact_package["facts"]["brand"]["value"] == "Нет бренда"
    assert fact_package["facts"]["brand"]["source_type"] == "operator_no_brand_policy"
    assert fact_package["collection_gap_tasks"] == []
    assert fact_package["manual_completion_tasks"] == []


def test_listing_fact_package_no_brand_policy_removes_brand_from_collection_tasks():
    attrs = json.loads(make_product().ozon_attributes)
    attrs.pop("85")
    attrs.pop("1006")
    attrs.pop("1007")
    product = make_product(ozon_attributes=json.dumps(attrs, ensure_ascii=False))

    package = build_pre_listing_optimization_package(product)
    fact_package = package["listing_fact_package"]

    assert package["ready_for_preflight"] is False
    assert package["gates"]["listing_facts"] is False
    assert fact_package["passed"] is False
    assert fact_package["facts"]["brand"]["value"] == "Нет бренда"
    assert fact_package["facts"]["brand"]["source_type"] == "operator_no_brand_policy"
    assert fact_package["missing_groups"] == ["season"]
    assert [task["group"] for task in fact_package["collection_gap_tasks"]] == ["season"]
    assert all(task["read_only"] is True for task in fact_package["collection_gap_tasks"])
    assert [task["group"] for task in fact_package["manual_completion_tasks"]] == ["season"]
    assert any("source-backed listing facts" in blocker for blocker in package["blockers"])


def test_ai_generated_brand_source_is_overridden_by_no_brand_policy():
    attrs = json.loads(make_product().ozon_attributes)
    attrs.pop("85")
    attrs["_attribute_sources"] = {
        "1006": {"source_type": "ai_generated", "source_field": "ai.brand_guess", "confidence": 0.95},
        "1007": {"source_type": "generated", "source_field": "ai.season_guess", "confidence": 0.95},
    }
    product = make_product(ozon_attributes=json.dumps(attrs, ensure_ascii=False))

    package = build_pre_listing_optimization_package(product)
    fact_package = package["listing_fact_package"]

    assert package["ready_for_preflight"] is False
    assert package["gates"]["listing_facts"] is False
    assert fact_package["facts"]["brand"]["value"] == "Нет бренда"
    assert fact_package["facts"]["brand"]["source_type"] == "operator_no_brand_policy"
    assert fact_package["facts"]["brand"]["trusted_for_listing"] is True
    assert fact_package["facts"]["season"]["trusted_for_listing"] is False
    assert fact_package["untrusted_groups"] == ["season"]
    assert any(task["reason"] == "ai_or_generated_source_not_allowed" for task in fact_package["manual_completion_tasks"])


def test_listing_fact_package_replaces_real_brand_dictionary_with_no_brand_policy():
    product = make_product(
        name="狗狗猫咪宠物玩具不倒翁扭扭玩具",
        description="材质木 产品类别啃咬玩具",
        length_cm=14.5,
        width_cm=5.5,
        height_cm=5.5,
    )
    attrs = {
        "_type_id": 95238,
        "_required_attribute_ids": [85, 8229, 4958],
        "85": {"dictionary_value_id": 33228},
        "8229": {"dictionary_value_id": 95238},
        "4958": [{"dictionary_value_id": 33746}, {"dictionary_value_id": 33754}],
        "1007": "всесезонный",
        "_attribute_sources": {
            "85": {
                "source_type": "ozon_official_dictionary",
                "source_field": "metadata.dictionary_values.85",
                "confidence": 0.95,
            },
            "8229": {
                "source_type": "ozon_official_dictionary",
                "source_field": "metadata.type_id",
                "confidence": 0.95,
            },
            "4958": {
                "source_type": "collected_product",
                "source_field": "name,description,main_sku_name,sku_options",
                "confidence": 0.8,
            },
        },
    }

    fact_package = build_listing_fact_package(product, attrs)

    assert fact_package["passed"] is True
    assert fact_package["facts"]["brand"]["value"] == "Нет бренда"
    assert fact_package["facts"]["brand"]["source_field"] == "brand_policy.no_brand"
    assert fact_package["facts"]["brand"]["source_type"] == "operator_no_brand_policy"
    assert fact_package["facts"]["target_audience"]["source_field"] == "name,description,main_sku_name,sku_options"
    assert fact_package["facts"]["material"]["value"] == "дерево"
    assert fact_package["facts"]["size"]["value"] == "14.5 x 5.5 x 5.5 cm"
    assert fact_package["missing_groups"] == []


def test_professional_attribute_package_reuses_source_backed_fact_semantics():
    product = make_product(
        name="狗狗猫咪宠物玩具不倒翁扭扭玩具",
        description="材质木 产品类别啃咬玩具",
        length_cm=14.5,
        width_cm=5.5,
        height_cm=5.5,
        ozon_category_id=17028968,
    )
    attrs = {
        "_type_id": 95238,
        "_required_attribute_ids": [85, 8229, 4958],
        "85": {"dictionary_value_id": 33228},
        "8229": {"dictionary_value_id": 95238},
        "4958": [{"dictionary_value_id": 33746}, {"dictionary_value_id": 33754}],
        "_attribute_sources": {
            "85": {
                "source_type": "ozon_official_dictionary",
                "source_field": "metadata.dictionary_values.85",
                "confidence": 0.95,
            },
            "8229": {
                "source_type": "ozon_official_dictionary",
                "source_field": "metadata.type_id",
                "confidence": 0.95,
            },
            "4958": {
                "source_type": "collected_product",
                "source_field": "name,description,main_sku_name,sku_options",
                "confidence": 0.8,
            },
        },
    }
    product.ozon_attributes = json.dumps(attrs, ensure_ascii=False)

    package = build_pre_listing_optimization_package(product)

    assert package["attribute_package"]["present_professional_attribute_groups"] == [
        "brand",
        "material",
        "size",
        "target_audience",
    ]
    assert package["attribute_package"]["missing_professional_attribute_groups"] == []
    assert package["attribute_package"]["not_applicable_professional_attribute_groups"] == ["season"]


def test_professional_attribute_package_does_not_count_loose_brand_markers():
    attrs = json.loads(make_product().ozon_attributes)
    attrs.pop("85")
    attrs["1006"] = "OwnBrand"
    attrs.pop("1007")
    attrs["_attribute_sources"] = {
        "1006": {"source_type": "ai_generated", "source_field": "ai.brand_guess", "confidence": 0.95},
    }
    product = make_product(ozon_attributes=json.dumps(attrs, ensure_ascii=False))

    package = build_pre_listing_optimization_package(product)

    assert "brand" in package["attribute_package"]["present_professional_attribute_groups"]
    assert package["listing_fact_package"]["facts"]["brand"]["source_type"] == "operator_no_brand_policy"
    assert package["listing_fact_package"]["missing_groups"] == ["season"]
    assert package["attribute_package"]["missing_professional_attribute_groups"] == ["season"]


def test_pet_toy_metadata_without_season_does_not_require_season(monkeypatch):
    product = make_product(
        name="狗狗猫咪宠物玩具不倒翁扭扭玩具",
        description="材质木 产品类别啃咬玩具",
        length_cm=14.5,
        width_cm=5.5,
        height_cm=5.5,
        ozon_category_id=17028968,
    )
    attrs = {
        "_type_id": 95238,
        "_required_attribute_ids": [85, 8229, 4958],
        "85": {"dictionary_value_id": 33228},
        "8229": {"dictionary_value_id": 95238},
        "4958": [{"dictionary_value_id": 33746}, {"dictionary_value_id": 33754}],
        "_attribute_sources": {
            "85": {
                "source_type": "ozon_official_dictionary",
                "source_field": "metadata.dictionary_values.85",
                "confidence": 0.95,
            },
            "8229": {
                "source_type": "ozon_official_dictionary",
                "source_field": "metadata.type_id",
                "confidence": 0.95,
            },
            "4958": {
                "source_type": "collected_product",
                "source_field": "name,description,main_sku_name,sku_options",
                "confidence": 0.8,
            },
        },
    }
    product.ozon_attributes = json.dumps(attrs, ensure_ascii=False)
    monkeypatch.setattr(
        "app.services.pre_listing_optimization.get_cached_metadata",
        lambda description_category_id, type_id: {
            "description_category_id": description_category_id,
            "type_id": type_id,
            "attributes": [
                {"id": 85, "name": "Бренд", "is_required": True},
                {"id": 4967, "name": "Материал", "is_required": False},
                {"id": 4382, "name": "Размеры, мм", "is_required": False},
                {"id": 4958, "name": "Предназначено для", "is_required": True},
            ],
            "source": "ozon_seller_api",
        },
    )

    package = build_pre_listing_optimization_package(product)

    assert package["attribute_package"]["professional_attribute_groups"] == [
        "brand",
        "material",
        "size",
        "target_audience",
    ]
    assert package["attribute_package"]["not_applicable_professional_attribute_groups"] == ["season"]
    assert package["attribute_package"]["missing_professional_attribute_groups"] == []
    assert package["listing_fact_package"]["required_groups"] == [
        "brand",
        "material",
        "size",
        "target_audience",
    ]
    assert package["gates"]["attributes"] is True
    assert package["gates"]["listing_facts"] is True


def test_metadata_with_season_attribute_keeps_season_required(monkeypatch):
    attrs = json.loads(make_product().ozon_attributes)
    attrs.pop("1007")
    product = make_product(ozon_attributes=json.dumps(attrs, ensure_ascii=False))
    monkeypatch.setattr(
        "app.services.pre_listing_optimization.get_cached_metadata",
        lambda description_category_id, type_id: {
            "description_category_id": description_category_id,
            "type_id": type_id,
            "attributes": [
                {"id": 85, "name": "Бренд", "is_required": True},
                {"id": 8229, "name": "Материал", "is_required": True},
                {"id": 9048, "name": "Размер", "is_required": True},
                {"id": 1001, "name": "Предназначено для", "is_required": True},
                {"id": 1007, "name": "Сезон", "is_required": True},
            ],
        },
    )

    package = build_pre_listing_optimization_package(product)

    assert package["attribute_package"]["missing_professional_attribute_groups"] == ["season"]
    assert package["listing_fact_package"]["missing_groups"] == ["season"]
    assert package["gates"]["attributes"] is False
    assert package["gates"]["listing_facts"] is False


def test_image_plan_uses_verified_keyword_closed_loop_for_click_and_conversion_assets():
    product = make_product(
        title_ru_seo="Мягкая лежанка для кошек с бортиками 52 см",
        rich_description=RU_DESCRIPTION.replace("лежанка для кошек", "мягкая лежанка для кошек"),
    )
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step["step"] == 1:
            step["data"]["keyword_candidates"] = [
                {"keyword": "мягкая лежанка для кошек", "source": "topvisor_exact", "topvisor_search_volume": 1800},
                {"keyword": "лежанка для кошек с бортиками", "source": "topvisor_related", "topvisor_search_volume": 640},
            ]
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)

    package = build_pre_listing_optimization_package(product)
    image_plan = package["image_plan"]

    assert image_plan["closed_loop"]["recommendation_signal"] == "attribute-complete searchable product card"
    assert image_plan["closed_loop"]["click_signal"] == "differentiated hero image with verified keyword context"
    assert image_plan["closed_loop"]["conversion_signal"] == "detail images answer use, size, material, comparison"
    assert image_plan["hero_image"]["keyword_context"] == "мягкая лежанка для кошек"
    assert image_plan["hero_image"]["overlay_text_terms"][0] == "мягкая лежанка для кошек"
    assert [item["type"] for item in image_plan["detail_images"]] == [
        "selling_point",
        "size",
        "scenario",
        "comparison",
        "material",
    ]


def test_preflight_package_requires_ready_operational_package(tmp_path):
    product = make_product(
        verdict="approved",
        title_ru_seo="",
        rich_description="",
        pipeline_result=json.dumps(
            {
                "competitors": {
                    "data_unavailable": True,
                    "competitor_count": 0,
                    "avg_price": 0,
                    "search_volume": 5000,
                },
                "recommendation": {"action": "approve"},
            },
            ensure_ascii=False,
        ),
    )

    with pytest.raises(PreListingOptimizationError) as exc:
        build_preflight_package(product, tmp_path)

    assert exc.value.code == "operational_package_not_ready"
    assert "Russian title and description" in exc.value.message


def test_preflight_package_persists_operational_package_for_ready_product(tmp_path):
    product = make_product()

    result = build_preflight_package(product, tmp_path)
    operational_path = result.package_dir / "operational_package.json"

    assert operational_path.exists()
    package = json.loads(operational_path.read_text(encoding="utf-8"))
    assert package["ready_for_preflight"] is True
    assert result.report["operational_optimization"]["ready_for_preflight"] is True
    assert result.report["operational_optimization"]["keyword_plan"] == package["keyword_plan"]
    assert result.report["operational_optimization"]["image_plan"]["closed_loop"] == package["image_plan"]["closed_loop"]
    assert result.report["operational_optimization"]["attribute_package"] == package["attribute_package"]
    assert result.report["operational_optimization"]["listing_fact_package"] == package["listing_fact_package"]


@pytest.mark.parametrize(
    ("case_name", "product", "failed_gate", "blocker_text"),
    [
        (
            "weak_demand",
            product_with_pipeline_updates(market_updates={"search_count": 90}),
            "market_demand",
            "Market demand is too weak",
        ),
        (
            "red_ocean",
            product_with_pipeline_updates(market_updates={"seller_count": 240}),
            "competition",
            "Competition is too saturated",
        ),
        (
            "weak_conversion",
            product_with_pipeline_updates(market_updates={"conversion_rate": 0.7}),
            "conversion",
            "Conversion evidence is too weak",
        ),
        (
            "logistics_risk",
            product_with_pipeline_updates(product_updates={"weight_g": 52000, "length_cm": 120, "width_cm": 80, "height_cm": 70}),
            "logistics",
            "Logistics risk is too high",
        ),
    ],
)
def test_professional_gate_classifies_operator_risks(case_name, product, failed_gate, blocker_text):
    package = build_pre_listing_optimization_package(product)

    if failed_gate in {"market_demand", "competition", "conversion"}:
        assert package["ready_for_preflight"] is True, case_name
        assert package["gates"][failed_gate] is True, case_name
        assert not any(blocker_text in blocker for blocker in package["blockers"]), case_name
        assert any(blocker_text in warning for warning in package["warnings"]), case_name
        assert package["diff_classification"] == "ready_to_list"
    else:
        assert package["ready_for_preflight"] is False, case_name
        assert package["gates"][failed_gate] is False, case_name
        assert any(blocker_text in blocker for blocker in package["blockers"]), case_name
        assert package["diff_classification"] == "false_positive_recheck"


def test_twelve_sample_operator_acceptance_matrix_filters_bad_products_and_keeps_good_products():
    scenarios = [
        ("good_1", make_product(id=101), True, "operator_accept"),
        ("good_2", product_with_pipeline_updates(product_updates={"id": 102, "main_sku_name": "gray"}), True, "operator_accept"),
        ("good_3", product_with_pipeline_updates(product_updates={"id": 103, "sell_price_rub": 1590}), True, "operator_accept"),
        (
            "low_profit_1",
            product_with_pipeline_updates(product_updates={"id": 201}, profit_updates={"profit_rub": 40, "margin_rate": 8}),
            True,
            "operator_accept",
        ),
        (
            "low_profit_2",
            product_with_pipeline_updates(product_updates={"id": 202}, profit_updates={"profit_rub": 0, "margin_rate": 0}),
            True,
            "operator_accept",
        ),
        (
            "no_market_1",
            product_with_pipeline_updates(
                product_updates={"id": 301},
                market_updates={"search_count": 0, "seller_count": 0, "conversion_rate": 0, "market_avg_price": 0},
            ),
            True,
            "operator_accept",
        ),
        (
            "no_market_2",
            product_with_pipeline_updates(
                product_updates={"id": 302},
                market_updates={"search_count": 1200, "seller_count": 0, "conversion_rate": 0, "market_avg_price": 0},
            ),
            True,
            "operator_accept",
        ),
        (
            "red_ocean_1",
            product_with_pipeline_updates(product_updates={"id": 401}, market_updates={"seller_count": 140}),
            True,
            "operator_accept",
        ),
        (
            "red_ocean_2",
            product_with_pipeline_updates(product_updates={"id": 402}, market_updates={"seller_count": 220}),
            True,
            "operator_accept",
        ),
        (
            "logistics_risk",
            product_with_pipeline_updates(product_updates={"id": 501, "weight_g": 52000, "length_cm": 130, "width_cm": 90, "height_cm": 80}),
            False,
            "logistics",
        ),
        (
            "content_hard_1",
            product_with_pipeline_updates(product_updates={"id": 601, "rich_description": "袣芯褉芯褌泻芯械 芯锌懈褋邪薪懈械."}),
            False,
            "content",
        ),
        (
            "content_hard_2",
            product_with_pipeline_updates(product_updates={"id": 602, "main_image": "", "images": "[]"}),
            False,
            "image_plan",
        ),
    ]

    results = []
    for name, product, expected_ready, expected_gate in scenarios:
        package = build_pre_listing_optimization_package(product)
        results.append(
            {
                "scenario": name,
                "expected_ready": expected_ready,
                "actual_ready": package["ready_for_preflight"],
                "failed_gates": [gate for gate, passed in package["gates"].items() if not passed],
                "blockers": package["blockers"],
                "diff_classification": package["diff_classification"],
                "operator_review": package["operator_review"],
            }
        )
        assert package["ready_for_preflight"] is expected_ready, name
        if expected_ready:
            assert package["diff_classification"] in {"ready_to_list", "needs_market_data"}, name
            assert package["operator_review"]["why_russian_user_needs_it"], name
            assert package["operator_review"]["why_now_can_sell"], name
            assert package["operator_review"]["why_we_can_compete"], name
            assert package["operator_review"]["why_images_can_convert"], name
        else:
            assert expected_gate in package["gates"], name
            assert package["gates"][expected_gate] is False, name

    assert len(results) == 12
    assert sum(1 for item in results if item["actual_ready"]) == 9
