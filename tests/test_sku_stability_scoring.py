import json

from app.config import Settings
from app.models.collected_product import CollectedProduct
from app.services.sku_stability_scoring import SkuStabilityThresholds, score_sku_stability


def make_product(**overrides):
    data = {
        "id": 42,
        "name": "sample product",
        "price_cny": 25,
        "sku_options": json.dumps(["blue"], ensure_ascii=False),
        "sku_prices": json.dumps([25], ensure_ascii=False),
        "sku_selected_index": 0,
        "main_sku_name": "blue",
        "main_sku_price": 25,
        "needs_manual_selection": False,
        "sku_yinliu_flags": json.dumps([False], ensure_ascii=False),
    }
    data.update(overrides)
    return CollectedProduct(**data)


def test_single_sku_with_selected_price_passes():
    result = score_sku_stability(make_product())

    assert result["passed"] is True
    assert result["score"] == 100
    assert result["selected_price_cny"] == 25
    assert not result["blockers"]


def test_missing_sku_details_with_base_price_uses_degraded_fallback():
    result = score_sku_stability(
        make_product(
            sku_options="[]",
            sku_prices="[]",
            sku_selected_index=None,
            main_sku_name="",
            main_sku_price=0,
        )
    )

    assert result["passed"] is True
    assert result["score"] == 75
    assert "sku_details_missing_using_base_price" in result["warning_codes"]


def test_multi_sku_without_selection_is_blocked():
    result = score_sku_stability(
        make_product(
            sku_options=json.dumps(["blue", "gray"]),
            sku_prices=json.dumps([25, 27]),
            sku_selected_index=None,
        )
    )

    assert result["passed"] is False
    assert "multi_sku_selection_required" in result["blocker_codes"]


def test_manual_selection_required_is_blocked():
    result = score_sku_stability(make_product(needs_manual_selection=True))

    assert result["passed"] is False
    assert "manual_sku_selection_required" in result["blocker_codes"]


def test_mismatched_sku_options_and_prices_are_blocked():
    result = score_sku_stability(
        make_product(
            sku_options=json.dumps(["blue", "gray"]),
            sku_prices=json.dumps([25]),
        )
    )

    assert result["passed"] is False
    assert "sku_option_price_count_mismatch" in result["blocker_codes"]


def test_selected_sku_index_out_of_range_is_blocked():
    result = score_sku_stability(make_product(sku_selected_index=2))

    assert result["passed"] is False
    assert "selected_sku_index_out_of_range" in result["blocker_codes"]


def test_invalid_sku_price_is_blocked():
    result = score_sku_stability(make_product(sku_prices=json.dumps([0])))

    assert result["passed"] is False
    assert "invalid_sku_prices" in result["blocker_codes"]


def test_high_price_spread_is_warned_and_penalized():
    thresholds = SkuStabilityThresholds(
        full_evidence_score=100,
        base_price_fallback_score=75,
        price_spread_warning_ratio=3,
        warning_penalty=15,
    )
    result = score_sku_stability(
        make_product(
            sku_options=json.dumps(["basic", "premium"]),
            sku_prices=json.dumps([10, 40]),
            sku_selected_index=0,
            main_sku_name="basic",
            main_sku_price=10,
        ),
        thresholds=thresholds,
    )

    assert result["passed"] is True
    assert result["score"] == 85
    assert result["max_to_min_price_ratio"] == 4
    assert "sku_price_spread_high" in result["warning_codes"]


def test_yinliu_sku_is_warned_and_penalized():
    result = score_sku_stability(make_product(sku_yinliu_flags=json.dumps([True])))

    assert result["passed"] is True
    assert result["score"] == 85
    assert result["yinliu_sku_count"] == 1
    assert "yinliu_sku_detected" in result["warning_codes"]


def test_thresholds_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("SKU_STABILITY_PRICE_SPREAD_WARNING_RATIO", "1.5")
    monkeypatch.setenv("SKU_STABILITY_WARNING_PENALTY", "22")

    thresholds = SkuStabilityThresholds.from_settings(Settings(_env_file=None))

    assert thresholds.price_spread_warning_ratio == 1.5
    assert thresholds.warning_penalty == 22
