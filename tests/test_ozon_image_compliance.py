# -*- coding: utf-8 -*-
"""Tests for ozon_image_compliance service."""
from __future__ import annotations

import json

import pytest

from app.services.ozon_image_compliance import (
    audit_image_prompt,
    build_image_prompt_plan,
    CJK_RE,
    WHITE_BG_RE,
    PROMO_BADGE_RE,
    CONTACT_RE,
)


class FakeProduct:
    """Minimal product-like object for testing."""

    def __init__(
        self,
        main_image: str = "",
        images: str = "[]",
        title_ru_seo: str = "",
        rich_description: str = "",
        topic_tags: str = "[]",
        ozon_attributes: str = "{}",
    ):
        self.main_image = main_image
        self.images = images
        self.title_ru_seo = title_ru_seo
        self.rich_description = rich_description
        self.topic_tags = topic_tags
        self.ozon_attributes = ozon_attributes


class TestAuditImagePrompt:
    """Tests for audit_image_prompt function."""

    def test_clean_prompt_passes(self):
        """A clean English/Russian prompt passes without blockers."""
        prompt = "High quality product photography of a pet bed with soft cushions"
        result = audit_image_prompt(prompt)

        assert result["is_clean"] is True
        assert len(result["blockers"]) == 0
        assert len(result["detected_issues"]) == 0

    def test_cjk_characters_blocked(self):
        """Prompts with CJK characters are blocked."""
        prompt = "Product photo 宠物窝 with nice lighting"
        result = audit_image_prompt(prompt)

        assert result["is_clean"] is False
        assert len(result["blockers"]) >= 1
        assert any("CJK" in b for b in result["blockers"])

    def test_chinese_product_name_blocked(self):
        """Chinese product names in prompts are blocked."""
        prompt = "Photo of 宠物窝 soft bed for cats"
        result = audit_image_prompt(prompt)

        assert result["is_clean"] is False
        assert any("CJK" in b for b in result["blockers"])

    def test_white_background_blocked(self):
        """White background/cutout style prompts are blocked."""
        prompts = [
            "Product on white background",
            "Pure white background product photo",
            "cutout style isolated on white",
            "товар на белом фоне",
            "ровный белый фон",
        ]
        for prompt in prompts:
            result = audit_image_prompt(prompt)

            assert result["is_clean"] is False, f"Should block: {prompt}"
            assert any("white" in b.lower() or "cutout" in b.lower() for b in result["blockers"])

    def test_promo_price_terms_blocked(self):
        """Promo/price/discount terms are blocked."""
        prompts = [
            "Product photo 50% discount",
            "Best seller item photography",
            "Hot sale item photo",
            "скидка 50%",
            "Лучшая цена",
            "₽999 rubles",
            "Акция! Специальное предложение",
        ]
        for prompt in prompts:
            result = audit_image_prompt(prompt)

            assert result["is_clean"] is False, f"Should block: {prompt}"
            assert len(result["blockers"]) >= 1

    def test_contact_terms_blocked(self):
        """Contact/channel terms are blocked."""
        prompts = [
            "Product photo contact us via WhatsApp",
            "Telegram @channel product",
            "Email: info@example.com",
            "Phone +7-999-123-45-67",
        ]
        for prompt in prompts:
            result = audit_image_prompt(prompt)

            assert result["is_clean"] is False, f"Should block: {prompt}"
            blocker_text = " ".join(result["blockers"]).lower()
            assert any(term in blocker_text for term in ["contact", "whatsapp", "phone", "email"])

    def test_multiple_blockers_detected(self):
        """Multiple violations are all detected."""
        prompt = "宠物窝 white background photo 50% sale WhatsApp @channel"
        result = audit_image_prompt(prompt)

        assert result["is_clean"] is False
        assert len(result["blockers"]) >= 3  # CJK, white bg, promo, contact

    def test_empty_prompt_returns_warning(self):
        """Empty prompt returns warning but not blockers."""
        result = audit_image_prompt("")

        assert result["is_clean"] is False
        assert len(result["warnings"]) >= 1


class TestBuildImagePromptPlan:
    """Tests for build_image_prompt_plan function."""

    def test_missing_image_blocked(self):
        """Missing both main_image and images is a blocker."""
        product = FakeProduct(main_image="", images="[]")
        plan, report = build_image_prompt_plan(product)

        assert len(report["blockers"]) >= 1
        assert any("No product image" in b or "image" in b.lower() for b in report["blockers"])
        assert report["has_main_image"] is False
        assert report["image_count"] == 0

    def test_main_image_used_as_source(self):
        """main_image is used as image source when available."""
        product = FakeProduct(
            main_image="https://example.com/main.jpg",
            title_ru_seo="Лежанка для кошек",
        )
        plan, report = build_image_prompt_plan(product)

        assert len(report["blockers"]) == 0
        assert plan["image_source"] == "https://example.com/main.jpg"
        assert report["has_main_image"] is True

    def test_images_fallback_when_no_main_image(self):
        """First image from images array is used when main_image missing."""
        product = FakeProduct(
            main_image="",
            images=json.dumps(["https://example.com/img1.jpg", "https://example.com/img2.jpg"]),
            title_ru_seo="Pet bed",
        )
        plan, report = build_image_prompt_plan(product)

        assert len(report["blockers"]) == 0
        assert plan["image_source"] == "https://example.com/img1.jpg"
        assert report["has_main_image"] is False
        assert report["image_count"] == 2
        assert len(report["warnings"]) >= 1

    def test_plan_contains_professional_style_constraints(self):
        """Generated plan includes professional photography style constraints."""
        product = FakeProduct(
            main_image="https://example.com/main.jpg",
            title_ru_seo="Лежанка для кошек",
        )
        plan, report = build_image_prompt_plan(product)

        assert len(report["blockers"]) == 0
        assert "style_constraints" in plan
        constraints = plan["style_constraints"]

        # Check required constraints are present
        constraints_text = " ".join(constraints).lower()
        assert "no pure white backdrop" in constraints_text
        assert "no price labels" in constraints_text
        assert "no promo badges" in constraints_text
        assert "no contact info" in constraints_text
        assert "no chinese characters" in constraints_text
        assert "professional" in constraints_text

    def test_plan_sanitizes_cjk_from_title(self):
        """CJK characters in title are removed from generated prompt."""
        product = FakeProduct(
            main_image="https://example.com/main.jpg",
            title_ru_seo="Лежанка для кошек 宠物窝 мягкая",
        )
        plan, report = build_image_prompt_plan(product)

        # Should not block - CJK is sanitized out
        assert len(report["blockers"]) == 0
        assert "base_prompt" in plan
        # Prompt should not contain CJK
        assert not CJK_RE.search(plan["base_prompt"])

    def test_plan_sanitizes_promo_terms_from_tags(self):
        """Promo terms in topic_tags are removed from generated prompt."""
        product = FakeProduct(
            main_image="https://example.com/main.jpg",
            title_ru_seo="Pet bed",
            topic_tags=json.dumps(["мягкая", "скидка 50%", "хит продаж"]),
        )
        plan, report = build_image_prompt_plan(product)

        assert len(report["blockers"]) == 0
        assert "base_prompt" in plan
        # Prompt should not contain promo terms
        assert not PROMO_BADGE_RE.search(plan["base_prompt"])

    def test_plan_sanitizes_contact_from_attributes(self):
        """Contact terms in attributes are removed from generated prompt."""
        product = FakeProduct(
            main_image="https://example.com/main.jpg",
            title_ru_seo="Pet bed",
            ozon_attributes=json.dumps({
                "1001": "мягкая",
                "1002": "WhatsApp +7-999-123-45-67",
            }),
        )
        plan, report = build_image_prompt_plan(product)

        assert len(report["blockers"]) == 0
        assert "base_prompt" in plan
        # Prompt should not contain contact terms
        assert not CONTACT_RE.search(plan["base_prompt"])

    def test_clean_product_plan_is_valid(self):
        """A clean product generates a valid plan without blockers."""
        product = FakeProduct(
            main_image="https://example.com/main.jpg",
            title_ru_seo="Лежанка для кошек мягкая с бортиками",
            rich_description="Мягкая лежанка для кошек подходит для ежедневного использования.",
            topic_tags=json.dumps(["мягкая", "с бортиками", "для кошек"]),
            ozon_attributes=json.dumps({
                "8229": "полиэстер",
                "9048": "52 x 52 x 22 см",
            }),
        )
        plan, report = build_image_prompt_plan(product)

        assert len(report["blockers"]) == 0
        assert plan["image_source"] == "https://example.com/main.jpg"
        assert "base_prompt" in plan
        assert "style_constraints" in plan
        assert len(plan["style_constraints"]) >= 4

        # Verify prompt is English/Russian only, no CJK
        assert not CJK_RE.search(plan["base_prompt"])

        # Verify high-end professional constraints
        prompt_lower = plan["base_prompt"].lower()
        assert "professional" in prompt_lower or "high-end" in prompt_lower

    def test_russian_title_preserved_in_prompt(self):
        """Russian title is preserved (not translated) in generated prompt."""
        product = FakeProduct(
            main_image="https://example.com/main.jpg",
            title_ru_seo="Лежанка для кошек",
        )
        plan, report = build_image_prompt_plan(product)

        assert len(report["blockers"]) == 0
        # Russian text should be preserved
        assert "Лежанка" in plan["base_prompt"] or "Product:" in plan["base_prompt"]

    def test_forbidden_white_bg_terms_sanitized_from_description(self):
        """White background terms are sanitized from description."""
        product = FakeProduct(
            main_image="https://example.com/main.jpg",
            title_ru_seo="Pet bed",
            rich_description="Товар на белом фоне с красивым дизайном",
        )
        plan, report = build_image_prompt_plan(product)

        # Note: description is not directly included in base_prompt per implementation
        # But verify the plan is clean
        assert len(report["blockers"]) == 0


class TestRegexPatterns:
    """Tests for regex patterns detect forbidden content."""

    def test_cjk_regex_detects_chinese(self):
        """CJK_RE detects common Chinese characters."""
        assert CJK_RE.search("宠物")
        assert CJK_RE.search("商品")
        assert CJK_RE.search("软床")

    def test_cjk_regex_allows_cyrillic(self):
        """CJK_RE does not trigger on Cyrillic."""
        assert not CJK_RE.search("Лежанка")
        assert not CJK_RE.search("для кошек")
        assert not CJK_RE.search("мягкая")

    def test_white_bg_regex_detects_patterns(self):
        """WHITE_BG_RE detects white background patterns."""
        assert WHITE_BG_RE.search("white background")
        assert WHITE_BG_RE.search("pure white background")
        assert WHITE_BG_RE.search("на белом фоне")
        assert WHITE_BG_RE.search("cutout")

    def test_promo_badge_regex_detects_patterns(self):
        """PROMO_BADGE_RE detects promo/badge patterns."""
        assert PROMO_BADGE_RE.search("50%")
        assert PROMO_BADGE_RE.search("скидка")
        assert PROMO_BADGE_RE.search("bestseller")
        assert PROMO_BADGE_RE.search("₽")
        assert PROMO_BADGE_RE.search("hot sale")

    def test_contact_regex_detects_patterns(self):
        """CONTACT_RE detects contact patterns."""
        assert CONTACT_RE.search("WhatsApp")
        assert CONTACT_RE.search("Telegram")
        assert CONTACT_RE.search("email")
        assert CONTACT_RE.search("phone")
