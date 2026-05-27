"""Tests for in-bot feedback feature."""

from datetime import datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Feedback, Family, User


class TestFeedbackModel:
    async def test_create_feedback_positive(
        self, test_session: AsyncSession, test_user: User
    ):
        fb = Feedback(
            user_id=test_user.id,
            trigger_type="10th_expense",
            trigger_entity_id=0,
            is_positive=True,
        )
        test_session.add(fb)
        await test_session.flush()
        assert fb.id is not None
        assert fb.is_positive is True
        assert fb.complaint_category is None
        assert fb.comment is None
        assert fb.created_at is not None

    async def test_create_feedback_negative_with_complaint(
        self, test_session: AsyncSession, test_user: User
    ):
        fb = Feedback(
            user_id=test_user.id,
            trigger_type="goal_completed",
            trigger_entity_id=42,
            is_positive=False,
            complaint_category="confusing",
        )
        test_session.add(fb)
        await test_session.flush()
        assert fb.is_positive is False
        assert fb.complaint_category == "confusing"

    async def test_unique_constraint_prevents_double_vote(
        self, test_session: AsyncSession, test_user: User
    ):
        from sqlalchemy.exc import IntegrityError

        fb1 = Feedback(
            user_id=test_user.id,
            trigger_type="10th_expense",
            trigger_entity_id=0,
            is_positive=True,
        )
        test_session.add(fb1)
        await test_session.flush()

        fb2 = Feedback(
            user_id=test_user.id,
            trigger_type="10th_expense",
            trigger_entity_id=0,
            is_positive=False,
        )
        test_session.add(fb2)
        with pytest.raises(IntegrityError):
            await test_session.flush()
        await test_session.rollback()


from bot.database import crud


class TestFeedbackCRUD:
    async def test_create_feedback(
        self, test_session: AsyncSession, test_user: User
    ):
        fb = await crud.create_feedback(
            test_session,
            user_id=test_user.id,
            trigger_type="10th_expense",
            trigger_entity_id=0,
            is_positive=True,
        )
        assert fb.id is not None
        assert fb.is_positive is True

    async def test_create_negative_feedback_with_category(
        self, test_session: AsyncSession, test_user: User
    ):
        fb = await crud.create_feedback(
            test_session,
            user_id=test_user.id,
            trigger_type="goal_completed",
            trigger_entity_id=42,
            is_positive=False,
            complaint_category="confusing",
        )
        assert fb.complaint_category == "confusing"

    async def test_get_feedback_by_user_trigger(
        self, test_session: AsyncSession, test_user: User
    ):
        await crud.create_feedback(
            test_session,
            user_id=test_user.id,
            trigger_type="10th_expense",
            trigger_entity_id=0,
            is_positive=True,
        )
        result = await crud.get_feedback_by_user_trigger(
            test_session,
            user_id=test_user.id,
            trigger_type="10th_expense",
            trigger_entity_id=0,
        )
        assert result is not None
        assert result.is_positive is True

    async def test_get_feedback_by_user_trigger_not_found(
        self, test_session: AsyncSession, test_user: User
    ):
        result = await crud.get_feedback_by_user_trigger(
            test_session,
            user_id=test_user.id,
            trigger_type="nonexistent",
            trigger_entity_id=0,
        )
        assert result is None

    async def test_update_feedback_comment(
        self, test_session: AsyncSession, test_user: User
    ):
        fb = await crud.create_feedback(
            test_session,
            user_id=test_user.id,
            trigger_type="budget_alert",
            trigger_entity_id=0,
            is_positive=False,
            complaint_category="slow",
        )
        updated = await crud.update_feedback_comment(
            test_session, fb.id, "Очень долго обрабатывает"
        )
        assert updated is True
        refreshed = await crud.get_feedback_by_id(test_session, fb.id)
        assert refreshed.comment == "Очень долго обрабатывает"

    async def test_get_feedback_stats(
        self, test_session: AsyncSession, test_user: User
    ):
        await crud.create_feedback(
            test_session,
            user_id=test_user.id,
            trigger_type="10th_expense",
            trigger_entity_id=0,
            is_positive=True,
        )
        await crud.create_feedback(
            test_session,
            user_id=test_user.id,
            trigger_type="budget_alert",
            trigger_entity_id=0,
            is_positive=False,
            complaint_category="slow",
        )
        stats = await crud.get_feedback_stats(test_session, days=30)
        assert stats["positive"] >= 1
        assert stats["negative"] >= 1
        assert "slow" in stats["complaints"]

    async def test_get_recent_feedback_comments(
        self, test_session: AsyncSession, test_user: User
    ):
        fb = await crud.create_feedback(
            test_session,
            user_id=test_user.id,
            trigger_type="first_scan",
            trigger_entity_id=0,
            is_positive=False,
            complaint_category="other",
            comment="Хочу экспорт в Excel",
        )
        results = await crud.get_recent_feedback_comments(test_session, limit=5)
        assert len(results) >= 1
        assert any(r.comment == "Хочу экспорт в Excel" for r in results)
