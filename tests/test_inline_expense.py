"""Tests for inline expense handler — encoding, result building, and handler logic."""

from decimal import Decimal
from unittest.mock import MagicMock

from bot.handlers.inline_expense import (
    _decode_result_id,
    _encode_result_id,
    _find_category_id,
    build_inline_results,
)
from bot.utils.text_parser import ParsedTransaction


def _make_category(id_: int, name: str, icon: str = "📦") -> MagicMock:
    cat = MagicMock()
    cat.id = id_
    cat.name = name
    cat.icon = icon
    return cat


def _make_family(id_: int, name: str = "Семья") -> MagicMock:
    fam = MagicMock()
    fam.id = id_
    fam.name = name
    return fam


class TestResultIdEncoding:
    def test_roundtrip_expense(self):
        encoded = _encode_result_id(7, 3, Decimal("500"), "кофе", False)
        decoded = _decode_result_id(encoded)
        assert decoded is not None
        assert decoded["family_id"] == 7
        assert decoded["category_id"] == 3
        assert decoded["amount"] == Decimal("500")
        assert decoded["description"] == "кофе"
        assert decoded["is_income"] is False

    def test_roundtrip_income(self):
        encoded = _encode_result_id(1, 2, Decimal("50000"), "зарплата", True)
        decoded = _decode_result_id(encoded)
        assert decoded is not None
        assert decoded["family_id"] == 1
        assert decoded["category_id"] == 2
        assert decoded["amount"] == Decimal("50000")
        assert decoded["description"] == "зарплата"
        assert decoded["is_income"] is True

    def test_roundtrip_empty_description(self):
        encoded = _encode_result_id(5, 10, Decimal("200"), "", False)
        decoded = _decode_result_id(encoded)
        assert decoded is not None
        assert decoded["description"] == ""

    def test_encoded_length_within_limit(self):
        long_desc = "очень длинное описание расхода превышающее лимит"
        encoded = _encode_result_id(1, 1, Decimal("100"), long_desc, False)
        assert len(encoded) <= 64

    def test_decode_invalid_json_returns_none(self):
        assert _decode_result_id("not-valid-json") is None

    def test_decode_empty_string_returns_none(self):
        assert _decode_result_id("") is None

    def test_decode_missing_keys_returns_none(self):
        assert _decode_result_id('{"f":1}') is None

    def test_decode_bad_amount_returns_none(self):
        assert _decode_result_id('{"f":1,"c":2,"a":"bad","d":"","i":false}') is None

    def test_description_truncated_to_20_chars(self):
        desc = "а" * 30
        encoded = _encode_result_id(1, 1, Decimal("100"), desc, False)
        decoded = _decode_result_id(encoded)
        assert decoded is not None
        assert len(decoded["description"]) <= 20


class TestFindCategoryId:
    def test_matches_expense_keyword(self):
        parsed = ParsedTransaction(amount=Decimal("100"), description="кофе", is_income=False)
        categories = [
            _make_category(1, "Продукты"),
            _make_category(2, "Транспорт"),
        ]
        result = _find_category_id(parsed, categories)
        assert result == 1

    def test_matches_income_keyword(self):
        parsed = ParsedTransaction(
            amount=Decimal("50000"), description="зарплата", is_income=True
        )
        categories = [
            _make_category(10, "Зарплата"),
            _make_category(11, "Премия"),
        ]
        result = _find_category_id(parsed, categories)
        assert result == 10

    def test_no_match_returns_none(self):
        parsed = ParsedTransaction(
            amount=Decimal("500"), description="что-то странное", is_income=False
        )
        categories = [_make_category(1, "Продукты"), _make_category(2, "Транспорт")]
        result = _find_category_id(parsed, categories)
        assert result is None

    def test_empty_description_returns_none(self):
        parsed = ParsedTransaction(amount=Decimal("500"), description="", is_income=False)
        categories = [_make_category(1, "Продукты")]
        result = _find_category_id(parsed, categories)
        assert result is None


class TestBuildInlineResults:
    def test_expense_with_auto_detected_category_returns_one_result(self):
        parsed = ParsedTransaction(amount=Decimal("500"), description="кофе", is_income=False)
        families = [_make_family(1)]
        categories = [
            _make_category(3, "Продукты", "🛒"),
            _make_category(4, "Транспорт", "🚗"),
        ]
        results = build_inline_results(parsed, families, categories, category_id=3)
        assert len(results) == 1

    def test_expense_without_category_match_returns_one_per_category(self):
        parsed = ParsedTransaction(
            amount=Decimal("999"), description="непонятное", is_income=False
        )
        families = [_make_family(1)]
        categories = [
            _make_category(3, "Продукты", "🛒"),
            _make_category(4, "Транспорт", "🚗"),
            _make_category(5, "Здоровье", "💊"),
        ]
        results = build_inline_results(parsed, families, categories, category_id=None)
        assert len(results) == 3

    def test_multiple_families_returns_empty(self):
        parsed = ParsedTransaction(amount=Decimal("100"), description="кофе", is_income=False)
        families = [_make_family(1), _make_family(2)]
        categories = [_make_category(3, "Продукты")]
        results = build_inline_results(parsed, families, categories, category_id=3)
        assert results == []

    def test_zero_families_returns_empty(self):
        parsed = ParsedTransaction(amount=Decimal("100"), description="кофе", is_income=False)
        results = build_inline_results(parsed, [], [], category_id=None)
        assert results == []

    def test_income_with_category_returns_one_result(self):
        parsed = ParsedTransaction(
            amount=Decimal("50000"), description="зарплата", is_income=True
        )
        families = [_make_family(2)]
        categories = [_make_category(10, "Зарплата", "💰")]
        results = build_inline_results(parsed, families, categories, category_id=10)
        assert len(results) == 1

    def test_result_id_is_decodable(self):
        parsed = ParsedTransaction(amount=Decimal("300"), description="такси", is_income=False)
        families = [_make_family(7)]
        categories = [_make_category(2, "Транспорт", "🚗")]
        results = build_inline_results(parsed, families, categories, category_id=2)
        assert len(results) == 1
        decoded = _decode_result_id(results[0].id)
        assert decoded is not None
        assert decoded["family_id"] == 7
        assert decoded["category_id"] == 2
        assert decoded["amount"] == Decimal("300")

    def test_result_title_contains_amount(self):
        parsed = ParsedTransaction(amount=Decimal("500"), description="кофе", is_income=False)
        families = [_make_family(1)]
        categories = [_make_category(1, "Продукты", "🛒")]
        results = build_inline_results(parsed, families, categories, category_id=1)
        assert len(results) == 1
        assert "500" in results[0].title

    def test_income_result_title_format(self):
        parsed = ParsedTransaction(
            amount=Decimal("10000"), description="бонус", is_income=True
        )
        families = [_make_family(1)]
        categories = [_make_category(5, "Премия", "🏆")]
        results = build_inline_results(parsed, families, categories, category_id=5)
        assert len(results) == 1
        assert "Доход" in results[0].title

    def test_no_description_uses_no_desc_template(self):
        parsed = ParsedTransaction(amount=Decimal("200"), description="", is_income=False)
        families = [_make_family(1)]
        categories = [_make_category(1, "Прочее", "📦")]
        results = build_inline_results(parsed, families, categories, category_id=1)
        assert len(results) == 1
        assert "—" not in results[0].title
