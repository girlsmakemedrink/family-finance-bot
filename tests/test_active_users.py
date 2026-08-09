"""Tests for the active-users metric shown in the admin bot."""

from datetime import datetime, timedelta

from bot.database.models import AnalyticsEvent
from bot.utils.analytics import (
    EVENT_EXPENSE_ADDED,
    EVENT_RECURRING_EXECUTED,
    EVENT_START,
    get_active_users_breakdown,
    get_active_users_count,
    track_event,
)


async def _event_at(session, *, user_id: int, event_type: str, days_ago: float) -> None:
    """Insert an event with an explicit age (track_event always stamps 'now')."""
    session.add(
        AnalyticsEvent(
            user_id=user_id,
            event_type=event_type,
            created_at=datetime.utcnow() - timedelta(days=days_ago),
        )
    )
    await session.flush()


async def test_active_users_count_ignores_older_events(test_session):
    """Only events inside the window count."""
    await _event_at(test_session, user_id=1, event_type=EVENT_START, days_ago=0.1)
    await _event_at(test_session, user_id=2, event_type=EVENT_START, days_ago=3)
    await _event_at(test_session, user_id=3, event_type=EVENT_START, days_ago=20)

    assert await get_active_users_count(test_session, days=1) == 1
    assert await get_active_users_count(test_session, days=7) == 2
    assert await get_active_users_count(test_session, days=30) == 3


async def test_active_users_excludes_system_events(test_session):
    """A user only touched by the scheduler is not an active user."""
    await _event_at(
        test_session, user_id=1, event_type=EVENT_EXPENSE_ADDED, days_ago=0.1
    )
    await _event_at(
        test_session, user_id=2, event_type=EVENT_RECURRING_EXECUTED, days_ago=0.1
    )

    assert await get_active_users_count(test_session, days=7) == 1
    assert await get_active_users_count(test_session, days=7, exclude_system=False) == 2


async def test_active_users_counts_user_once(test_session):
    """Several events from the same user collapse to one active user."""
    await track_event(test_session, user_id=1, event_type=EVENT_START)
    await track_event(test_session, user_id=1, event_type=EVENT_EXPENSE_ADDED)
    await test_session.flush()

    assert await get_active_users_count(test_session, days=7) == 1


async def test_active_users_ignores_anonymous_events(test_session):
    """Events without a user_id cannot identify an active user."""
    await track_event(test_session, user_id=None, event_type=EVENT_START)
    await test_session.flush()

    assert await get_active_users_count(test_session, days=30) == 0


async def test_active_users_breakdown(test_session):
    """Breakdown returns one count per requested window."""
    await _event_at(test_session, user_id=1, event_type=EVENT_START, days_ago=0.1)
    await _event_at(test_session, user_id=2, event_type=EVENT_START, days_ago=3)
    await _event_at(test_session, user_id=3, event_type=EVENT_START, days_ago=20)

    breakdown = await get_active_users_breakdown(test_session)

    assert breakdown == {1: 1, 7: 2, 30: 3}


async def test_active_users_breakdown_empty_db(test_session):
    """No events -> zeros, not a crash."""
    assert await get_active_users_breakdown(test_session) == {1: 0, 7: 0, 30: 0}


async def test_active_users_breakdown_custom_windows(test_session):
    """Callers can ask for their own windows."""
    await _event_at(test_session, user_id=1, event_type=EVENT_START, days_ago=2)

    assert await get_active_users_breakdown(test_session, windows=(1, 90)) == {
        1: 0,
        90: 1,
    }


# ---------------------------------------------------------------------------
# Admin bot rendering
# ---------------------------------------------------------------------------


def test_format_active_users_block():
    """Renders DAU/WAU/MAU plus DAU/MAU stickiness."""
    from admin_bot import _format_active_users

    text = _format_active_users({1: 5, 7: 20, 30: 50})

    assert "5" in text and "20" in text and "50" in text
    assert "10.0%" in text  # 5 / 50


def test_format_active_users_block_no_mau():
    """Stickiness is not rendered when MAU is zero (no division by zero)."""
    from admin_bot import _format_active_users

    text = _format_active_users({1: 0, 7: 0, 30: 0})

    assert "%" not in text


async def test_global_stats_screen_shows_active_users(test_session, monkeypatch):
    """The admin "Статистика" screen renders the active-users metric."""
    from unittest.mock import AsyncMock, MagicMock

    import admin_bot

    await _event_at(test_session, user_id=1, event_type=EVENT_START, days_ago=0.1)
    await _event_at(test_session, user_id=2, event_type=EVENT_START, days_ago=3)
    await _event_at(
        test_session, user_id=3, event_type=EVENT_RECURRING_EXECUTED, days_ago=0.1
    )

    async def fake_get_db():
        yield test_session

    monkeypatch.setattr(admin_bot, "get_db", fake_get_db)

    query = MagicMock()
    query.edit_message_text = AsyncMock()
    update = MagicMock()
    update.callback_query = query

    await admin_bot.show_global_stats(update, MagicMock())

    text = query.edit_message_text.await_args.args[0]
    assert "Активных пользователей" in text
    assert "сегодня (DAU): 1" in text
    assert "за 7 дней (WAU): 2" in text
    # user 3 was only touched by the scheduler -> not an active user
    assert "за 30 дней (MAU): 2" in text
