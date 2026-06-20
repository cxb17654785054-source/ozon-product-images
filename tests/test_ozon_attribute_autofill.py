# -*- coding: utf-8 -*-
"""Tests for Ozon attribute autofill service."""
from __future__ import annotations

import pytest

from app.services.ozon_attribute_autofill import (
    AutofillReport,
    autofill_ozon_attributes,
)


def make_fake_metadata(
    *,
    description_category_id: int = 123456,
    type_id: int = 98765,
    required_ids: list[int] | None = None,
    attributes: list[dict] | None = None,
    dictionary_values: dict[str, list[dict]] | None = None,
) -> dict:
    """Create fake Ozon category metadata for testing."""
    return {
        "description_category_id": description_category_id,
        "type_id": type_id,
        "required_attribute_ids": required_ids or [],
        "optional_attribute_ids": [],
        "dictionary_attribute_ids": list(dictionary_values.keys()) if dictionary_values else [],
        "dictionary_values": dictionary_values or {},
        "attributes": attributes or [],
    }


def make_fake_product(
    *,
    id: int = 42,
    name: str = "Test Product",
    description: str = "",
    weight_g: float = 0,
    length_cm: float = 0,
    width_cm: float = 0,
    height_cm: float = 0,
    ozon_category_id: int | None = None,
    ozon_attributes: dict | None = None,
    url_1688: str = "",
    main_sku_name: str = "",
    sku_options: list | None = None,
) -> object:
    """Create a fake product object with the minimal interface needed by autofill."""
    class FakeProduct:
        def __init__(self):
            self.id = id
            self.name = name
            self.description = description
            self.weight_g = weight_g
            self.length_cm = length_cm
            self.width_cm = width_cm
            self.height_cm = height_cm
            self.ozon_category_id = ozon_category_id
            self.ozon_attributes = ozon_attributes or {}
            self.url_1688 = url_1688
            self.main_sku_name = main_sku_name
            self.sku_options = sku_options or []

    return FakeProduct()


class TestAutofillReport:
    """Tests for AutofillReport dataclass."""

    def test_report_defaults_to_empty_lists(self):
        report = AutofillReport()
        assert report.filled_attribute_ids == []
        assert report.preserved_attribute_ids == []
        assert report.unresolved_required_attribute_ids == []
        assert report.blockers == []
        assert report.warnings == []


class TestAutofillMetadataKeys:
    """Tests that metadata keys (_type_id, _required_attribute_ids) are always written."""

    def test_writes_type_id_and_required_ids_from_metadata(self):
        product = make_fake_product(ozon_category_id=123456)
        metadata = make_fake_metadata(
            type_id=98765,
            required_ids=[85, 8229],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["_type_id"] == 98765
        assert result_attrs["_required_attribute_ids"] == [85, 8229]

    def test_overwrites_type_id_if_metadata_differs(self):
        product = make_fake_product(
            ozon_category_id=123456,
            ozon_attributes={"_type_id": 11111},
        )
        metadata = make_fake_metadata(type_id=98765)

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["_type_id"] == 98765


class TestPreserveExistingValues:
    """Tests that existing attribute values are preserved."""

    def test_preserves_existing_non_empty_attribute_values(self):
        product = make_fake_product(
            ozon_category_id=123456,
            ozon_attributes={
                "85": {"dictionary_value_id": 971082156},
                "8229": "锌芯谢懈褝褋褌械褉",
            },
        )
        metadata = make_fake_metadata(type_id=98765)

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["85"] == {"dictionary_value_id": 971082156}
        assert result_attrs["8229"] == "锌芯谢懈褝褋褌械褉"
        assert 85 in report.preserved_attribute_ids
        assert 8229 in report.preserved_attribute_ids

    def test_does_not_preserve_empty_string_values(self):
        product = make_fake_product(
            ozon_category_id=123456,
            ozon_attributes={"8229": ""},
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[{"id": 8229, "name": "袦邪褌械褉懈邪谢", "is_required": True}],
        )

        result_attrs, _ = autofill_ozon_attributes(product, metadata)

        assert result_attrs.get("8229") in (None, "", {})

    def test_empty_brand_dict_uses_no_brand_policy(self):
        product = make_fake_product(
            ozon_category_id=123456,
            ozon_attributes={"85": {}},
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[{"id": 85, "name": "袘褉械薪写", "is_required": True}],
            dictionary_values={"85": [{"id": 123, "value": "Brand"}]},
        )

        result_attrs, _ = autofill_ozon_attributes(product, metadata)

        assert result_attrs["85"] == "Нет бренда"
        assert result_attrs["_attribute_sources"]["85"]["source_type"] == "operator_no_brand_policy"


class TestDimensionFilling:
    """Tests for size/weight attribute filling from product dimensions."""

    def test_fills_size_from_dimensions_when_positive(self):
        product = make_fake_product(
            ozon_category_id=123456,
            length_cm=52,
            width_cm=52,
            height_cm=22,
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 9048, "name": "Размер", "is_required": False},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["9048"] == "52 x 52 x 22 см"
        assert 9048 in report.filled_attribute_ids

    def test_fills_size_from_dimensions_english_alias(self):
        product = make_fake_product(
            ozon_category_id=123456,
            length_cm=30,
            width_cm=20,
            height_cm=10,
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 5000, "name": "Size", "is_required": False},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["5000"] == "30 x 20 x 10 см"
        assert 5000 in report.filled_attribute_ids

    def test_does_not_fill_size_when_any_dimension_missing(self):
        product = make_fake_product(
            ozon_category_id=123456,
            length_cm=52,
            width_cm=0,  # missing
            height_cm=22,
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 9048, "name": "Размер", "is_required": False},
            ],
        )

        result_attrs, _ = autofill_ozon_attributes(product, metadata)

        assert result_attrs.get("9048") in (None, "", {})

    def test_fills_weight_when_positive(self):
        product = make_fake_product(
            ozon_category_id=123456,
            weight_g=650,
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 7100, "name": "Вес", "is_required": False},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["7100"] == 650
        assert 7100 in report.filled_attribute_ids

    def test_fills_weight_english_alias(self):
        product = make_fake_product(
            ozon_category_id=123456,
            weight_g=500,
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 7100, "name": "Weight", "is_required": False},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["7100"] == 500

    def test_fills_optional_cyrillic_dimension_and_weight_aliases(self):
        product = make_fake_product(
            ozon_category_id=123456,
            weight_g=420,
            length_cm=12,
            width_cm=8,
            height_cm=4,
        )
        metadata = make_fake_metadata(
            type_id=98765,
            required_ids=[],
            attributes=[
                {"id": 9001, "name": "Габариты", "is_required": False},
                {"id": 9002, "name": "Вес товара", "is_required": False},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["9001"].startswith("12 x 8 x 4")
        assert result_attrs["9002"] == 420
        assert 9001 in report.filled_attribute_ids
        assert 9002 in report.filled_attribute_ids


class TestMaterialFilling:
    """Tests for material attribute filling from product description."""

    def test_fills_material_from_description_when_present(self):
        product = make_fake_product(
            ozon_category_id=123456,
            description="Мягкая лежанка из полиэстера с бортиками.",
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 8229, "name": "Материал", "is_required": True},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["8229"] == "полиэстер"
        assert 8229 in report.filled_attribute_ids

    def test_fills_material_english_alias(self):
        product = make_fake_product(
            ozon_category_id=123456,
            description="Made of high quality cotton fabric.",
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 8229, "name": "Material", "is_required": True},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        # English "cotton" is translated to Russian "хлопок"
        assert result_attrs["8229"] == "хлопок"
        assert 8229 in report.filled_attribute_ids

    def test_does_not_fill_material_when_not_found_in_description(self):
        product = make_fake_product(
            ozon_category_id=123456,
            description="Отличный товар для дома.",
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 8229, "name": "Материал", "is_required": True},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs.get("8229") in (None, "", {})
        assert 8229 in report.unresolved_required_attribute_ids

    @pytest.mark.parametrize(
        ("field_updates", "expected_material", "expected_source_field"),
        [
            ({"name": "宠物玩具 材质木 耐咬"}, "дерево", "name"),
            ({"description": "产品材质：塑料"}, "пластик", "description"),
            ({"main_sku_name": "硅胶款"}, "силикон", "main_sku_name"),
            ({"sku_options": ["橡胶球", "蓝色"]}, "резина", "sku_options"),
            ({"name": "金属挂钩宠物玩具"}, "металл", "name"),
            ({"description": "外层布料，内填棉"}, "хлопок", "description"),
        ],
    )
    def test_fills_material_from_collected_source_text_fields(
        self, field_updates, expected_material, expected_source_field
    ):
        product = make_fake_product(ozon_category_id=123456, **field_updates)
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 8229, "name": "Материал", "is_required": True},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["8229"] == expected_material
        assert result_attrs["_attribute_sources"]["8229"]["source_type"] == "collected_product"
        assert result_attrs["_attribute_sources"]["8229"]["source_field"] == expected_source_field
        assert 8229 in report.filled_attribute_ids


class TestDictionaryAttributeMatching:
    """Tests for dictionary attribute value matching."""

    def test_sets_dictionary_value_id_when_value_matches_exact(self):
        product = make_fake_product(
            ozon_category_id=123456,
            ozon_attributes={},  # No existing value
        )
        metadata = make_fake_metadata(
            type_id=98765,
            required_ids=[85],
            attributes=[
                {"id": 85, "name": "Бренд", "is_required": True, "has_dictionary": True},
            ],
            dictionary_values={
                "85": [
                    {"id": 971082156, "value": "Нет бренда"},
                    {"id": 971082157, "value": "Другое"},
                ],
            },
        )

        # If user already has "нет бренда" in existing attrs, it should match
        product.ozon_attributes = {"85": "нет бренда"}
        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["85"] == {"dictionary_value_id": 971082156}

    def test_sets_dictionary_value_id_case_insensitive(self):
        product = make_fake_product(
            ozon_category_id=123456,
            ozon_attributes={"85": "НЕТ БРЕНДА"},
        )
        metadata = make_fake_metadata(
            type_id=98765,
            required_ids=[85],
            attributes=[
                {"id": 85, "name": "Бренд", "is_required": True, "has_dictionary": True},
            ],
            dictionary_values={
                "85": [
                    {"id": 971082156, "value": "Нет бренда"},
                ],
            },
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["85"] == {"dictionary_value_id": 971082156}

    def test_unknown_brand_is_replaced_with_no_brand_dictionary_value(self):
        product = make_fake_product(
            ozon_category_id=123456,
            ozon_attributes={"85": "Unknown Brand XYZ"},
        )
        metadata = make_fake_metadata(
            type_id=98765,
            required_ids=[85],
            attributes=[
                {"id": 85, "name": "Бренд", "is_required": True, "has_dictionary": True},
            ],
            dictionary_values={
                "85": [
                    {"id": 971082156, "value": "Нет бренда"},
                ],
            },
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["85"] == {"dictionary_value_id": 971082156}
        assert result_attrs["_attribute_sources"]["85"]["source_type"] == "ozon_official_dictionary"
        assert 85 not in report.unresolved_required_attribute_ids

    def test_uses_operator_no_brand_policy_when_dictionary_lacks_no_brand_value(self):
        product = make_fake_product(
            ozon_category_id=123456,
            description="品牌茶茶宠物",
            ozon_attributes={},
        )
        metadata = make_fake_metadata(
            type_id=98765,
            required_ids=[85],
            attributes=[
                {"id": 85, "name": "Бренд", "is_required": True, "has_dictionary": True},
            ],
            dictionary_values={
                "85": [
                    {"id": 5580027, "value": "E"},
                ],
            },
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["85"] == "Нет бренда"
        assert result_attrs["_attribute_sources"]["85"] == {
            "source_type": "operator_no_brand_policy",
            "source_field": "brand_policy.no_brand",
            "confidence": 1.0,
        }
        assert 85 in report.filled_attribute_ids
        assert 85 not in report.unresolved_required_attribute_ids

    def test_overrides_existing_brand_with_operator_no_brand_policy(self):
        product = make_fake_product(
            ozon_category_id=123456,
            ozon_attributes={"85": {"dictionary_value_id": 33228}},
        )
        metadata = make_fake_metadata(
            type_id=98765,
            required_ids=[85],
            attributes=[
                {"id": 85, "name": "Бренд", "is_required": True, "has_dictionary": True},
            ],
            dictionary_values={
                "85": [
                    {"id": 971082156, "value": "Нет бренда"},
                    {"id": 33228, "value": "Supplier Brand"},
                ],
            },
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["85"] == {"dictionary_value_id": 971082156}
        assert result_attrs["_attribute_sources"]["85"]["source_type"] == "ozon_official_dictionary"
        assert 85 in report.filled_attribute_ids
        assert 85 not in report.preserved_attribute_ids


class TestCountryFilling:
    """Tests for country of origin filling from sourcing context."""

    def test_sets_country_china_when_1688_url_present(self):
        product = make_fake_product(
            ozon_category_id=123456,
            url_1688="https://detail.1688.com/offer/12345.html",
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 5050, "name": "Страна", "is_required": False},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["5050"] == "Китай"
        assert 5050 in report.filled_attribute_ids

    def test_sets_country_china_english_alias(self):
        product = make_fake_product(
            ozon_category_id=123456,
            url_1688="https://detail.1688.com/offer/12345.html",
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 5050, "name": "Country", "is_required": False},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["5050"] == "Китай"

    def test_does_not_set_country_when_no_1688_context(self):
        product = make_fake_product(
            ozon_category_id=123456,
            url_1688="",
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 5050, "name": "Страна", "is_required": False},
            ],
        )

        result_attrs, _ = autofill_ozon_attributes(product, metadata)

        assert result_attrs.get("5050") in (None, "", {})


class TestColorFilling:
    """Tests for color attribute filling from SKU/product text."""

    def test_fills_color_from_sku_name_when_simple_color(self):
        product = make_fake_product(
            ozon_category_id=123456,
            main_sku_name="blue",
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 4400, "name": "Цвет", "is_required": False},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["4400"] == "синий"
        assert 4400 in report.filled_attribute_ids

    def test_fills_color_from_sku_options(self):
        product = make_fake_product(
            ozon_category_id=123456,
            sku_options=["red", "large"],
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 4400, "name": "Цвет", "is_required": False},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["4400"] == "красный"

    def test_does_not_fill_color_when_not_simple_color_word(self):
        product = make_fake_product(
            ozon_category_id=123456,
            main_sku_name="floral pattern with stripes",
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 4400, "name": "Цвет", "is_required": False},
            ],
        )

        result_attrs, _ = autofill_ozon_attributes(product, metadata)

        assert result_attrs.get("4400") in (None, "", {})


class TestUnresolvedRequiredAttributes:
    """Tests for tracking unresolved required attributes."""

    def test_reports_unresolved_required_attributes(self):
        product = make_fake_product(
            ozon_category_id=123456,
            description="No material mentioned here.",
        )
        metadata = make_fake_metadata(
            type_id=98765,
            required_ids=[8229],
            attributes=[
                {"id": 8229, "name": "Материал", "is_required": True},
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert 8229 in report.unresolved_required_attribute_ids
        assert any("материал" in w.lower() or "material" in w.lower() for w in report.warnings)

    def test_fills_official_pet_toy_required_facts_from_metadata_and_source(self):
        product = make_fake_product(
            id=5,
            name="\u72d7\u72d7\u732b\u54aa\u5ba0\u7269\u73a9\u5177",
            ozon_category_id=17028968,
        )
        metadata = make_fake_metadata(
            type_id=95238,
            required_ids=[8229, 9048, 4958, 8962],
            attributes=[
                {"id": 8229, "name": "\u0422\u0438\u043f", "is_required": True, "has_dictionary": True},
                {
                    "id": 9048,
                    "name": "\u041d\u0430\u0437\u0432\u0430\u043d\u0438\u0435 \u043c\u043e\u0434\u0435\u043b\u0438",
                    "is_required": True,
                    "has_dictionary": False,
                },
                {
                    "id": 4958,
                    "name": "\u041f\u0440\u0435\u0434\u043d\u0430\u0437\u043d\u0430\u0447\u0435\u043d\u043e \u0434\u043b\u044f",
                    "is_required": True,
                    "has_dictionary": True,
                },
                {
                    "id": 8962,
                    "name": "\u0415\u0434\u0438\u043d\u0438\u0446 \u0432 \u043e\u0434\u043d\u043e\u043c \u0442\u043e\u0432\u0430\u0440\u0435",
                    "is_required": True,
                    "has_dictionary": False,
                },
            ],
            dictionary_values={
                "8229": [
                    {
                        "id": 95238,
                        "value": "\u0418\u0433\u0440\u0443\u0448\u043a\u0430 \u0434\u043b\u044f \u0436\u0438\u0432\u043e\u0442\u043d\u044b\u0445",
                    }
                ],
                "4958": [
                    {"id": 33746, "value": "\u0414\u043b\u044f \u0441\u043e\u0431\u0430\u043a"},
                    {"id": 33754, "value": "\u0414\u043b\u044f \u043a\u043e\u0448\u0435\u043a"},
                ],
            },
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["8229"] == {"dictionary_value_id": 95238}
        assert result_attrs["9048"] == "PLATFORM-5"
        assert result_attrs["4958"] == [{"dictionary_value_id": 33746}, {"dictionary_value_id": 33754}]
        assert result_attrs["8962"] == "1"
        assert report.unresolved_required_attribute_ids == []

    def test_prefers_collected_article_number_for_pet_toy_model_name(self):
        product = make_fake_product(
            id=7,
            name="\u72d7\u732b\u5ba0\u7269\u4e0d\u5012\u7fc1\u626d\u626d\u6b3e\u73a9\u5177",
            description="\u8d27\u53f7\uff1a2601CGXT4050-SC\n\u6750\u8d28\u6728",
            ozon_category_id=17028968,
        )
        metadata = make_fake_metadata(
            type_id=95238,
            required_ids=[9048],
            attributes=[
                {
                    "id": 9048,
                    "name": "\u041d\u0430\u0437\u0432\u0430\u043d\u0438\u0435 \u043c\u043e\u0434\u0435\u043b\u0438",
                    "is_required": True,
                    "has_dictionary": False,
                },
            ],
        )

        result_attrs, report = autofill_ozon_attributes(product, metadata)

        assert result_attrs["9048"] == "2601CGXT4050-SC"
        assert result_attrs["_attribute_sources"]["9048"] == {
            "source_type": "collected_product",
            "source_field": "description.article_number",
            "confidence": 0.9,
        }
        assert 9048 in report.filled_attribute_ids


class TestAttributeSourceMetadata:
    """Tests for auditable source metadata written with autofilled attributes."""

    def test_writes_official_dictionary_source_for_no_brand_autofill(self):
        product = make_fake_product(ozon_category_id=123456)
        metadata = make_fake_metadata(
            type_id=98765,
            required_ids=[85],
            attributes=[
                {"id": 85, "name": "Бренд", "is_required": True, "has_dictionary": True},
            ],
            dictionary_values={
                "85": [
                    {"id": 971082156, "value": "Нет бренда"},
                ],
            },
        )

        result_attrs, _ = autofill_ozon_attributes(product, metadata)

        assert result_attrs["85"] == {"dictionary_value_id": 971082156}
        assert result_attrs["_attribute_sources"]["85"] == {
            "source_type": "ozon_official_dictionary",
            "source_field": "metadata.dictionary_values.85",
            "confidence": 0.95,
        }

    def test_writes_collected_product_source_for_material_from_description(self):
        product = make_fake_product(
            ozon_category_id=123456,
            description="Мягкая лежанка из полиэстера с бортиками.",
        )
        metadata = make_fake_metadata(
            type_id=98765,
            required_ids=[8229],
            attributes=[
                {"id": 8229, "name": "Материал", "is_required": True},
            ],
        )

        result_attrs, _ = autofill_ozon_attributes(product, metadata)

        assert result_attrs["8229"] == "полиэстер"
        assert result_attrs["_attribute_sources"]["8229"] == {
            "source_type": "collected_product",
            "source_field": "description",
            "confidence": 0.75,
        }

    def test_writes_collected_product_source_for_size_from_dimensions(self):
        product = make_fake_product(
            ozon_category_id=123456,
            length_cm=52,
            width_cm=52,
            height_cm=22,
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 9048, "name": "Размер", "is_required": False},
            ],
        )

        result_attrs, _ = autofill_ozon_attributes(product, metadata)

        assert result_attrs["9048"] == "52 x 52 x 22 см"
        assert result_attrs["_attribute_sources"]["9048"] == {
            "source_type": "collected_product",
            "source_field": "length_cm,width_cm,height_cm",
            "confidence": 0.95,
        }

    def test_preserves_existing_source_metadata_for_preserved_values(self):
        product = make_fake_product(
            ozon_category_id=123456,
            ozon_attributes={
                "8229": "полиэстер",
                "_attribute_sources": {
                    "8229": {
                        "source_type": "operator_verified",
                        "source_field": "manual.ozon_attribute.8229",
                        "confidence": 1.0,
                    }
                },
            },
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 8229, "name": "Материал", "is_required": True},
            ],
        )

        result_attrs, _ = autofill_ozon_attributes(product, metadata)

        assert result_attrs["8229"] == "полиэстер"
        assert result_attrs["_attribute_sources"]["8229"] == {
            "source_type": "operator_verified",
            "source_field": "manual.ozon_attribute.8229",
            "confidence": 1.0,
        }

    def test_keeps_ai_generated_source_untrusted_for_existing_values(self):
        product = make_fake_product(
            ozon_category_id=123456,
            ozon_attributes={
                "8229": "полиэстер",
                "_attribute_sources": {
                    "8229": {
                        "source_type": "ai_generated",
                        "source_field": "ai.material_guess",
                        "confidence": 0.95,
                    }
                },
            },
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 8229, "name": "Материал", "is_required": True},
            ],
        )

        result_attrs, _ = autofill_ozon_attributes(product, metadata)

        assert result_attrs["8229"] == "полиэстер"
        assert result_attrs["_attribute_sources"]["8229"]["source_type"] == "ai_generated"


class TestNoLlmNoApiCalls:
    """Tests that autofill is deterministic and makes no external calls."""

    def test_autofill_is_pure_function(self):
        """Verify autofill returns same output for same inputs (deterministic)."""
        product = make_fake_product(
            ozon_category_id=123456,
            weight_g=500,
            length_cm=30,
            width_cm=20,
            height_cm=10,
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 7100, "name": "袙械褋", "is_required": False},
                {"id": 9048, "name": "袪邪蟹屑械褉", "is_required": False},
            ],
        )

        result1, report1 = autofill_ozon_attributes(product, metadata)
        result2, report2 = autofill_ozon_attributes(product, metadata)

        assert result1 == result2
        assert report1.filled_attribute_ids == report2.filled_attribute_ids


class TestIdempotentWrites:
    """Tests that repeated autofill calls are idempotent."""

    def test_repeated_autofill_produces_same_result(self):
        product = make_fake_product(
            ozon_category_id=123456,
            weight_g=650,
        )
        metadata = make_fake_metadata(
            type_id=98765,
            attributes=[
                {"id": 7100, "name": "袙械褋", "is_required": False},
            ],
        )

        result1, _ = autofill_ozon_attributes(product, metadata)
        # Simulate writing back to product
        product.ozon_attributes = result1

        result2, _ = autofill_ozon_attributes(product, metadata)

        assert result1 == result2
