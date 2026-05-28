"""Tests for the /stats 'share card' button handler."""

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot.handlers import statistics
from bot.handlers.statistics import stats_share_card_handler
from bot.utils.constants import MSG_SHARE_CARD_CAPTION


def _context_with_personal_stats():
    user_data = {
        "user_id": 7,
        "stats_type": "personal",
        "stats_year": 2026,
        "stats_month": 5,
        "stats_start_date": None,
        "stats_end_date": None,
    }
    bot = SimpleNamespace(
        send_photo=AsyncMock(),
        get_me=AsyncMock(return_value=SimpleNamespace(username="familyfinancebot")),
    )
    context = SimpleNamespace(user_data=user_data, bot_data={}, bot=bot)
    return context


def _update():
    query = SimpleNamespace(
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(chat_id=123),
    )
    return SimpleNamespace(callback_query=query), query


def _stats(expense_total, income_total):
    et, it = Decimal(str(expense_total)), Decimal(str(income_total))
    return {
        "expense_total": et,
        "income_total": it,
        "balance": it - et,
        "expense_by_category": [{"category_name": "Кофе", "amount": et}],
    }


def test_share_card_happy_path_sends_photo():
    context = _context_with_personal_stats()
    update, query = _update()

    with patch.object(statistics, "handle_db_operation",
                      AsyncMock(return_value=_stats(500, 1000))), \
         patch.object(statistics, "show_basic_statistics",
                      AsyncMock(return_value=statistics.ConversationState.VIEW_STATS)):
        import asyncio
        asyncio.run(stats_share_card_handler(update, context))

    assert context.bot.send_photo.await_count == 1
    kwargs = context.bot.send_photo.await_args.kwargs
    assert kwargs["caption"] == MSG_SHARE_CARD_CAPTION
    # photo must be a file-like (BytesIO)
    assert hasattr(kwargs["photo"], "read")


def test_share_card_no_data_does_not_send_photo():
    context = _context_with_personal_stats()
    update, query = _update()

    with patch.object(statistics, "handle_db_operation",
                      AsyncMock(return_value=_stats(0, 0))), \
         patch.object(statistics, "show_basic_statistics",
                      AsyncMock(return_value=statistics.ConversationState.VIEW_STATS)):
        import asyncio
        asyncio.run(stats_share_card_handler(update, context))

    assert context.bot.send_photo.await_count == 0
