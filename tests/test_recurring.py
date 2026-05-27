"""Tests for recurring transactions feature."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import (
    Category,
    CategoryTypeEnum,
    Family,
    RecurringTransaction,
    User,
)


class TestRecurringTransactionModel:
    async def test_create_recurring_expense(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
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
        self, test_session: AsyncSession, test_user: User, test_family: Family,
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
