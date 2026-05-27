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
