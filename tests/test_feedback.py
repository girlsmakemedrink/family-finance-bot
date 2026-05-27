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


from bot.utils.feedback import build_feedback_keyboard, should_show_feedback


class TestFeedbackUtils:
    def test_build_feedback_keyboard(self):
        kb = build_feedback_keyboard("10th_expense", entity_id=0)
        buttons = kb.inline_keyboard
        assert len(buttons) == 1
        assert len(buttons[0]) == 2
        assert "👍" in buttons[0][0].text
        assert "👎" in buttons[0][1].text
        assert buttons[0][0].callback_data == "feedback_pos_10th_expense_0"
        assert buttons[0][1].callback_data == "feedback_neg_10th_expense_0"

    def test_build_feedback_keyboard_with_entity_id(self):
        kb = build_feedback_keyboard("goal_completed", entity_id=42)
        pos_data = kb.inline_keyboard[0][0].callback_data
        neg_data = kb.inline_keyboard[0][1].callback_data
        assert pos_data == "feedback_pos_goal_completed_42"
        assert neg_data == "feedback_neg_goal_completed_42"

    async def test_should_show_feedback_no_prior(
        self, test_session: AsyncSession, test_user: User
    ):
        result = await should_show_feedback(
            test_session, test_user.id, "10th_expense"
        )
        assert result is True

    async def test_should_show_feedback_already_voted(
        self, test_session: AsyncSession, test_user: User
    ):
        await crud.create_feedback(
            test_session,
            user_id=test_user.id,
            trigger_type="10th_expense",
            trigger_entity_id=0,
            is_positive=True,
        )
        result = await should_show_feedback(
            test_session, test_user.id, "10th_expense"
        )
        assert result is False

    async def test_should_show_feedback_different_entity(
        self, test_session: AsyncSession, test_user: User
    ):
        await crud.create_feedback(
            test_session,
            user_id=test_user.id,
            trigger_type="goal_completed",
            trigger_entity_id=1,
            is_positive=True,
        )
        result = await should_show_feedback(
            test_session, test_user.id, "goal_completed", entity_id=2
        )
        assert result is True


from unittest.mock import AsyncMock, MagicMock, patch

from bot.handlers.feedback import (
    handle_feedback_positive,
    handle_feedback_negative,
    handle_complaint_category,
    handle_feedback_comment_accept,
    handle_feedback_comment_decline,
    handle_feedback_comment_text,
)


class TestFeedbackHandlers:
    def _make_callback_update(self, callback_data: str):
        update = MagicMock()
        update.effective_user.id = 123456789
        update.callback_query = AsyncMock()
        update.callback_query.data = callback_data
        update.callback_query.message = MagicMock()
        update.callback_query.answer = AsyncMock()
        update.callback_query.edit_message_text = AsyncMock()
        return update

    def _make_context(self):
        context = MagicMock()
        context.bot = AsyncMock()
        context.user_data = {}
        return context

    @patch("bot.handlers.feedback.get_db")
    async def test_positive_feedback_saves_and_asks_comment(self, mock_get_db):
        mock_session = AsyncMock()
        mock_fb = MagicMock()
        mock_fb.id = 1

        async def _gen():
            yield mock_session

        mock_get_db.return_value = _gen()

        with patch("bot.handlers.feedback.crud") as mock_crud:
            mock_crud.get_user_by_telegram_id = AsyncMock(
                return_value=MagicMock(id=99)
            )
            mock_crud.get_feedback_by_user_trigger = AsyncMock(return_value=None)
            mock_crud.create_feedback = AsyncMock(return_value=mock_fb)
            with patch("bot.handlers.feedback.track_event", new_callable=AsyncMock):
                update = self._make_callback_update("feedback_pos_10th_expense_0")
                context = self._make_context()
                await handle_feedback_positive(update, context)

                mock_crud.create_feedback.assert_called_once()
                call_kwargs = mock_crud.create_feedback.call_args[1]
                assert call_kwargs["is_positive"] is True
                assert call_kwargs["trigger_type"] == "10th_expense"
                update.callback_query.edit_message_text.assert_called_once()

    @patch("bot.handlers.feedback.get_db")
    async def test_negative_feedback_shows_complaints(self, mock_get_db):
        mock_session = AsyncMock()
        mock_fb = MagicMock()
        mock_fb.id = 1

        async def _gen():
            yield mock_session

        mock_get_db.return_value = _gen()

        with patch("bot.handlers.feedback.crud") as mock_crud:
            mock_crud.get_user_by_telegram_id = AsyncMock(
                return_value=MagicMock(id=99)
            )
            mock_crud.get_feedback_by_user_trigger = AsyncMock(return_value=None)
            mock_crud.create_feedback = AsyncMock(return_value=mock_fb)
            with patch("bot.handlers.feedback.track_event", new_callable=AsyncMock):
                update = self._make_callback_update("feedback_neg_goal_completed_42")
                context = self._make_context()
                await handle_feedback_negative(update, context)

                mock_crud.create_feedback.assert_called_once()
                call_kwargs = mock_crud.create_feedback.call_args[1]
                assert call_kwargs["is_positive"] is False
                update.callback_query.edit_message_text.assert_called_once()

    @patch("bot.handlers.feedback.get_db")
    async def test_complaint_category_updates_feedback(self, mock_get_db):
        mock_session = AsyncMock()
        mock_fb = MagicMock()
        mock_fb.id = 5

        async def _gen():
            yield mock_session

        mock_get_db.return_value = _gen()

        with patch("bot.handlers.feedback.crud") as mock_crud:
            mock_crud.get_feedback_by_id = AsyncMock(return_value=mock_fb)
            update = self._make_callback_update("feedback_cat_slow_5")
            context = self._make_context()
            await handle_complaint_category(update, context)

            assert mock_fb.complaint_category == "slow"

    @patch("bot.handlers.feedback.get_db")
    async def test_comment_text_saves(self, mock_get_db):
        mock_session = AsyncMock()

        async def _gen():
            yield mock_session

        mock_get_db.return_value = _gen()

        update = MagicMock()
        update.effective_user.id = 123456789
        update.message = MagicMock()
        update.message.text = "Хочу Excel экспорт"
        update.message.reply_text = AsyncMock()
        context = self._make_context()
        context.user_data["awaiting_feedback_comment"] = 5

        with patch("bot.handlers.feedback.crud") as mock_crud:
            mock_crud.update_feedback_comment = AsyncMock(return_value=True)
            await handle_feedback_comment_text(update, context)

            mock_crud.update_feedback_comment.assert_called_once_with(
                mock_session, 5, "Хочу Excel экспорт"
            )
            assert "awaiting_feedback_comment" not in context.user_data


class TestAdminFeedbackStats:
    async def test_feedback_stats_format(
        self, test_session: AsyncSession, test_user: User
    ):
        """Verify get_feedback_stats returns correct shape."""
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
            trigger_type="first_scan",
            trigger_entity_id=0,
            is_positive=False,
            complaint_category="confusing",
            comment="Не понял что делать",
        )

        stats = await crud.get_feedback_stats(test_session, days=7)
        assert stats["positive"] >= 1
        assert stats["negative"] >= 1
        assert stats["complaints"].get("confusing", 0) >= 1

        comments = await crud.get_recent_feedback_comments(test_session, limit=10)
        assert len(comments) >= 1
        assert any(c.comment == "Не понял что делать" for c in comments)
