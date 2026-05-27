"""Tests for recurring transactions feature."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database import crud
from bot.database.models import (
    Category,
    CategoryTypeEnum,
    Family,
    RecurringTransaction,
    User,
)


class TestRecurringTransactionModel:
    async def test_create_recurring_expense(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        rt = RecurringTransaction(
            family_id=test_family.id,
            created_by_user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("1500"),
            description="Netflix",
            day_of_month=15,
            next_run_date=date(2026, 6, 15),
        )
        test_session.add(rt)
        await test_session.flush()

        assert rt.id is not None
        assert rt.amount == Decimal("1500")
        assert rt.is_active is True
        assert rt.last_run_date is None
        assert rt.transaction_type == CategoryTypeEnum.EXPENSE

    async def test_create_recurring_income(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        rt = RecurringTransaction(
            family_id=test_family.id,
            created_by_user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.INCOME,
            amount=Decimal("150000"),
            description="Зарплата",
            day_of_month=1,
            next_run_date=date(2026, 6, 1),
        )
        test_session.add(rt)
        await test_session.flush()

        assert rt.id is not None
        assert rt.transaction_type == CategoryTypeEnum.INCOME


class TestRecurringCRUD:
    async def test_create_recurring_transaction(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("1500"),
            description="Netflix",
            day_of_month=15,
        )
        assert rt.id is not None
        assert rt.amount == Decimal("1500")
        assert rt.next_run_date is not None
        assert rt.next_run_date.day == 15
        assert rt.is_active is True

    async def test_get_recurring_transactions(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("500"),
            description="Spotify",
            day_of_month=1,
        )
        await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.INCOME,
            amount=Decimal("100000"),
            description="Зарплата",
            day_of_month=5,
        )
        items = await crud.get_recurring_transactions(test_session, test_family.id)
        assert len(items) == 2

    async def test_get_recurring_transaction_by_id(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("2000"),
            description="Gym",
            day_of_month=10,
        )
        fetched = await crud.get_recurring_transaction(test_session, rt.id)
        assert fetched is not None
        assert fetched.description == "Gym"

    async def test_update_recurring_transaction(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("1000"),
            description="Old",
            day_of_month=20,
        )
        updated = await crud.update_recurring_transaction(
            test_session,
            rt.id,
            amount=Decimal("2000"),
            description="New",
        )
        assert updated.amount == Decimal("2000")
        assert updated.description == "New"

    async def test_delete_recurring_transaction(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("500"),
            description="Delete me",
            day_of_month=3,
        )
        result = await crud.delete_recurring_transaction(test_session, rt.id)
        assert result is True
        fetched = await crud.get_recurring_transaction(test_session, rt.id)
        assert fetched is None

    async def test_toggle_recurring_transaction(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("700"),
            description="Toggle me",
            day_of_month=8,
        )
        assert rt.is_active is True
        toggled = await crud.toggle_recurring_transaction(test_session, rt.id)
        assert toggled.is_active is False
        toggled2 = await crud.toggle_recurring_transaction(test_session, rt.id)
        assert toggled2.is_active is True

    async def test_get_due_recurring_transactions(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        today = date.today()
        yesterday = today - timedelta(days=1)
        tomorrow = today + timedelta(days=1)

        rt1 = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("100"),
            description="Due today",
            day_of_month=today.day if today.day <= 28 else 1,
        )
        rt1.next_run_date = today
        await test_session.flush()

        rt2 = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("200"),
            description="Overdue",
            day_of_month=1,
        )
        rt2.next_run_date = yesterday
        await test_session.flush()

        rt3 = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("300"),
            description="Not yet",
            day_of_month=1,
        )
        rt3.next_run_date = tomorrow
        await test_session.flush()

        rt4 = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("400"),
            description="Inactive",
            day_of_month=1,
        )
        rt4.next_run_date = today
        rt4.is_active = False
        await test_session.flush()

        due = await crud.get_due_recurring_transactions(test_session, today)
        assert len(due) == 2
        descriptions = {r.description for r in due}
        assert descriptions == {"Due today", "Overdue"}

    async def test_count_recurring_transactions(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        for i in range(3):
            await crud.create_recurring_transaction(
                test_session,
                family_id=test_family.id,
                user_id=test_user.id,
                category_id=test_category.id,
                transaction_type=CategoryTypeEnum.EXPENSE,
                amount=Decimal("100"),
                description=f"RT {i}",
                day_of_month=i + 1,
            )
        count = await crud.count_recurring_transactions(test_session, test_family.id)
        assert count == 3


from unittest.mock import AsyncMock

from bot.database.models import Expense, Income


class TestRecurringScheduler:
    async def test_execute_recurring_creates_expense(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
        test_family_member,
    ):
        today = date.today()
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("1500"),
            description="Netflix",
            day_of_month=today.day if today.day <= 28 else 1,
        )
        rt.next_run_date = today
        await test_session.flush()
        await test_session.commit()

        from bot.scheduler import execute_single_recurring

        mock_bot = AsyncMock()
        result = await execute_single_recurring(test_session, rt, today, mock_bot)
        assert result is True

        from sqlalchemy import select as sa_select

        expenses = (
            (
                await test_session.execute(
                    sa_select(Expense).where(
                        Expense.family_id == test_family.id,
                        Expense.description == "Netflix",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(expenses) == 1
        assert expenses[0].amount == Decimal("1500")

        await test_session.refresh(rt)
        assert rt.last_run_date == today
        assert rt.next_run_date > today

    async def test_execute_recurring_creates_income(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
        test_family_member,
    ):
        today = date.today()
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.INCOME,
            amount=Decimal("100000"),
            description="Зарплата",
            day_of_month=today.day if today.day <= 28 else 1,
        )
        rt.next_run_date = today
        await test_session.flush()
        await test_session.commit()

        from bot.scheduler import execute_single_recurring

        mock_bot = AsyncMock()
        result = await execute_single_recurring(test_session, rt, today, mock_bot)
        assert result is True

        from sqlalchemy import select as sa_select

        incomes = (
            (
                await test_session.execute(
                    sa_select(Income).where(
                        Income.family_id == test_family.id,
                        Income.description == "Зарплата",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(incomes) == 1
        assert incomes[0].amount == Decimal("100000")

    async def test_deduplication_skips_already_run(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
        test_family_member,
    ):
        today = date.today()
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("500"),
            description="Already ran",
            day_of_month=1,
        )
        rt.next_run_date = today
        rt.last_run_date = today
        await test_session.flush()
        await test_session.commit()

        from bot.scheduler import execute_single_recurring

        mock_bot = AsyncMock()
        result = await execute_single_recurring(test_session, rt, today, mock_bot)
        assert result is False


class TestRecurringHandler:
    async def test_build_recurring_list_text_empty(self):
        from bot.handlers.recurring import _build_recurring_list_text

        text = _build_recurring_list_text([], "Test Family")
        assert "Автоплатежи" in text
        assert "Автоплатежей пока нет" in text

    async def test_build_recurring_list_text_with_items(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        from bot.handlers.recurring import _build_recurring_list_text

        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("1500"),
            description="Netflix",
            day_of_month=15,
        )
        fetched = await crud.get_recurring_transaction(test_session, rt.id)
        text = _build_recurring_list_text([fetched], "Test Family")
        assert "Netflix" in text
        assert "15" in text

    async def test_build_recurring_detail_text(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_category: Category,
    ):
        from bot.handlers.recurring import _build_recurring_detail_text

        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("1500"),
            description="Netflix",
            day_of_month=15,
        )
        fetched = await crud.get_recurring_transaction(test_session, rt.id)
        text = _build_recurring_detail_text(fetched)
        assert "Netflix" in text
        assert "15" in text
        assert "Расход" in text
