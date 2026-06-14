"""Tests for keyword-type matching validation in pipeline_validator.py"""
import pytest

from app.services.pipeline_validator import validate_keyword_type_match, KEYWORD_TYPE_MAPPING


class TestValidateKeywordTypeMatch:
    """Test keyword-type matching validation"""

    def test_toy_keyword_matches_toy_type(self):
        """Keywords with toy-related words should match toy type"""
        is_valid, reason = validate_keyword_type_match(
            "игрушка для кошек",
            "Игрушка для животных"
        )
        assert is_valid is True
        assert reason == ""

    def test_toy_keyword_matches_toy_type_with_mouse(self):
        """Keywords with 'мышка' should match toy type"""
        is_valid, reason = validate_keyword_type_match(
            "игрушка мышка для кошек",
            "Игрушка для животных"
        )
        assert is_valid is True
        assert reason == ""

    def test_pee_pad_keyword_fails_toy_type(self):
        """Keywords with 'пеленки' should NOT match toy type"""
        is_valid, reason = validate_keyword_type_match(
            "пеленки для животных",
            "Игрушка для животных"
        )
        assert is_valid is False
        assert "пеленки" in reason
        assert "Игрушка для животных" in reason

    def test_pee_pad_keyword_fails_toy_type_variant(self):
        """Keywords with 'пелёнки' (variant spelling) should NOT match toy type"""
        is_valid, reason = validate_keyword_type_match(
            "пелёнки для животных",
            "Игрушка для животных"
        )
        assert is_valid is False
        assert "пелёнки" in reason

    def test_food_keyword_fails_toy_type(self):
        """Keywords with 'корм' should NOT match toy type"""
        is_valid, reason = validate_keyword_type_match(
            "корм для кошек",
            "Игрушка для животных"
        )
        assert is_valid is False
        assert "корм" in reason

    def test_no_type_info_skips_validation(self):
        """If type_name is None, validation should pass"""
        is_valid, reason = validate_keyword_type_match(
            "пеленки для животных",
            None
        )
        assert is_valid is True
        assert reason == ""

    def test_unknown_type_skips_validation(self):
        """If type_name is not in mapping, validation should pass"""
        is_valid, reason = validate_keyword_type_match(
            "некоторые关键词",
            "Неизвестный тип"
        )
        assert is_valid is True
        assert reason == ""

    def test_empty_keyword_fails(self):
        """Empty keyword should fail validation"""
        is_valid, reason = validate_keyword_type_match(
            "",
            "Игрушка для животных"
        )
        assert is_valid is False
        assert "空" in reason

    def test_keyword_without_required_words_fails(self):
        """Keywords without required words should fail"""
        is_valid, reason = validate_keyword_type_match(
            "товар хорошего качества",
            "Игрушка для животных"
        )
        assert is_valid is False
        assert "不包含" in reason or "核心词" in reason

    def test_pee_pad_keyword_matches_pee_pad_type(self):
        """Keywords with 'пеленки' should match pee pad type"""
        is_valid, reason = validate_keyword_type_match(
            "пеленки для животных",
            "Пеленки для животных"
        )
        assert is_valid is True
        assert reason == ""

    def test_toy_keyword_fails_pee_pad_type(self):
        """Keywords with 'игрушка' should NOT match pee pad type"""
        is_valid, reason = validate_keyword_type_match(
            "игрушка для кошек",
            "Пеленки для животных"
        )
        assert is_valid is False
        assert "игрушка" in reason

    def test_case_insensitive_matching(self):
        """Validation should be case-insensitive"""
        is_valid, reason = validate_keyword_type_match(
            "ИГРУШКА ДЛЯ КОШЕК",
            "Игрушка для животных"
        )
        assert is_valid is True

        is_valid, reason = validate_keyword_type_match(
            "ПЕЛЕНКИ ДЛЯ ЖИВОТНЫХ",
            "Игрушка для животных"
        )
        assert is_valid is False


class TestKeywordTypeMapping:
    """Test the KEYWORD_TYPE_MAPPING configuration"""

    def test_toy_type_has_required_words(self):
        """Toy type should have required words list"""
        assert "Игрушка для животных" in KEYWORD_TYPE_MAPPING
        assert "required_words" in KEYWORD_TYPE_MAPPING["Игрушка для животных"]
        assert "игрушка" in KEYWORD_TYPE_MAPPING["Игрушка для животных"]["required_words"]

    def test_toy_type_has_forbidden_words(self):
        """Toy type should have forbidden words list"""
        assert "forbidden_words" in KEYWORD_TYPE_MAPPING["Игрушка для животных"]
        assert "пеленки" in KEYWORD_TYPE_MAPPING["Игрушка для животных"]["forbidden_words"]
        assert "корм" in KEYWORD_TYPE_MAPPING["Игрушка для животных"]["forbidden_words"]

    def test_pee_pad_type_exists(self):
        """Pee pad type should exist in mapping"""
        assert "Пеленки для животных" in KEYWORD_TYPE_MAPPING

    def test_forbidden_words_include_bowl_and_feeder(self):
        """Toy type should forbid bowls and feeders to avoid confusion"""
        toy_forbidden = KEYWORD_TYPE_MAPPING["Игрушка для животных"]["forbidden_words"]
        assert "миска" in toy_forbidden
        assert "кормушка" in toy_forbidden
        assert "поилка" in toy_forbidden
