"""Unit tests for free-text expense parser (pure logic, no DB)."""

from decimal import Decimal

from bot.utils.text_parser import parse_transaction_text, ParsedTransaction


class TestParseTransactionText:
    def test_amount_first_then_description(self):
        result = parse_transaction_text("500 кофе")
        assert result == ParsedTransaction(
            amount=Decimal("500"), description="кофе", is_income=False
        )

    def test_description_first_then_amount(self):
        result = parse_transaction_text("такси 350")
        assert result == ParsedTransaction(
            amount=Decimal("350"), description="такси", is_income=False
        )

    def test_multiword_description_with_currency_suffix(self):
        result = parse_transaction_text("обед в столовой 280р")
        assert result == ParsedTransaction(
            amount=Decimal("280"), description="обед в столовой", is_income=False
        )

    def test_amount_first_multiword_description(self):
        result = parse_transaction_text("1200 продукты пятёрочка")
        assert result == ParsedTransaction(
            amount=Decimal("1200"), description="продукты пятёрочка", is_income=False
        )

    def test_income_with_plus_prefix(self):
        result = parse_transaction_text("+50000 зарплата")
        assert result == ParsedTransaction(
            amount=Decimal("50000"), description="зарплата", is_income=True
        )

    def test_ruble_sign_suffix(self):
        result = parse_transaction_text("300₽ метро")
        assert result.amount == Decimal("300")

    def test_rub_suffix(self):
        result = parse_transaction_text("300руб метро")
        assert result.amount == Decimal("300")

    def test_dollar_suffix(self):
        result = parse_transaction_text("50$ lunch")
        assert result.amount == Decimal("50")

    def test_euro_suffix(self):
        result = parse_transaction_text("25€ кофе")
        assert result.amount == Decimal("25")

    def test_space_thousands_separator(self):
        result = parse_transaction_text("1 200 продукты")
        assert result.amount == Decimal("1200")
        assert result.description == "продукты"

    def test_large_space_separated(self):
        result = parse_transaction_text("50 000 аренда")
        assert result.amount == Decimal("50000")

    def test_decimal_with_dot(self):
        result = parse_transaction_text("199.99 подписка")
        assert result.amount == Decimal("199.99")

    def test_decimal_with_comma(self):
        result = parse_transaction_text("199,50 подписка")
        assert result.amount == Decimal("199.50")

    def test_no_number_returns_none(self):
        assert parse_transaction_text("просто текст без цифр") is None

    def test_empty_string_returns_none(self):
        assert parse_transaction_text("") is None

    def test_whitespace_only_returns_none(self):
        assert parse_transaction_text("   ") is None

    def test_zero_amount_returns_none(self):
        assert parse_transaction_text("0 кофе") is None

    def test_negative_amount_returns_none(self):
        assert parse_transaction_text("-500 кофе") is None

    def test_amount_exceeds_max_returns_none(self):
        assert parse_transaction_text("9999999999 кофе") is None

    def test_only_number_no_description(self):
        result = parse_transaction_text("500")
        assert result.amount == Decimal("500")
        assert result.description == ""

    def test_income_only_number(self):
        result = parse_transaction_text("+1000")
        assert result.amount == Decimal("1000")
        assert result.is_income is True

    def test_strips_whitespace(self):
        result = parse_transaction_text("  500 кофе  ")
        assert result.amount == Decimal("500")
        assert result.description == "кофе"


class TestParseEdgeCases:
    """Edge cases for amount/description extraction."""

    def test_amount_in_middle_of_text(self):
        result = parse_transaction_text("такси 350 до аэропорта")
        assert result.amount == Decimal("350")
        assert result.description == "такси до аэропорта"

    def test_description_with_number_in_name(self):
        result = parse_transaction_text("100000 iPhone 15 Pro")
        assert result.amount == Decimal("100000")
        assert "15" in result.description

    def test_amount_with_dot_suffix_р(self):
        result = parse_transaction_text("500р. кофе")
        assert result.amount == Decimal("500")
        assert result.description == "кофе"

    def test_emoji_in_description(self):
        result = parse_transaction_text("500 🍕 пицца")
        assert result.amount == Decimal("500")
        assert "пицца" in result.description

    def test_multiple_spaces_collapsed(self):
        result = parse_transaction_text("500   кофе   с   молоком")
        assert result.amount == Decimal("500")
        assert result.description == "кофе с молоком"

    def test_boundary_max_amount(self):
        result = parse_transaction_text("999999999.99 тест")
        assert result.amount == Decimal("999999999.99")

    def test_just_over_max_amount_returns_none(self):
        assert parse_transaction_text("1000000000 тест") is None

    def test_very_small_amount(self):
        result = parse_transaction_text("0.01 мелочь")
        assert result.amount == Decimal("0.01")

    def test_income_plus_no_space(self):
        result = parse_transaction_text("+5000зп")
        assert result.amount == Decimal("5000")
        assert result.is_income is True

    def test_just_plus_returns_none(self):
        assert parse_transaction_text("+") is None

    def test_tab_and_newline_treated_as_space(self):
        result = parse_transaction_text("500\tкофе")
        assert result.amount == Decimal("500")

    def test_comma_decimal_with_currency(self):
        result = parse_transaction_text("1500,50₽ продукты")
        assert result.amount == Decimal("1500.50")

    def test_three_digit_thousands_with_decimal(self):
        result = parse_transaction_text("1 500,50 аренда")
        assert result.amount == Decimal("1500.50")

    def test_cyrillic_р_as_currency(self):
        result = parse_transaction_text("250р метро")
        assert result.amount == Decimal("250")


class TestMatchCategory:
    from bot.utils.text_parser import match_category_by_keywords
    from bot.utils.constants import CATEGORY_KEYWORDS, INCOME_CATEGORY_KEYWORDS

    def test_match_food_category(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("кофе в старбаксе", CATEGORY_KEYWORDS)
        assert result == "Продукты"

    def test_match_transport_category(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("такси до работы", CATEGORY_KEYWORDS)
        assert result == "Транспорт"

    def test_match_health_category(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("аптека лекарства", CATEGORY_KEYWORDS)
        assert result == "Здоровье"

    def test_no_match_returns_none(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("что-то непонятное", CATEGORY_KEYWORDS)
        assert result is None

    def test_case_insensitive(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("ТАКСИ домой", CATEGORY_KEYWORDS)
        assert result == "Транспорт"

    def test_match_income_category(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import INCOME_CATEGORY_KEYWORDS

        result = match_category_by_keywords("зарплата за май", INCOME_CATEGORY_KEYWORDS)
        assert result == "Зарплата"

    def test_multiword_keyword_match(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("яндекс го до дома", CATEGORY_KEYWORDS)
        assert result == "Транспорт"

    def test_keyword_as_substring_matches(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("кофеварка новая", CATEGORY_KEYWORDS)
        assert result == "Продукты"

    def test_first_matching_category_wins(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("кофе в баре", CATEGORY_KEYWORDS)
        assert result == "Продукты"

    def test_empty_description_returns_none(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        assert match_category_by_keywords("", CATEGORY_KEYWORDS) is None

    def test_match_entertainment_category(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("билет в кино", CATEGORY_KEYWORDS)
        assert result == "Развлечения"

    def test_match_clothing_category(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("новые кроссовки", CATEGORY_KEYWORDS)
        assert result == "Одежда"

    def test_income_cashback_keyword(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import INCOME_CATEGORY_KEYWORDS

        result = match_category_by_keywords("кэшбэк за покупки", INCOME_CATEGORY_KEYWORDS)
        assert result == "Кэшбэк"

    def test_income_bonus_keyword(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import INCOME_CATEGORY_KEYWORDS

        result = match_category_by_keywords("годовая премия", INCOME_CATEGORY_KEYWORDS)
        assert result == "Премия"

    def test_keyword_with_yo_letter(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("пятёрочка", CATEGORY_KEYWORDS)
        assert result == "Продукты"

    def test_keyword_without_yo_letter(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("пятерочка", CATEGORY_KEYWORDS)
        assert result == "Продукты"
