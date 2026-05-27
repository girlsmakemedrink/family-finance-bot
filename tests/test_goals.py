"""Tests for savings goals feature."""

from decimal import Decimal

from bot.utils.formatters import format_progress_bar


class TestFormatProgressBar:
    def test_zero_progress(self):
        result = format_progress_bar(Decimal("0"), Decimal("100"))
        assert result == "░" * 20

    def test_half_progress(self):
        result = format_progress_bar(Decimal("50"), Decimal("100"))
        assert result == "█" * 10 + "░" * 10

    def test_full_progress(self):
        result = format_progress_bar(Decimal("100"), Decimal("100"))
        assert result == "█" * 20

    def test_over_target(self):
        result = format_progress_bar(Decimal("150"), Decimal("100"))
        assert result == "█" * 20

    def test_zero_target(self):
        result = format_progress_bar(Decimal("50"), Decimal("0"))
        assert result == "░" * 20

    def test_custom_width(self):
        result = format_progress_bar(Decimal("50"), Decimal("100"), width=10)
        assert result == "█" * 5 + "░" * 5


import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database import crud
from bot.database.models import Family, SavingsGoal, SavingsDeposit, User


class TestGoalsCRUD:
    async def test_create_savings_goal(
        self, test_session: AsyncSession, test_user: User, test_family: Family
    ):
        goal = await crud.create_savings_goal(
            test_session,
            family_id=test_family.id,
            created_by_user_id=test_user.id,
            name="Отпуск",
            target_amount=Decimal("100000"),
        )
        assert goal.id is not None
        assert goal.name == "Отпуск"
        assert goal.target_amount == Decimal("100000")
        assert goal.current_amount == Decimal("0")
        assert goal.is_active is True
        assert goal.deadline is None
        assert goal.completed_at is None

    async def test_create_goal_with_deadline(
        self, test_session: AsyncSession, test_user: User, test_family: Family
    ):
        from datetime import datetime
        deadline = datetime(2026, 12, 31)
        goal = await crud.create_savings_goal(
            test_session,
            family_id=test_family.id,
            created_by_user_id=test_user.id,
            name="Телефон",
            target_amount=Decimal("30000"),
            deadline=deadline,
        )
        assert goal.deadline == deadline

    async def test_get_family_goals(
        self, test_session: AsyncSession, test_user: User, test_family: Family
    ):
        await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="Goal 1", target_amount=Decimal("10000"),
        )
        await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="Goal 2", target_amount=Decimal("20000"),
        )
        goals = await crud.get_family_goals(test_session, test_family.id)
        assert len(goals) == 2

    async def test_get_family_goals_active_only(
        self, test_session: AsyncSession, test_user: User, test_family: Family
    ):
        goal = await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="Done", target_amount=Decimal("100"),
        )
        goal.is_active = False
        await test_session.flush()
        await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="Active", target_amount=Decimal("200"),
        )
        active = await crud.get_family_goals(test_session, test_family.id, active_only=True)
        assert len(active) == 1
        assert active[0].name == "Active"
        all_goals = await crud.get_family_goals(test_session, test_family.id, active_only=False)
        assert len(all_goals) == 2

    async def test_get_goal_by_id(
        self, test_session: AsyncSession, test_user: User, test_family: Family
    ):
        goal = await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="Test", target_amount=Decimal("5000"),
        )
        fetched = await crud.get_goal_by_id(test_session, goal.id)
        assert fetched is not None
        assert fetched.name == "Test"

    async def test_get_goal_by_id_not_found(self, test_session: AsyncSession):
        fetched = await crud.get_goal_by_id(test_session, 99999)
        assert fetched is None

    async def test_add_goal_deposit(
        self, test_session: AsyncSession, test_user: User, test_family: Family
    ):
        goal = await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="Test", target_amount=Decimal("10000"),
        )
        deposit = await crud.add_goal_deposit(
            test_session, goal_id=goal.id, user_id=test_user.id, amount=Decimal("5000"),
        )
        assert deposit.id is not None
        assert deposit.amount == Decimal("5000")
        refreshed = await crud.get_goal_by_id(test_session, goal.id)
        assert refreshed.current_amount == Decimal("5000")

    async def test_deposit_completes_goal(
        self, test_session: AsyncSession, test_user: User, test_family: Family
    ):
        goal = await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="Test", target_amount=Decimal("1000"),
        )
        await crud.add_goal_deposit(
            test_session, goal_id=goal.id, user_id=test_user.id, amount=Decimal("1000"),
        )
        refreshed = await crud.get_goal_by_id(test_session, goal.id)
        assert refreshed.is_active is False
        assert refreshed.completed_at is not None

    async def test_get_goal_deposits(
        self, test_session: AsyncSession, test_user: User, test_family: Family
    ):
        goal = await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="Test", target_amount=Decimal("10000"),
        )
        await crud.add_goal_deposit(test_session, goal.id, test_user.id, Decimal("1000"))
        await crud.add_goal_deposit(test_session, goal.id, test_user.id, Decimal("2000"))
        deposits = await crud.get_goal_deposits(test_session, goal.id)
        assert len(deposits) == 2

    async def test_get_goal_deposits_limit(
        self, test_session: AsyncSession, test_user: User, test_family: Family
    ):
        goal = await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="Test", target_amount=Decimal("100000"),
        )
        for i in range(7):
            await crud.add_goal_deposit(test_session, goal.id, test_user.id, Decimal(str((i + 1) * 100)))
        deposits = await crud.get_goal_deposits(test_session, goal.id, limit=5)
        assert len(deposits) == 5

    async def test_update_goal(
        self, test_session: AsyncSession, test_user: User, test_family: Family
    ):
        goal = await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="Old", target_amount=Decimal("5000"),
        )
        updated = await crud.update_goal(test_session, goal.id, name="New")
        assert updated.name == "New"

    async def test_delete_goal(
        self, test_session: AsyncSession, test_user: User, test_family: Family
    ):
        goal = await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="ToDelete", target_amount=Decimal("1000"),
        )
        await crud.add_goal_deposit(test_session, goal.id, test_user.id, Decimal("500"))
        result = await crud.delete_goal(test_session, goal.id)
        assert result is True
        fetched = await crud.get_goal_by_id(test_session, goal.id)
        assert fetched is None

    async def test_delete_goal_not_found(self, test_session: AsyncSession):
        result = await crud.delete_goal(test_session, 99999)
        assert result is False

    async def test_count_active_goals(
        self, test_session: AsyncSession, test_user: User, test_family: Family
    ):
        await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="G1", target_amount=Decimal("1000"),
        )
        goal2 = await crud.create_savings_goal(
            test_session, family_id=test_family.id, created_by_user_id=test_user.id,
            name="G2", target_amount=Decimal("2000"),
        )
        goal2.is_active = False
        await test_session.flush()
        count = await crud.count_active_goals(test_session, test_family.id)
        assert count == 1
