import json

from app.config import Settings
from app.models.collected_product import CollectedProduct
from app.services.cost_scoring import CostScoringThresholds, score_1688_cost


def make_product(**overrides):
    data = {
        "id": 42,
        "name": "sample product",
        "price_cny": 25,
        "main_sku_price": 0,
        "sku_selected_index": None,
        "sku_prices": "[]",
    }
    data.update(overrides)
    return CollectedProduct(**data)


def thresholds(**overrides):
    data = {
        "min_plausible_cny": 0.5,
        "max_plausible_cny": 300.0,
        "selected_sku_score": 100,
        "base_price_score": 85,
        "range_mismatch_penalty": 20,
    }
    data.update(overrides)
    return CostScoringThresholds(**data)


def test_cost_score_prefers_selected_main_sku_price_fact():
    product = make_product(
        price_cny=25,
        main_sku_price=8,
        sku_selected_index=0,
        sku_prices=json.dumps([8, 12]),
    )

    result = score_1688_cost(product, thresholds())

    assert result["passed"] is True
    assert result["score"] == 100
    assert result["purchase_price_cny"] == 8
    assert result["selected_price_source"] == "main_sku_price"
    assert result["blockers"] == []


def test_cost_score_falls_back_to_collected_base_price():
    result = score_1688_cost(make_product(price_cny=25), thresholds())

    assert result["passed"] is True
    assert result["score"] == 85
    assert result["purchase_price_cny"] == 25
    assert result["selected_price_source"] == "price_cny"


def test_cost_score_warns_and_penalizes_price_outside_collected_range():
    result = score_1688_cost(
        make_product(
            price_cny=25,
            price_range_min=1.3,
            price_range_max=5,
            main_sku_price=25,
            sku_selected_index=0,
            sku_prices=json.dumps([25]),
        ),
        thresholds(range_mismatch_penalty=20),
    )

    assert result["passed"] is True
    assert result["score"] == 80
    assert result["warning_codes"] == ["purchase_cost_outside_collected_range"]
    assert result["warnings"]


def test_cost_score_blocks_missing_purchase_price():
    result = score_1688_cost(make_product(price_cny=0), thresholds())

    assert result["passed"] is False
    assert result["score"] == 0
    assert result["blocker_codes"] == ["missing_purchase_cost"]


def test_cost_score_blocks_implausibly_low_purchase_price():
    result = score_1688_cost(make_product(price_cny=0.2), thresholds())

    assert result["passed"] is False
    assert result["score"] == 0
    assert result["blocker_codes"] == ["purchase_cost_below_configured_minimum"]


def test_cost_score_blocks_implausibly_high_purchase_price():
    result = score_1688_cost(make_product(price_cny=350), thresholds())

    assert result["passed"] is False
    assert result["score"] == 0
    assert result["blocker_codes"] == ["purchase_cost_above_configured_maximum"]


def test_cost_thresholds_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("COST_SCORE_MIN_PLAUSIBLE_CNY", "2.5")
    monkeypatch.setenv("COST_SCORE_MAX_PLAUSIBLE_CNY", "20")
    configured = CostScoringThresholds.from_settings(Settings(_env_file=None))

    too_low = score_1688_cost(make_product(price_cny=2), configured)
    too_high = score_1688_cost(make_product(price_cny=21), configured)

    assert too_low["blocker_codes"] == ["purchase_cost_below_configured_minimum"]
    assert too_high["blocker_codes"] == ["purchase_cost_above_configured_maximum"]
