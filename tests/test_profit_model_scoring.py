from app.config import Settings
from app.models.collected_product import CollectedProduct
from app.services.profit_model_scoring import ProfitModelThresholds, score_profit_model


def make_product(**overrides):
    data = {
        "id": 42,
        "name": "sample product",
        "category": "pet",
        "price_cny": 25,
        "main_sku_price": 25,
        "sku_selected_index": 0,
        "sell_price_rub": 1490,
        "shipping_fee": -1,
    }
    data.update(overrides)
    return CollectedProduct(**data)


def thresholds(**overrides):
    data = {
        "min_margin_rate": 20.0,
        "min_profit_rub": 100.0,
        "strong_margin_rate": 35.0,
        "exchange_rate_cny_rub": 12.5,
        "default_return_rate": 0.05,
        "default_exchange_loss_rate": 0.02,
        "default_domestic_shipping_cny": 3.0,
        "default_packaging_cost_cny": 1.5,
        "default_commission_rate": 0.12,
        "strong_score": 100,
        "acceptable_score": 80,
        "weak_score": 30,
    }
    data.update(overrides)
    return ProfitModelThresholds(**data)


def profit(**overrides):
    data = {
        "sell_price_rub": 1490,
        "cost_breakdown": {
            "purchase_cny": 25,
            "logistics_cny": 8.5,
            "commission_rate": 0.12,
            "return_rate": 0.05,
            "exchange_loss_rate": 0.02,
            "packaging_cost_cny": 1.5,
            "domestic_shipping_cny": 3,
        },
    }
    data.update(overrides)
    return data


def test_profit_model_scores_complete_local_cost_breakdown():
    result = score_profit_model(make_product(), profit(), thresholds())

    assert result["passed"] is True
    assert result["score"] == 100
    assert result["sell_price_rub"] == 1490
    assert result["cost_breakdown"]["purchase_cost_rub"] == 312.5
    assert result["cost_breakdown"]["logistics_cost_rub"] == 106.25
    assert result["cost_breakdown"]["commission_rub"] == 178.8
    assert result["cost_breakdown"]["return_loss_rub"] == 74.5
    assert result["cost_breakdown"]["exchange_loss_rub"] == 9.5
    assert result["cost_breakdown"]["packaging_cost_rub"] == 18.75
    assert result["total_cost_rub"] == 737.8
    assert result["profit_rub"] == 752.2
    assert result["margin_rate"] == 50.48
    assert result["blocker_codes"] == []


def test_profit_model_uses_defaults_but_warns_for_missing_optional_cost_facts():
    result = score_profit_model(
        make_product(),
        profit(cost_breakdown={"purchase_cny": 25, "logistics_cny": 8.5}),
        thresholds(),
    )

    assert result["passed"] is True
    assert result["warning_codes"] == [
        "profit_model_default_commission_rate_used",
        "profit_model_default_return_rate_used",
        "profit_model_default_exchange_loss_rate_used",
        "profit_model_default_domestic_shipping_used",
        "profit_model_default_packaging_cost_used",
    ]


def test_profit_model_blocks_missing_required_cost_facts():
    result = score_profit_model(
        make_product(price_cny=0, main_sku_price=0, sell_price_rub=0),
        {"sell_price_rub": 0, "cost_breakdown": {}},
        thresholds(),
    )

    assert result["passed"] is False
    assert result["score"] == 0
    assert result["blocker_codes"] == [
        "profit_model_sell_price_missing",
        "profit_model_purchase_cost_missing",
        "profit_model_logistics_cost_missing",
    ]


def test_profit_model_blocks_invalid_negative_cost_fact():
    result = score_profit_model(
        make_product(),
        profit(cost_breakdown={"purchase_cny": 25, "logistics_cny": -3}),
        thresholds(),
    )

    assert result["passed"] is False
    assert result["blocker_codes"] == ["profit_model_negative_cost_value"]


def test_profit_model_blocks_low_margin_or_profit():
    result = score_profit_model(
        make_product(),
        profit(sell_price_rub=520),
        thresholds(min_margin_rate=20, min_profit_rub=100),
    )

    assert result["passed"] is False
    assert result["score"] == 30
    assert result["blocker_codes"] == [
        "profit_model_profit_below_configured_minimum",
        "profit_model_margin_below_configured_minimum",
    ]


def test_profit_model_thresholds_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("PROFIT_MODEL_MIN_MARGIN_RATE", "55")
    monkeypatch.setenv("PROFIT_MODEL_MIN_PROFIT_RUB", "800")
    monkeypatch.setenv("PROFIT_MODEL_STRONG_MARGIN_RATE", "60")
    monkeypatch.setenv("PROFIT_MODEL_DEFAULT_COMMISSION_RATE", "0.2")

    configured = ProfitModelThresholds.from_settings(Settings(_env_file=None))
    result = score_profit_model(make_product(), profit(), configured)

    assert configured.min_margin_rate == 55
    assert configured.min_profit_rub == 800
    assert configured.strong_margin_rate == 60
    assert configured.default_commission_rate == 0.2
    assert result["blocker_codes"] == [
        "profit_model_profit_below_configured_minimum",
        "profit_model_margin_below_configured_minimum",
    ]
