"""End-to-end integration tests for feedback buttons against a real DB.

Unlike test_feedback.py (which mocks crud/get_db at the unit level), these drive
the actual handler functions against the in-memory test database, proving the
full press -> DB write -> message edit -> complaint -> comment round-trip and
that every milestone keyboard's callback data routes to exactly one handler.
"""

from unittest.mock import AsyncMock, MagicMock, patch

from bot.database import crud
from bot.handlers import feedback as fb_mod
from bot.handlers.feedback import (
    feedback_comment_accept_handler,
    feedback_comment_decline_handler,
    feedback_complaint_handler,
    feedback_negative_handler,
    feedback_positive_handler,
    handle_complaint_category,
    handle_feedback_comment_accept,
    handle_feedback_comment_text,
    handle_feedback_negative,
    handle_feedback_positive,
)
from bot.utils.constants import (
    FEEDBACK_TRIGGER_10TH_EXPENSE,
    FEEDBACK_TRIGGER_BUDGET_ALERT,
    FEEDBACK_TRIGGER_FIRST_SCAN,
    FEEDBACK_TRIGGER_GOAL_COMPLETED,
)
from bot.utils.feedback import build_feedback_keyboard


def _patch_db(test_session):
    """Patch the handler module's get_db to yield the real test session."""

    def _fresh(*args, **kwargs):
        async def gen():
            yield test_session

        return gen()

    return patch.object(fb_mod, "get_db", side_effect=_fresh)


def _make_query(data, telegram_id):
    update = MagicMock()
    update.effective_user.id = telegram_id
    query = AsyncMock()
    query.data = data
    update.callback_query = query
    return update, query


class TestFeedbackButtonsEndToEnd:
    async def test_full_positive_then_comment(self, test_session, test_user):
        ctx = MagicMock()
        ctx.user_data = {}
        with _patch_db(test_session):
            update, query = _make_query(
                f"feedback_pos_{FEEDBACK_TRIGGER_10TH_EXPENSE}_0",
                test_user.telegram_id,
            )
            await handle_feedback_positive(update, ctx)

        row = await crud.get_feedback_by_user_trigger(
            test_session, test_user.id, FEEDBACK_TRIGGER_10TH_EXPENSE, 0
        )
        assert row is not None
        assert row.is_positive is True

        query.edit_message_text.assert_called_once()
        kb = query.edit_message_text.call_args.kwargs["reply_markup"]
        assert kb.inline_keyboard[0][0].callback_data == f"feedback_comment_{row.id}"
        assert kb.inline_keyboard[0][1].callback_data == f"feedback_done_pos_{row.id}"

        with _patch_db(test_session):
            u2, _ = _make_query(f"feedback_comment_{row.id}", test_user.telegram_id)
            await handle_feedback_comment_accept(u2, ctx)
        assert ctx.user_data["awaiting_feedback_comment"] == row.id

        with _patch_db(test_session):
            u3 = MagicMock()
            u3.message = MagicMock()
            u3.message.text = "Хочу тёмную тему"
            u3.message.reply_text = AsyncMock()
            await handle_feedback_comment_text(u3, ctx)

        refreshed = await crud.get_feedback_by_id(test_session, row.id)
        assert refreshed.comment == "Хочу тёмную тему"
        assert "awaiting_feedback_comment" not in ctx.user_data

    async def test_full_negative_then_complaint(self, test_session, test_user):
        ctx = MagicMock()
        ctx.user_data = {}
        with _patch_db(test_session):
            update, query = _make_query(
                f"feedback_neg_{FEEDBACK_TRIGGER_GOAL_COMPLETED}_42",
                test_user.telegram_id,
            )
            await handle_feedback_negative(update, ctx)

        row = await crud.get_feedback_by_user_trigger(
            test_session, test_user.id, FEEDBACK_TRIGGER_GOAL_COMPLETED, 42
        )
        assert row is not None
        assert row.is_positive is False

        kb = query.edit_message_text.call_args.kwargs["reply_markup"]
        cbs = [b[0].callback_data for b in kb.inline_keyboard]
        assert f"feedback_cat_slow_{row.id}" in cbs
        assert f"feedback_cat_confusing_{row.id}" in cbs

        with _patch_db(test_session):
            u2, _ = _make_query(
                f"feedback_cat_confusing_{row.id}", test_user.telegram_id
            )
            await handle_complaint_category(u2, ctx)

        refreshed = await crud.get_feedback_by_id(test_session, row.id)
        assert refreshed.complaint_category == "confusing"

    async def test_double_vote_prevented(self, test_session, test_user):
        from sqlalchemy import func, select

        from bot.database.models import Feedback

        ctx = MagicMock()
        ctx.user_data = {}
        for _ in range(2):
            with _patch_db(test_session):
                update, _ = _make_query(
                    f"feedback_pos_{FEEDBACK_TRIGGER_BUDGET_ALERT}_0",
                    test_user.telegram_id,
                )
                await handle_feedback_positive(update, ctx)

        cnt = (
            await test_session.execute(
                select(func.count(Feedback.id)).where(
                    Feedback.user_id == test_user.id,
                    Feedback.trigger_type == FEEDBACK_TRIGGER_BUDGET_ALERT,
                )
            )
        ).scalar()
        assert cnt == 1

    def test_callbacks_route_to_exactly_one_handler(self):
        handlers = {
            "positive": feedback_positive_handler,
            "negative": feedback_negative_handler,
            "complaint": feedback_complaint_handler,
            "accept": feedback_comment_accept_handler,
            "decline": feedback_comment_decline_handler,
        }
        samples = {
            "feedback_pos_10th_expense_0": {"positive"},
            "feedback_neg_goal_completed_42": {"negative"},
            "feedback_cat_slow_5": {"complaint"},
            "feedback_comment_5": {"accept"},
            "feedback_done_5": {"decline"},
            "feedback_done_pos_5": {"decline"},
        }
        for data, expected in samples.items():
            matched = {name for name, h in handlers.items() if h.pattern.match(data)}
            assert matched == expected, f"{data} -> {matched}, want {expected}"

    def test_every_milestone_keyboard_is_routable(self):
        for trigger, entity_id in [
            (FEEDBACK_TRIGGER_10TH_EXPENSE, 0),
            (FEEDBACK_TRIGGER_GOAL_COMPLETED, 42),
            (FEEDBACK_TRIGGER_BUDGET_ALERT, 0),
            (FEEDBACK_TRIGGER_FIRST_SCAN, 0),
        ]:
            kb = build_feedback_keyboard(trigger, entity_id)
            pos = kb.inline_keyboard[0][0].callback_data
            neg = kb.inline_keyboard[0][1].callback_data
            assert feedback_positive_handler.pattern.match(pos), pos
            assert feedback_negative_handler.pattern.match(neg), neg
