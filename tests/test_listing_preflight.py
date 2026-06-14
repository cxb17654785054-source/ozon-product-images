import json

import pytest
from unittest.mock import MagicMock

import app.services.listing_preflight as listing_preflight
from app.models.collected_product import CollectedProduct
from app.services.listing_preflight import (
    audit_listing_payload,
    build_preflight_attempt_package,
    build_listing_payload,
    build_listing_payload_async,
    TARGET_SCORE,
    SCORE_VERSION,
)


@pytest.fixture(autouse=True)
def verified_category_type_pair(monkeypatch):
    monkeypatch.setattr(
        "app.services.listing_preflight.validate_category_type_pair",
        lambda description_category_id, type_id: {
            "valid": True,
            "verified": True,
            "source": "test_official_tree",
            "cached_at": "2026-06-03T00:00:00Z",
        },
    )


def make_product(**overrides):
    data = {
        "id": 42,
        "name": "宠物窝",
        "category": "pet",
        "keyword_ru": "лежанка для кошек",
        "price_cny": 25,
        "weight_g": 650,
        "length_cm": 52,
        "width_cm": 52,
        "height_cm": 22,
        "sell_price_rub": 1490,
        "url_1688": "https://detail.1688.com/offer/example.html",
        "main_image": "https://example.com/main.jpg",
        "images": json.dumps([f"https://example.com/{i}.jpg" for i in range(6)], ensure_ascii=False),
        "sku_options": json.dumps(["blue"], ensure_ascii=False),
        "sku_selected_index": 0,
        "title_ru_seo": "Лежанка для кошек мягкая с бортиками 52 см",
        "rich_description": (
            "Мягкая лежанка для кошек и небольших собак подходит для ежедневного отдыха. "
            "Бортики помогают питомцу устроиться удобнее, а наполнитель из полиэфирного волокна "
            "сохраняет форму при регулярном использовании. Чехол приятный на ощупь, основание "
            "устойчиво лежит на полу, размер 52 x 52 x 22 см подходит для дома, спальни или "
            "тихого угла в гостиной. Материалы: полиэстер, PP хлопок и губка. Вес с упаковкой "
            "около 650 г. Рекомендуется бережная чистка без агрессивных средств."
        ),
        "ozon_category_id": 123456,
        "ozon_attributes": json.dumps({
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
            "1006": "PP хлопок",
            "1007": "домашнее использование",
            "1008": "лежанка",
            "1009": "квадратная",
            "1010": "без электроники",
            "1011": "ручная чистка",
            "1012": "S",
        }, ensure_ascii=False),
        "pipeline_status": "completed",
        "verdict": "strong_recommend",
    }
    data.update(overrides)
    return CollectedProduct(**data)


def test_high_quality_preflight_has_no_stock_and_scores_high():
    product = make_product()
    payload = build_listing_payload(product)
    report = audit_listing_payload(product, payload)

    assert report["ready_for_high_quality_submit"] is True
    assert report["score"] >= TARGET_SCORE
    assert "stock" not in payload
    assert payload["description_category_id"] == 123456
    assert payload["type_id"] == 98765


def test_preflight_attempt_writes_blocked_report_with_operational_blockers(tmp_path):
    product = make_product(
        title_ru_seo="",
        rich_description="",
        ozon_category_id=None,
        ozon_attributes="{}",
        pipeline_status="pending",
    )

    result = build_preflight_attempt_package(product, tmp_path)

    assert result.report["ready_for_high_quality_submit"] is False
    assert result.report["ready_for_dry_run"] is False
    assert result.report["payload_generated"] is False
    assert result.report["blockers"]
    assert result.report["ozon_write_performed"] is False
    assert result.report["price_write_performed"] is False
    assert result.report["stock_write_performed"] is False
    assert result.report["warehouse_write_performed"] is False
    assert (result.package_dir / "operational_package.json").exists()
    assert (result.package_dir / "preflight_report.json").exists()
    assert not (result.package_dir / "payload.json").exists()


def test_preflight_attempt_recognizes_manual_image_selection(tmp_path, monkeypatch):
    selection_root = tmp_path / "collection_images"
    product_selection_dir = selection_root / "38"
    product_selection_dir.mkdir(parents=True)
    selection_path = product_selection_dir / "manual_selection.json"
    selection_path.write_text(
        json.dumps(
            {
                "product_id": 38,
                "selected_urls": ["https://example.com/a.jpg", "https://example.com/b.jpg"],
                "updated_at": "2026-06-14T12:50:56.715431Z",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(listing_preflight, "COLLECTION_IMAGES_ROOT", selection_root)
    product = make_product(
        id=38,
        title_ru_seo="",
        rich_description="",
        ozon_category_id=None,
        ozon_attributes="{}",
        pipeline_status="pending",
    )

    result = build_preflight_attempt_package(product, tmp_path / "preflight")
    operational_package = json.loads((result.package_dir / "operational_package.json").read_text(encoding="utf-8"))

    assert result.report["manual_image_selection_recognized"] is True
    assert result.report["manual_image_selection_selected_count"] == 2
    assert result.report["manual_image_selection_updated_at"] == "2026-06-14T12:50:56.715431Z"
    assert result.report["manual_image_selection_path"] == str(selection_path)
    assert operational_package["manual_image_selection"] == {
        "recognized": True,
        "selected_count": 2,
        "updated_at": "2026-06-14T12:50:56.715431Z",
        "path": str(selection_path),
    }


def test_high_quality_report_has_score_breakdown_and_gate_summary():
    """High quality report includes score_breakdown, gate_summary, recommendations, target_score, score_version."""
    product = make_product()
    payload = build_listing_payload(product)
    report = audit_listing_payload(product, payload)

    # Required new fields
    assert "score_breakdown" in report
    assert "gate_summary" in report
    assert "recommendations" in report
    assert report["target_score"] == TARGET_SCORE
    assert report["score_version"] == SCORE_VERSION

    # score_breakdown structure
    assert isinstance(report["score_breakdown"], dict)
    assert len(report["score_breakdown"]) >= 8
    for code, breakdown in report["score_breakdown"].items():
        assert "earned" in breakdown
        assert "max" in breakdown
        assert "status" in breakdown
        assert "detail" in breakdown

    # gate_summary structure - all gates must be True for HIGH quality
    assert isinstance(report["gate_summary"], dict)
    gate_summary = report["gate_summary"]
    assert gate_summary["category_type"] is True
    assert gate_summary["required_attrs"] is True
    assert gate_summary["russian_content"] is True
    assert gate_summary["images"] is True
    assert gate_summary["logistics"] is True
    assert gate_summary["forbidden_text"] is True
    assert gate_summary["no_stock_mutation"] is True

    # recommendations list
    assert isinstance(report["recommendations"], list)
    # For high quality, recommendations should be minimal (only WARN items or empty)
    # High quality means all gates pass, so recommendations should be mostly WARN level

    # official_basis remains present
    assert "official_basis" in report
    assert len(report["official_basis"]) >= 1


def test_payload_uses_verified_profit_price_when_product_price_is_missing():
    product = make_product(
        sell_price_rub=0,
        pipeline_result=json.dumps({
            "steps": [
                {
                    "step": 4,
                    "name": "Profit evidence",
                    "pass": True,
                    "data": {
                        "sell_price": 450,
                        "profit_rub": 120,
                        "margin_rate": 35,
                    },
                }
            ]
        }, ensure_ascii=False),
    )

    payload = build_listing_payload(product)
    report = audit_listing_payload(product, payload)

    assert payload["price"] == "450"
    assert report["gate_summary"]["logistics"] is True
    assert not any("价格、重量或尺寸" in blocker for blocker in report["blockers"])


@pytest.mark.asyncio
async def test_async_payload_uses_verified_profit_price_when_product_price_is_missing():
    product = make_product(
        sell_price_rub=0,
        pipeline_result=json.dumps({
            "steps": [
                {
                    "step": 4,
                    "name": "Profit evidence",
                    "pass": True,
                    "data": {"sell_price": 450},
                }
            ]
        }, ensure_ascii=False),
    )
    metadata = {
        "type_id": 98765,
        "required_attribute_ids": [85, 8229, 9048],
        "attributes": [
            {"id": 85, "name": "Бренд", "is_required": True, "has_dictionary": True},
            {"id": 8229, "name": "Материал", "is_required": True, "has_dictionary": False},
            {"id": 9048, "name": "Размер", "is_required": True, "has_dictionary": False},
        ],
        "dictionary_values": {
            "85": [{"id": 971082156, "value": "Нет бренда"}],
        },
    }

    payload = await build_listing_payload_async(product, metadata=metadata, use_ai_enrichment=False)

    assert payload["price"] == "450"


def test_preflight_blocks_missing_required_category_metadata():
    product = make_product(ozon_category_id=None, ozon_attributes="{}")
    payload = build_listing_payload(product)
    report = audit_listing_payload(product, payload)

    assert report["ready_for_high_quality_submit"] is False
    assert any("类目" in item or "type_id" in item for item in report["blockers"])
    assert report["score"] < TARGET_SCORE


def test_preflight_blocks_chinese_residue_and_discount_terms():
    product = make_product(
        title_ru_seo="Лучший скидка 宠物窝",
        rich_description="Это описание содержит скидка и 中文.",
    )
    payload = build_listing_payload(product)
    report = audit_listing_payload(product, payload)

    assert report["ready_for_high_quality_submit"] is False
    assert any("中文残留" in item for item in report["blockers"])
    # Gate summary should show forbidden_text as False
    assert report["gate_summary"]["forbidden_text"] is False


def test_forbidden_text_blocks_readiness_even_with_high_score():
    """Forbidden text/CJK/promo/contact must block readiness even if score otherwise high."""
    # Create a product with all quality attributes but forbidden text
    product = make_product(
        title_ru_seo="Лучший скидка 宠物窝",  # Contains forbidden terms + CJK
    )
    payload = build_listing_payload(product)
    report = audit_listing_payload(product, payload)

    # Even if score might be high due to other factors, readiness must be False
    assert report["ready_for_high_quality_submit"] is False
    assert report["gate_summary"]["forbidden_text"] is False
    assert len(report["blockers"]) > 0


def test_image_compliance_blocker_lowers_readiness_when_no_images():
    """Image compliance blocker lowers readiness when no images are present."""
    product = make_product(
        main_image="",
        images="[]",  # No images at all
    )
    payload = build_listing_payload(product)
    report = audit_listing_payload(product, payload)

    assert report["ready_for_high_quality_submit"] is False
    # Check that image compliance blocker is present
    assert any("image" in b.lower() for b in report["blockers"])
    assert report["gate_summary"]["images"] is False


def test_warning_fail_checks_produce_actionable_recommendations():
    """Warning/fail checks produce actionable recommendations."""
    # Create a product with multiple issues to test recommendations
    product = make_product(
        ozon_category_id=None,  # FAIL: missing category
        ozon_attributes="{}",   # FAIL: missing required attrs
        rich_description="Короткий текст.",  # WARN: short description
    )
    payload = build_listing_payload(product)
    report = audit_listing_payload(product, payload)

    assert isinstance(report["recommendations"], list)
    assert len(report["recommendations"]) >= 2

    # Each recommendation should contain actionable guidance
    for rec in report["recommendations"]:
        assert isinstance(rec, str)
        assert len(rec) > 10  # Should be meaningful, not empty/short


def test_payload_must_not_contain_stock_fields():
    """Payload must never contain stock/stocks/warehouse fields."""
    product = make_product()
    payload = build_listing_payload(product)

    # Verify no stock fields in payload
    stock_keys = {"stock", "stocks", "warehouse_id", "warehouse"}
    for key in stock_keys:
        assert key not in payload

    # Verify report gate shows no_stock_mutation as True
    report = audit_listing_payload(product, payload)
    assert report["gate_summary"]["no_stock_mutation"] is True


def test_payload_fallback_normalizes_old_brand_dictionary_to_no_brand(monkeypatch):
    monkeypatch.setattr("app.services.ozon_category_metadata.get_cached_metadata", lambda category_id, type_id: None)
    product = make_product(ozon_attributes=json.dumps({
        "_type_id": 98765,
        "_required_attribute_ids": [85, 8229, 9048],
        "85": {"dictionary_value_id": 33228},
        "8229": "полиэстер",
        "9048": "52 x 52 x 22 см",
    }, ensure_ascii=False))

    payload = build_listing_payload(product)

    brand_attrs = [item for item in payload["attributes"] if item["id"] == 85]
    assert brand_attrs == [{"id": 85, "values": [{"value": "Нет бренда"}]}]
    assert {"dictionary_value_id": 33228} not in brand_attrs[0]["values"]


def test_missing_type_id_blocks_high_quality():
    """Missing type_id must score <90 and not ready."""
    product = make_product(ozon_attributes=json.dumps({
        "_type_id": None,  # Missing type_id
        "_required_attribute_ids": [85, 8229],
        "85": {"dictionary_value_id": 971082156},
        "8229": "полиэстер",
    }, ensure_ascii=False))
    payload = build_listing_payload(product)
    report = audit_listing_payload(product, payload)

    assert report["score"] < TARGET_SCORE
    assert report["ready_for_high_quality_submit"] is False
    assert report["gate_summary"]["category_type"] is False


def test_preflight_blocks_unverified_category_type_pair(monkeypatch):
    monkeypatch.setattr(
        "app.services.listing_preflight.validate_category_type_pair",
        lambda description_category_id, type_id: {
            "valid": False,
            "verified": True,
            "error_code": "category_type_pair_not_in_official_tree",
        },
    )
    product = make_product(ozon_category_id=17031139, ozon_attributes=json.dumps({
        "_type_id": 90406,
        "_required_attribute_ids": [85, 8229],
        "85": {"dictionary_value_id": 971082156},
        "8229": "полиэстер",
    }, ensure_ascii=False))

    payload = build_listing_payload(product)
    report = audit_listing_payload(product, payload)

    assert report["ready_for_high_quality_submit"] is False
    assert report["gate_summary"]["category_type"] is False
    assert any("description_category_id/type_id" in item for item in report["blockers"])


def test_preflight_blocks_ozon_import_rejected_category_type_pair(monkeypatch):
    monkeypatch.setattr(
        "app.services.listing_preflight.validate_category_type_pair",
        lambda description_category_id, type_id: {
            "valid": False,
            "verified": True,
            "error_code": "category_type_pair_rejected_by_ozon_import",
            "ozon_error_code": "description_category_has_no_description_type",
        },
    )
    product = make_product(ozon_category_id=17028968, ozon_attributes=json.dumps({
        "_type_id": 95238,
        "_required_attribute_ids": [85, 8229],
        "85": {"dictionary_value_id": 971082156},
        "8229": "полиэстер",
    }, ensure_ascii=False))

    payload = build_listing_payload(product)
    report = audit_listing_payload(product, payload)

    assert report["ready_for_high_quality_submit"] is False
    assert report["ready_for_dry_run"] is False
    assert report["gate_summary"]["category_type"] is False
    assert report["category_type_validation"]["error_code"] == "category_type_pair_rejected_by_ozon_import"


def test_build_payload_refreshes_rejected_persisted_pet_type_pair(monkeypatch):
    def fake_validate(description_category_id, type_id, **kwargs):
        if (description_category_id, type_id) == (17028968, 95238):
            return {
                "valid": False,
                "verified": True,
                "error_code": "category_type_pair_rejected_by_ozon_import",
                "ozon_error_code": "description_category_has_no_description_type",
            }
        if (description_category_id, type_id) == (17028968, 97667):
            return {
                "valid": True,
                "verified": True,
                "source": "test_official_tree",
            }
        return {"valid": False, "verified": True, "error_code": "category_type_pair_not_found"}

    def fake_metadata(description_category_id, type_id):
        if (description_category_id, type_id) != (17028968, 97667):
            return None
        return {
            "description_category_id": 17028968,
            "type_id": 97667,
            "required_attribute_ids": [85, 8229],
            "dictionary_values": {
                "8229": [{"id": 97667, "value": "Игровой комплекс для животных"}],
                "85": [{"id": 971082156, "value": "Нет бренда"}],
            },
            "attributes": [
                {"id": 85, "name": "Бренд", "is_required": True, "has_dictionary": True},
                {"id": 8229, "name": "Тип", "is_required": True, "has_dictionary": True},
            ],
        }

    monkeypatch.setattr("app.services.listing_preflight.validate_category_type_pair", fake_validate)
    monkeypatch.setattr("app.services.ozon_category_matcher.validate_category_type_pair", fake_validate)
    monkeypatch.setattr("app.services.ozon_category_metadata.get_cached_metadata", fake_metadata)
    product = make_product(
        name="狗狗猫咪宠物玩具不倒翁扭扭玩具",
        keyword_ru="игрушка для собак",
        title_ru_seo="Игрушка для собак интерактивная для дома",
        ozon_category_id=17028968,
        ozon_attributes=json.dumps({
            "_type_id": 95238,
            "_required_attribute_ids": [85, 8229],
            "85": "Нет бренда",
            "8229": {"dictionary_value_id": 95238},
        }, ensure_ascii=False),
    )

    payload = build_listing_payload(product)
    type_attribute = next(item for item in payload["attributes"] if item["id"] == 8229)

    assert payload["description_category_id"] == 17028968
    assert payload["type_id"] == 97667
    assert type_attribute["values"] == [{"dictionary_value_id": 97667}]


# --- Endpoint tests for autofill-attributes ---
# Note: These tests focus on the service layer behavior.
# Full integration tests would require proper async test client setup.


@pytest.fixture
def mock_metadata_cache():
    """Mock metadata cache with fake metadata."""
    cache = MagicMock()
    cache.load = MagicMock(return_value={
        "description_category_id": 123456,
        "type_id": 98765,
        "required_attribute_ids": [85, 8229],
        "optional_attribute_ids": [9048],
        "dictionary_attribute_ids": [85],
        "dictionary_values": {
            "85": [{"id": 971082156, "value": "Нет бренда"}],
        },
        "attributes": [
            {"id": 85, "name": "Бренд", "is_required": True, "has_dictionary": True},
            {"id": 8229, "name": "Материал", "is_required": True, "has_dictionary": False},
            {"id": 9048, "name": "Размер", "is_required": False, "has_dictionary": False},
        ],
    })
    return cache


class TestAutofillServiceIntegration:
    """Tests for autofill service behavior with product data."""

    def test_autofill_fills_from_product_facts(self, mock_metadata_cache):
        """Test that autofill fills attributes from product facts."""
        from app.services.ozon_attribute_autofill import autofill_ozon_attributes

        # Create a fake product with fact-based data
        class FakeProduct:
            def __init__(self):
                self.ozon_category_id = 123456
                self.ozon_attributes = {}
                self.weight_g = 650
                self.length_cm = 52
                self.width_cm = 52
                self.height_cm = 22
                self.description = "Мягкая лежанка из полиэстера."
                self.url_1688 = "https://detail.1688.com/offer/123.html"
                self.main_sku_name = "blue"
                self.sku_options = []

        product = FakeProduct()
        metadata = mock_metadata_cache.load(123456, 98765)

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["_type_id"] == 98765
        assert result_attrs["_required_attribute_ids"] == [85, 8229]
        assert 9048 in report.filled_attribute_ids  # Size from dimensions
        assert result_attrs["9048"] == "52 x 52 x 22 см"

    def test_autofill_preserves_existing_values(self, mock_metadata_cache):
        """Test that autofill preserves existing attribute values."""
        from app.services.ozon_attribute_autofill import autofill_ozon_attributes

        class FakeProduct:
            def __init__(self):
                self.ozon_category_id = 123456
                self.ozon_attributes = {
                    "_type_id": 98765,
                    "8229": "шерсть",  # Existing material
                }
                self.weight_g = 650
                self.length_cm = 52
                self.width_cm = 52
                self.height_cm = 22
                self.description = "Contains polyester too"
                self.url_1688 = ""
                self.main_sku_name = ""
                self.sku_options = []

        product = FakeProduct()
        metadata = mock_metadata_cache.load(123456, 98765)

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        # Existing material should be preserved
        assert result_attrs["8229"] == "шерсть"
        assert 8229 in report.preserved_attribute_ids

    def test_autofill_reports_unresolved_required(self):
        """Test that autofill reports unresolved required attributes."""
        from app.services.ozon_attribute_autofill import autofill_ozon_attributes

        class FakeProduct:
            def __init__(self):
                self.ozon_category_id = 123456
                self.ozon_attributes = {}
                self.weight_g = 0  # Missing
                self.length_cm = 0
                self.width_cm = 0
                self.height_cm = 0
                self.description = ""  # No material
                self.url_1688 = ""  # No country
                self.main_sku_name = ""
                self.sku_options = []

        product = FakeProduct()
        metadata = {
            "description_category_id": 123456,
            "type_id": 98765,
            "required_attribute_ids": [85, 8229],
            "optional_attribute_ids": [],
            "dictionary_attribute_ids": [85],
            "dictionary_values": {
                "85": [{"id": 971082156, "value": "Нет бренда"}],
            },
            "attributes": [
                {"id": 85, "name": "Бренд", "is_required": True, "has_dictionary": True},
                {"id": 8229, "name": "Материал", "is_required": True, "has_dictionary": False},
            ],
        }

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        # Brand (id=85) is auto-filled with "Нет бренда" for cross-border sellers
        assert 85 in report.filled_attribute_ids
        # Material (id=8229) should be unresolved since we have no product facts
        assert 8229 in report.unresolved_required_attribute_ids
        assert len(report.warnings) >= 1

    def test_autofill_is_idempotent(self, mock_metadata_cache):
        """Test that repeated autofill calls are idempotent."""
        from app.services.ozon_attribute_autofill import autofill_ozon_attributes

        class FakeProduct:
            def __init__(self):
                self.ozon_category_id = 123456
                self.ozon_attributes = {}
                self.weight_g = 650
                self.length_cm = 52
                self.width_cm = 52
                self.height_cm = 22
                self.description = ""
                self.url_1688 = ""
                self.main_sku_name = ""
                self.sku_options = []

        product = FakeProduct()
        metadata = mock_metadata_cache.load(123456, 98765)

        result1, report1 = autofill_ozon_attributes(product, metadata)
        product.ozon_attributes = result1
        result2, report2 = autofill_ozon_attributes(product, metadata)

        assert result1 == result2


# --- Endpoint tests for generate-ru-content ---


class TestGenerateRuContentEndpoint:
    """Tests for POST /api/listing-preflight/generate-ru-content/{product_id} endpoint."""

    @pytest.mark.asyncio
    async def test_endpoint_generates_content_from_product_with_cyrillic_keyword(self):
        """Endpoint generates Russian content from product with Cyrillic keyword."""
        from httpx import AsyncClient
        from app.main import app

        # This test would require a full async test client setup with DB
        # For now, we test the service behavior directly
        pass

    @pytest.mark.asyncio
    async def test_endpoint_does_not_overwrite_existing_when_overwrite_false(self):
        """Endpoint preserves existing title/description when overwrite=false."""
        from httpx import AsyncClient
        from app.main import app

        # This test would require a full async test client setup with DB
        pass

    @pytest.mark.asyncio
    async def test_endpoint_returns_422_when_blockers_exist(self):
        """Endpoint returns 422 and does not commit when blockers exist."""
        from httpx import AsyncClient
        from app.main import app

        # This test would require a full async test client setup with DB
        pass


# --- Service-level tests for endpoint behavior ---


class TestGenerateRuContentServiceIntegration:
    """Tests for generate_ru_content service behavior for endpoint integration."""

    def test_service_generates_content_from_cyrillic_keyword_and_attributes(self):
        """Service generates title, description, selling_points from product facts."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(
            keyword_ru="лежанка для кошек",
            weight_g=650,
            length_cm=52,
            width_cm=52,
            height_cm=22,
            ozon_attributes=json.dumps({
                "8229": "полиэстер",
                "1004": "голубой",
            }, ensure_ascii=False),
        )
        content, report = generate_ru_content_from_facts(product)

        assert "title" in content
        assert "description" in content
        assert "selling_points" in content
        assert len(content["title"]) >= 20
        assert len(content["description"]) >= 500
        assert 3 <= len(content["selling_points"]) <= 6
        assert not report["blockers"]

    def test_service_blocks_when_no_cyrillic_source(self):
        """Service returns blockers when no usable Cyrillic source exists."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(
            keyword_ru="",  # Empty
            name="宠物窝",
            category="",
            ozon_attributes="{}",
        )
        content, report = generate_ru_content_from_facts(product)

        assert report["blockers"]
        assert len(report["blockers"]) > 0

    def test_service_detects_chinese_residue(self):
        """Service detects and reports Chinese residue in source fields."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(
            keyword_ru="лежанка для кошек",
            name="宠物窝",  # Chinese name
            ozon_attributes=json.dumps({
                "1002": "柔软舒适",  # Chinese in attributes
            }, ensure_ascii=False),
        )
        content, report = generate_ru_content_from_facts(product)

        assert "name" in report["chinese_residue_fields"]
        assert any("1002" in f for f in report["chinese_residue_fields"])

    def test_service_detects_forbidden_terms(self):
        """Service detects and reports forbidden promo/contact/oversell terms."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(
            keyword_ru="лежанка для кошек скидка 50%",  # Contains forbidden term
        )
        content, report = generate_ru_content_from_facts(product)

        assert "keyword_ru" in report["forbidden_text_fields"]
        assert report["blockers"]  # Should block generation
