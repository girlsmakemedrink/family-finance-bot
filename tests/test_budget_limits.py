"""Tests for budget limits feature."""

from decimal import Decimal

import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import (
    BudgetLimit,
    BudgetNotification,
    Category,
    Family,
    User,
)


class TestBudgetLimitModel:
    async def test_create_budget_limit(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        limit = BudgetLimit(
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("10000"),
            created_by_user_id=test_user.id,
        )
        test_session.add(limit)
        await test_session.flush()
        assert limit.id is not None
        assert limit.is_active is True
        assert limit.notify_at_80 is True
        assert limit.notify_at_100 is True

    async def test_create_budget_notification(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        limit = BudgetLimit(
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("10000"),
            created_by_user_id=test_user.id,
        )
        test_session.add(limit)
        await test_session.flush()

        notification = BudgetNotification(
            budget_limit_id=limit.id,
            user_id=test_user.id,
            year_month="2026-05",
            threshold_pct=80,
            spent_amount=Decimal("8000"),
        )
        test_session.add(notification)
        await test_session.flush()
        assert notification.id is not None


from bot.database import crud


class TestBudgetLimitCRUD:
    async def test_create_budget_limit(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        limit = await crud.create_budget_limit(
            test_session,
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("10000"),
            created_by_user_id=test_user.id,
        )
        assert limit.id is not None
        assert limit.monthly_limit == Decimal("10000")
        assert limit.is_active is True

    async def test_get_family_budget_limits(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        await crud.create_budget_limit(
            test_session,
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("5000"),
            created_by_user_id=test_user.id,
        )
        limits = await crud.get_family_budget_limits(test_session, test_family.id)
        assert len(limits) == 1
        assert limits[0].category.name == "Test Category"

    async def test_get_budget_limit_by_id(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        limit = await crud.create_budget_limit(
            test_session,
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("5000"),
            created_by_user_id=test_user.id,
        )
        fetched = await crud.get_budget_limit_by_id(test_session, limit.id)
        assert fetched is not None
        assert fetched.monthly_limit == Decimal("5000")

    async def test_get_budget_limit_by_id_not_found(self, test_session: AsyncSession):
        fetched = await crud.get_budget_limit_by_id(test_session, 99999)
        assert fetched is None

    async def test_get_budget_limit_for_category(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        await crud.create_budget_limit(
            test_session,
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("5000"),
            created_by_user_id=test_user.id,
        )
        limit = await crud.get_budget_limit_for_category(
            test_session, test_family.id, test_category.id
        )
        assert limit is not None
        assert limit.monthly_limit == Decimal("5000")

    async def test_get_budget_limit_for_category_not_found(
        self, test_session: AsyncSession, test_family: Family, test_category: Category
    ):
        limit = await crud.get_budget_limit_for_category(
            test_session, test_family.id, test_category.id
        )
        assert limit is None

    async def test_update_budget_limit(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        limit = await crud.create_budget_limit(
            test_session,
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("5000"),
            created_by_user_id=test_user.id,
        )
        updated = await crud.update_budget_limit(
            test_session, limit.id, monthly_limit=Decimal("8000")
        )
        assert updated.monthly_limit == Decimal("8000")

    async def test_delete_budget_limit(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        limit = await crud.create_budget_limit(
            test_session,
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("5000"),
            created_by_user_id=test_user.id,
        )
        result = await crud.delete_budget_limit(test_session, limit.id)
        assert result is True
        fetched = await crud.get_budget_limit_by_id(test_session, limit.id)
        assert fetched is None

    async def test_delete_budget_limit_not_found(self, test_session: AsyncSession):
        result = await crud.delete_budget_limit(test_session, 99999)
        assert result is False

    async def test_count_family_budget_limits(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        await crud.create_budget_limit(
            test_session,
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("5000"),
            created_by_user_id=test_user.id,
        )
        count = await crud.count_family_budget_limits(test_session, test_family.id)
        assert count == 1

    async def test_get_category_month_total(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        from bot.database.models import Expense, FamilyMember, RoleEnum

        member = FamilyMember(
            user_id=test_user.id, family_id=test_family.id, role=RoleEnum.ADMIN
        )
        test_session.add(member)
        await test_session.flush()

        expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=test_category.id,
            amount=Decimal("3000"),
        )
        test_session.add(expense)
        await test_session.flush()

        total = await crud.get_category_month_total(
            test_session, test_family.id, test_category.id
        )
        assert total == Decimal("3000")

    async def test_get_category_month_total_empty(
        self, test_session: AsyncSession, test_family: Family, test_category: Category
    ):
        total = await crud.get_category_month_total(
            test_session, test_family.id, test_category.id
        )
        assert total == Decimal("0")

    async def test_has_budget_notification_been_sent(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        limit = await crud.create_budget_limit(
            test_session,
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("5000"),
            created_by_user_id=test_user.id,
        )
        sent = await crud.has_budget_notification_been_sent(
            test_session, limit.id, "2026-05", 80
        )
        assert sent is False

    async def test_record_budget_notification(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        limit = await crud.create_budget_limit(
            test_session,
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("5000"),
            created_by_user_id=test_user.id,
        )
        await crud.record_budget_notification(
            test_session,
            limit.id,
            test_user.id,
            "2026-05",
            80,
            Decimal("4000"),
        )
        sent = await crud.has_budget_notification_been_sent(
            test_session, limit.id, "2026-05", 80
        )
        assert sent is True


from unittest.mock import AsyncMock, MagicMock
from bot.database.models import Expense, FamilyMember, RoleEnum


class TestBudgetChecker:
    async def _setup_family_with_limit(
        self, test_session, test_user, test_family, test_category, limit_amount="10000"
    ):
        member = FamilyMember(
            user_id=test_user.id, family_id=test_family.id, role=RoleEnum.ADMIN
        )
        test_session.add(member)
        await test_session.flush()

        limit = await crud.create_budget_limit(
            test_session,
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal(limit_amount),
            created_by_user_id=test_user.id,
        )
        return limit

    async def test_no_notification_below_80(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        from bot.utils.budget_checker import check_budget_after_expense

        await self._setup_family_with_limit(
            test_session, test_user, test_family, test_category
        )

        expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=test_category.id,
            amount=Decimal("5000"),
        )
        test_session.add(expense)
        await test_session.flush()

        bot = AsyncMock()
        await check_budget_after_expense(
            bot, test_session, test_family.id, test_category.id
        )
        bot.send_message.assert_not_called()

    async def test_notification_at_80(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        from bot.utils.budget_checker import check_budget_after_expense

        await self._setup_family_with_limit(
            test_session, test_user, test_family, test_category
        )

        expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=test_category.id,
            amount=Decimal("8500"),
        )
        test_session.add(expense)
        await test_session.flush()

        bot = AsyncMock()
        await check_budget_after_expense(
            bot, test_session, test_family.id, test_category.id
        )
        assert bot.send_message.call_count >= 1
        call_kwargs = bot.send_message.call_args_list[0][1]
        assert "Лимит почти исчерпан" in call_kwargs["text"]

    async def test_notification_at_100(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        from bot.utils.budget_checker import check_budget_after_expense

        await self._setup_family_with_limit(
            test_session, test_user, test_family, test_category
        )

        expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=test_category.id,
            amount=Decimal("10500"),
        )
        test_session.add(expense)
        await test_session.flush()

        bot = AsyncMock()
        await check_budget_after_expense(
            bot, test_session, test_family.id, test_category.id
        )
        assert bot.send_message.call_count >= 1
        call_kwargs = bot.send_message.call_args_list[0][1]
        assert "Лимит превышен" in call_kwargs["text"]

    async def test_no_duplicate_notification(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        from bot.utils.budget_checker import check_budget_after_expense

        await self._setup_family_with_limit(
            test_session, test_user, test_family, test_category
        )

        expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=test_category.id,
            amount=Decimal("8500"),
        )
        test_session.add(expense)
        await test_session.flush()

        bot = AsyncMock()
        await check_budget_after_expense(
            bot, test_session, test_family.id, test_category.id
        )
        first_call_count = bot.send_message.call_count
        assert first_call_count >= 1

        bot.reset_mock()
        await check_budget_after_expense(
            bot, test_session, test_family.id, test_category.id
        )
        bot.send_message.assert_not_called()

    async def test_no_limit_no_notification(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        from bot.utils.budget_checker import check_budget_after_expense

        bot = AsyncMock()
        await check_budget_after_expense(
            bot, test_session, test_family.id, test_category.id
        )
        bot.send_message.assert_not_called()


from bot.utils.constants import MSG_BUDGETS_TITLE


class TestBudgetListText:
    def test_build_budgets_list_text_empty(self):
        from bot.handlers.budgets import _build_budgets_list_text

        text = _build_budgets_list_text([], {}, "Семья")
        assert MSG_BUDGETS_TITLE in text
        assert "Семья" in text

    def test_build_budgets_list_text_with_limits(self):
        from bot.handlers.budgets import _build_budgets_list_text

        limit = MagicMock()
        limit.id = 1
        limit.monthly_limit = Decimal("10000")
        limit.category = MagicMock()
        limit.category.icon = "🛒"
        limit.category.name = "Продукты"
        limit.category.id = 5

        totals = {5: Decimal("8000")}
        text = _build_budgets_list_text([limit], totals, "Семья")
        assert "Продукты" in text
        assert "80%" in text


class TestBudgetListKeyboard:
    def test_keyboard_with_limits(self):
        from bot.handlers.budgets import _build_budgets_list_keyboard

        limit = MagicMock()
        limit.id = 1
        limit.category = MagicMock()
        limit.category.icon = "🛒"
        limit.category.name = "Продукты"

        keyboard = _build_budgets_list_keyboard([limit], family_id=3)
        callbacks = [
            btn.callback_data for row in keyboard.inline_keyboard for btn in row
        ]
        assert "budget_1" in callbacks
        assert "create_budget_3" in callbacks


class TestBudgetDetailText:
    def test_build_detail_text(self):
        from bot.handlers.budgets import _build_budget_detail_text

        limit = MagicMock()
        limit.id = 1
        limit.monthly_limit = Decimal("10000")
        limit.category = MagicMock()
        limit.category.icon = "🛒"
        limit.category.name = "Продукты"
        limit.created_by = MagicMock()
        limit.created_by.name = "Кирилл"
        limit.family = MagicMock()
        limit.family.name = "Семья"

        text = _build_budget_detail_text(limit, Decimal("8000"))
        assert "Продукты" in text
        assert "80%" in text
        assert "Кирилл" in text
