from app.config import Settings
from app.models.collected_product import CollectedProduct
from app.services.supplier_stability_scoring import (
    SupplierStabilityThresholds,
    score_supplier_stability,
)


def make_product(**overrides):
    data = {
        "id": 42,
        "name": "sample product",
        "supplier": (
            "义乌市样例宠物用品有限公司关注客服商品入驻3年主营：猫狗用品"
            "店铺回头率52%店铺服务分4.5分准时发货率98%店铺好评率96.5%"
        ),
        "url_1688": "https://detail.1688.com/offer/12345.html",
        "sales_count": 300,
    }
    data.update(overrides)
    return CollectedProduct(**data)


def thresholds(**overrides):
    data = {
        "full_evidence_score": 100,
        "limited_evidence_score": 70,
        "min_sales_count": 1,
        "min_store_age_years": 1,
        "min_repurchase_rate": 20.0,
        "min_service_score": 4.0,
        "min_on_time_shipping_rate": 95.0,
        "min_positive_review_rate": 90.0,
        "warning_penalty": 10,
    }
    data.update(overrides)
    return SupplierStabilityThresholds(**data)


def test_complete_supplier_history_passes_with_explainable_metrics():
    result = score_supplier_stability(make_product(), thresholds())

    assert result["passed"] is True
    assert result["score"] == 100
    assert result["supplier_name"] == "义乌市样例宠物用品有限公司"
    assert result["sales_count_1688"] == 300
    assert result["history_metrics"] == {
        "store_age_years": 3,
        "repurchase_rate": 52.0,
        "service_score": 4.5,
        "on_time_shipping_rate": 98.0,
        "positive_review_rate": 96.5,
    }
    assert result["blockers"] == []
    assert result["warnings"] == []


def test_supplier_without_history_metrics_uses_degraded_fallback():
    result = score_supplier_stability(
        make_product(supplier="Ningbo Pet Factory"),
        thresholds(),
    )

    assert result["passed"] is True
    assert result["score"] == 70
    assert result["warning_codes"] == ["supplier_history_metrics_missing"]


def test_missing_supplier_identity_is_blocked():
    result = score_supplier_stability(make_product(supplier=""), thresholds())

    assert result["passed"] is False
    assert result["score"] == 0
    assert result["blocker_codes"] == ["supplier_identity_missing"]


def test_non_1688_detail_url_is_blocked():
    result = score_supplier_stability(
        make_product(url_1688="https://example.com/product/12345"),
        thresholds(),
    )

    assert result["passed"] is False
    assert result["score"] == 0
    assert result["blocker_codes"] == ["supplier_1688_detail_url_invalid"]


def test_low_supplier_metrics_and_missing_sales_are_warned_and_penalized():
    result = score_supplier_stability(
        make_product(
            supplier=(
                "义乌市样例宠物用品有限公司关注客服商品入驻0年"
                "店铺回头率10%店铺服务分3.5分准时发货率80%店铺好评率75%"
            ),
            sales_count=0,
        ),
        thresholds(warning_penalty=10),
    )

    assert result["passed"] is True
    assert result["score"] == 40
    assert result["warning_codes"] == [
        "supplier_sales_below_configured_minimum",
        "supplier_store_age_below_configured_minimum",
        "supplier_repurchase_rate_below_configured_minimum",
        "supplier_service_score_below_configured_minimum",
        "supplier_on_time_shipping_rate_below_configured_minimum",
        "supplier_positive_review_rate_below_configured_minimum",
    ]


def test_supplier_thresholds_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("SUPPLIER_STABILITY_MIN_SALES_COUNT", "100")
    monkeypatch.setenv("SUPPLIER_STABILITY_MIN_SERVICE_SCORE", "4.8")
    monkeypatch.setenv("SUPPLIER_STABILITY_WARNING_PENALTY", "7")

    configured = SupplierStabilityThresholds.from_settings(Settings(_env_file=None))

    assert configured.min_sales_count == 100
    assert configured.min_service_score == 4.8
    assert configured.warning_penalty == 7
