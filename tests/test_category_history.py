"""Tests for history-based category resolution."""

from decimal import Decimal
from unittest.mock import MagicMock

from bot.database import crud
from bot.database.models import Category, CategoryTypeEnum, Expense, Income
from bot.utils.text_parser import ParsedTransaction, resolve_category_id


class TestGetCategoryIdFromHistory:
    async def test_returns_category_from_past_expense(
        self, test_session, test_user, test_family, test_category
    ):
        expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=test_category.id,
            amount=Decimal("500"),
            description="кофе",
        )
        test_session.add(expense)
        await test_session.flush()

        result = await crud.get_category_id_from_history(
            test_session, test_user.id, test_family.id, "кофе"
        )
        assert result == test_category.id

    async def test_case_insensitive_match_ascii(
        self, test_session, test_user, test_family, test_category
    ):
        # SQLite LOWER() only handles ASCII; PostgreSQL handles Cyrillic.
        # Test with ASCII to verify the LOWER() logic works.
        expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=test_category.id,
            amount=Decimal("50"),
            description="Netflix",
        )
        test_session.add(expense)
        await test_session.flush()

        result = await crud.get_category_id_from_history(
            test_session, test_user.id, test_family.id, "netflix"
        )
        assert result == test_category.id

    async def test_returns_most_recent_category(
        self, test_session, test_user, test_family
    ):
        cat_old = Category(
            name="Старая", icon="📦", is_default=True,
            category_type=CategoryTypeEnum.EXPENSE,
        )
        cat_new = Category(
            name="Новая", icon="📦", is_default=True,
            category_type=CategoryTypeEnum.EXPENSE,
        )
        test_session.add_all([cat_old, cat_new])
        await test_session.flush()

        from datetime import datetime, timedelta

        old_expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=cat_old.id,
            amount=Decimal("100"),
            description="такси",
            date=datetime.utcnow() - timedelta(days=10),
        )
        new_expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=cat_new.id,
            amount=Decimal("200"),
            description="такси",
            date=datetime.utcnow(),
        )
        test_session.add_all([old_expense, new_expense])
        await test_session.flush()

        result = await crud.get_category_id_from_history(
            test_session, test_user.id, test_family.id, "такси"
        )
        assert result == cat_new.id

    async def test_no_history_returns_none(
        self, test_session, test_user, test_family
    ):
        result = await crud.get_category_id_from_history(
            test_session, test_user.id, test_family.id, "нет такого"
        )
        assert result is None

    async def test_empty_description_returns_none(
        self, test_session, test_user, test_family
    ):
        result = await crud.get_category_id_from_history(
            test_session, test_user.id, test_family.id, ""
        )
        assert result is None

    async def test_different_family_not_matched(
        self, test_session, test_user, test_family, test_category
    ):
        from bot.database.models import Family

        other_family = Family(name="Other", invite_code="OTHER123")
        test_session.add(other_family)
        await test_session.flush()

        expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=test_category.id,
            amount=Decimal("500"),
            description="кофе",
        )
        test_session.add(expense)
        await test_session.flush()

        result = await crud.get_category_id_from_history(
            test_session, test_user.id, other_family.id, "кофе"
        )
        assert result is None

    async def test_income_history_lookup(
        self, test_session, test_user, test_family
    ):
        cat = Category(
            name="Зарплата", icon="💰", is_default=True,
            category_type=CategoryTypeEnum.INCOME,
        )
        test_session.add(cat)
        await test_session.flush()

        income = Income(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=cat.id,
            amount=Decimal("50000"),
            description="зп",
        )
        test_session.add(income)
        await test_session.flush()

        result = await crud.get_category_id_from_history(
            test_session, test_user.id, test_family.id, "зп", is_income=True
        )
        assert result == cat.id


class TestResolveCategoryId:
    async def test_history_takes_priority_over_keywords(
        self, test_session, test_user, test_family
    ):
        cat_custom = Category(
            name="Мои напитки", icon="☕", is_default=False,
            category_type=CategoryTypeEnum.EXPENSE,
            family_id=test_family.id,
        )
        cat_food = Category(
            name="Продукты", icon="🛒", is_default=True,
            category_type=CategoryTypeEnum.EXPENSE,
        )
        test_session.add_all([cat_custom, cat_food])
        await test_session.flush()

        expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=cat_custom.id,
            amount=Decimal("300"),
            description="кофе",
        )
        test_session.add(expense)
        await test_session.flush()

        parsed = ParsedTransaction(
            amount=Decimal("500"), description="кофе", is_income=False
        )
        categories = [cat_custom, cat_food]

        result = await resolve_category_id(
            test_session, test_user.id, test_family.id, parsed, categories
        )
        assert result == cat_custom.id

    async def test_falls_back_to_keywords_when_no_history(
        self, test_session, test_user, test_family
    ):
        cat_transport = Category(
            name="Транспорт", icon="🚗", is_default=True,
            category_type=CategoryTypeEnum.EXPENSE,
        )
        test_session.add(cat_transport)
        await test_session.flush()

        parsed = ParsedTransaction(
            amount=Decimal("350"), description="такси", is_income=False
        )
        categories = [cat_transport]

        result = await resolve_category_id(
            test_session, test_user.id, test_family.id, parsed, categories
        )
        assert result == cat_transport.id

    async def test_returns_none_when_no_match(
        self, test_session, test_user, test_family
    ):
        cat = Category(
            name="Прочее", icon="📦", is_default=True,
            category_type=CategoryTypeEnum.EXPENSE,
        )
        test_session.add(cat)
        await test_session.flush()

        parsed = ParsedTransaction(
            amount=Decimal("100"), description="что-то непонятное", is_income=False
        )
        result = await resolve_category_id(
            test_session, test_user.id, test_family.id, parsed, [cat]
        )
        assert result is None

    async def test_deleted_category_falls_back_to_keywords(
        self, test_session, test_user, test_family
    ):
        cat_deleted = Category(
            name="Удалённая", icon="❌", is_default=False,
            category_type=CategoryTypeEnum.EXPENSE,
            family_id=test_family.id,
        )
        cat_food = Category(
            name="Продукты", icon="🛒", is_default=True,
            category_type=CategoryTypeEnum.EXPENSE,
        )
        test_session.add_all([cat_deleted, cat_food])
        await test_session.flush()

        expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=cat_deleted.id,
            amount=Decimal("300"),
            description="кофе",
        )
        test_session.add(expense)
        await test_session.flush()

        parsed = ParsedTransaction(
            amount=Decimal("500"), description="кофе", is_income=False
        )
        # cat_deleted is NOT in the valid categories list (simulating deletion)
        result = await resolve_category_id(
            test_session, test_user.id, test_family.id, parsed, [cat_food]
        )
        assert result == cat_food.id

    async def test_empty_description_falls_back_to_keywords(
        self, test_session, test_user, test_family
    ):
        cat = Category(
            name="Продукты", icon="🛒", is_default=True,
            category_type=CategoryTypeEnum.EXPENSE,
        )
        test_session.add(cat)
        await test_session.flush()

        parsed = ParsedTransaction(
            amount=Decimal("500"), description="", is_income=False
        )
        result = await resolve_category_id(
            test_session, test_user.id, test_family.id, parsed, [cat]
        )
        assert result is None
