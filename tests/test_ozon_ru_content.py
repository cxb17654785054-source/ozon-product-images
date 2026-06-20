# -*- coding: utf-8 -*-
"""Tests for ozon_ru_content service: Russian content generation from facts."""
import json

import pytest

from app.models.collected_product import CollectedProduct


def make_product(**overrides):
    """Create a test product with defaults."""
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
        "description": "Мягкая лежанка для кошек из полиэстера.",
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
        "title_ru_seo": "",
        "rich_description": "",
        "topic_tags": "",
    }
    data.update(overrides)
    return CollectedProduct(**data)


class TestGenerateRuContentFromFacts:
    """Tests for generate_ru_content_from_facts service function."""

    def test_generates_russian_title_from_keyword_ru(self):
        """Service generates Russian-only title from keyword_ru."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(keyword_ru="лежанка для кошек мягкая")
        content, report = generate_ru_content_from_facts(product)

        assert "title" in content
        assert len(content["title"]) >= 20
        assert len(content["title"]) <= 200
        assert "лежанка" in content["title"].lower()
        assert report["generated_fields"]
        assert not report["blockers"]

    def test_generates_description_from_facts(self):
        """Service generates Russian-only description >= 500 chars from facts."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(
            keyword_ru="лежанка для кошек",
            weight_g=650,
            length_cm=52,
            width_cm=52,
            height_cm=22,
        )
        content, report = generate_ru_content_from_facts(product)

        assert "description" in content
        assert len(content["description"]) >= 500
        # Verify no CJK
        assert not any("一" <= c <= "鿿" for c in content["description"])
        assert not report["blockers"]

    def test_generates_selling_points_from_attributes(self):
        """Service generates 3-6 Russian factual selling points from attributes."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(keyword_ru="лежанка для кошек")
        content, report = generate_ru_content_from_facts(product)

        assert "selling_points" in content
        assert 3 <= len(content["selling_points"]) <= 6
        for point in content["selling_points"]:
            assert isinstance(point, str)
            assert len(point) >= 5  # Minimum length per point
            # No Chinese
            assert not any("一" <= c <= "鿿" for c in point)
        assert not report["blockers"]

    def test_blocks_when_only_chinese_source_exists(self):
        """Service blocks when no usable Cyrillic keyword/title/category."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(
            name="宠物窝",
            keyword_ru="",  # No Russian keyword
            category="",  # No category
            ozon_attributes="{}",  # No attributes with Russian
            title_ru_seo="",
        )
        content, report = generate_ru_content_from_facts(product)

        assert report["blockers"]
        # Check that blockers mention lack of Russian/Cyrillic source data
        assert len(report["blockers"]) > 0
        # Content should be empty or minimal
        assert not content.get("title") or report["blockers"]

    def test_detects_chinese_residue_in_source(self):
        """Service detects and reports Chinese residue in source fields."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(
            keyword_ru="лежанка для кошек",
            ozon_attributes=json.dumps({
                "1001": "для кошек",
                "1002": "柔软舒适",  # Chinese in attribute value
            }, ensure_ascii=False),
        )
        content, report = generate_ru_content_from_facts(product)

        assert "chinese_residue_fields" in report
        assert len(report["chinese_residue_fields"]) > 0

    def test_detects_forbidden_promo_terms(self):
        """Service detects price/discount/contact/oversell terms."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(
            keyword_ru="лежанка для кошек скидка 50%",  # Discount term
        )
        content, report = generate_ru_content_from_facts(product)

        assert "forbidden_text_fields" in report
        assert len(report["forbidden_text_fields"]) > 0

    def test_preserves_russian_text_not_translate_to_chinese(self):
        """Service preserves Russian text, never reverse-translates to Chinese."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(
            keyword_ru="лежанка для кошек",
            title_ru_seo="Существующий русский заголовок",  # Existing Russian title
        )
        content, report = generate_ru_content_from_facts(product)

        # Russian should remain Russian
        assert "title" in content
        assert not any("一" <= c <= "鿿" for c in content["title"])
        # No Chinese characters should appear
        assert "宠物" not in content["title"]
        assert "猫" not in content["description"]

    def test_title_no_cjk_no_price_no_contact_no_oversell(self):
        """Generated title has no CJK, price, contact, or oversell terms."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(keyword_ru="лежанка для кошек")
        content, report = generate_ru_content_from_facts(product)

        title = content["title"]
        # No CJK
        assert not any("一" <= c <= "鿿" for c in title)
        # No price/discount terms
        price_terms = ["скидк", "цена", "руб", "₽", "%", "sale", "discount", "акци"]
        assert not any(term in title.lower() for term in price_terms)
        # No contact terms
        contact_terms = ["телефон", "whatsapp", "telegram", "email", "почта"]
        assert not any(term in title.lower() for term in contact_terms)
        # No oversell terms
        oversell_terms = ["лучший", "топ", "№ 1", "хит", "самый", "гарантирован"]
        assert not any(term in title.lower() for term in oversell_terms)

    def test_description_no_cjk_no_price_no_contact_no_oversell(self):
        """Generated description has no CJK, price, contact, or oversell terms."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(keyword_ru="лежанка для кошек", weight_g=650)
        content, report = generate_ru_content_from_facts(product)

        desc = content["description"]
        # No CJK
        assert not any("一" <= c <= "鿿" for c in desc)
        # No price/discount terms
        price_terms = ["скидк", "цена", "руб", "₽", "%", "sale", "discount", "акци", "распродаж"]
        assert not any(term in desc.lower() for term in price_terms)
        # No contact terms
        contact_terms = ["телефон", "whatsapp", "telegram", "email", "почта"]
        assert not any(term in desc.lower() for term in contact_terms)
        # No oversell terms
        oversell_terms = ["лучший", "топ", "№ 1", "хит", "самый", "гарантирован"]
        assert not any(term in desc.lower() for term in oversell_terms)

    def test_uses_attribute_values_for_content(self):
        """Service uses Russian attribute values from ozon_attributes."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(
            keyword_ru="лежанка для кошек",
            ozon_attributes=json.dumps({
                "8229": "полиэстер",
                "9048": "52 x 52 x 22 см",
                "1004": "голубой",
            }, ensure_ascii=False),
        )
        content, report = generate_ru_content_from_facts(product)

        # Description should include material and size
        desc_lower = content["description"].lower()
        assert "полиэстер" in desc_lower or "52" in desc_lower or "голубой" in desc_lower

    def test_report_includes_warnings_for_marginal_cases(self):
        """Report includes warnings when content is marginal but not blocked."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(
            keyword_ru="лежанка",  # Short keyword
            ozon_attributes="{}",
        )
        content, report = generate_ru_content_from_facts(product)

        # Should have warnings about short keyword or limited attributes
        assert "warnings" in report


class TestRuContentReportStructure:
    """Tests for report structure and content."""

    def test_report_has_required_fields(self):
        """Report includes all required fields."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(keyword_ru="лежанка для кошек")
        content, report = generate_ru_content_from_facts(product)

        assert "blockers" in report
        assert "warnings" in report
        assert "generated_fields" in report
        assert "chinese_residue_fields" in report
        assert "forbidden_text_fields" in report
        assert isinstance(report["blockers"], list)
        assert isinstance(report["warnings"], list)
        assert isinstance(report["generated_fields"], list)
        assert isinstance(report["chinese_residue_fields"], list)
        assert isinstance(report["forbidden_text_fields"], list)

    def test_generated_fields_lists_what_was_created(self):
        """Report lists which fields were generated."""
        from app.services.ozon_ru_content import generate_ru_content_from_facts

        product = make_product(
            keyword_ru="лежанка для кошек",
            title_ru_seo="",  # Empty, will be generated
            rich_description="",  # Empty, will be generated
            topic_tags="",  # Empty, will be generated
        )
        content, report = generate_ru_content_from_facts(product)

        assert "title" in report["generated_fields"]
        assert "description" in report["generated_fields"]
        assert "selling_points" in report["generated_fields"]
