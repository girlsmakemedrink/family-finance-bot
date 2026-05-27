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
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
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
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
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
