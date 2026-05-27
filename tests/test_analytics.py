"""Tests for analytics event tracking."""

import json
from datetime import datetime, timedelta

from sqlalchemy import select

from bot.database.models import AnalyticsEvent
from bot.utils.analytics import (
    EVENT_EXPENSE_ADDED,
    EVENT_FAMILY_JOINED,
    EVENT_FIRST_EXPENSE,
    EVENT_INCOME_ADDED,
    EVENT_INLINE_EXPENSE,
    EVENT_REFERRAL_JOIN,
    EVENT_START,
    track_event,
    get_event_counts,
    get_active_users_count,
)


async def test_track_event_basic(test_session):
    """track_event writes a row to analytics_events."""
    await track_event(test_session, user_id=1, event_type=EVENT_START)
    await test_session.flush()

    result = await test_session.execute(
        select(AnalyticsEvent).where(AnalyticsEvent.user_id == 1)
    )
    event = result.scalar_one()
    assert event.event_type == EVENT_START
    assert event.metadata_json is None


async def test_track_event_with_metadata(test_session):
    """track_event stores metadata as JSON string."""
    await track_event(
        test_session,
        user_id=1,
        event_type=EVENT_REFERRAL_JOIN,
        metadata={"referrer_id": 42},
    )
    await test_session.flush()

    result = await test_session.execute(
        select(AnalyticsEvent).where(AnalyticsEvent.event_type == EVENT_REFERRAL_JOIN)
    )
    event = result.scalar_one()
    data = json.loads(event.metadata_json)
    assert data["referrer_id"] == 42


async def test_track_event_without_user(test_session):
    """track_event works with user_id=None for anonymous events."""
    await track_event(test_session, user_id=None, event_type=EVENT_START)
    await test_session.flush()

    result = await test_session.execute(
        select(AnalyticsEvent).where(AnalyticsEvent.user_id.is_(None))
    )
    event = result.scalar_one()
    assert event.event_type == EVENT_START


async def test_get_event_counts(test_session):
    """get_event_counts returns counts grouped by event_type."""
    await track_event(test_session, user_id=1, event_type=EVENT_START)
    await track_event(test_session, user_id=2, event_type=EVENT_START)
    await track_event(test_session, user_id=1, event_type=EVENT_FIRST_EXPENSE)
    await test_session.flush()

    counts = await get_event_counts(test_session, days=7)
    assert counts.get(EVENT_START, 0) == 2
    assert counts.get(EVENT_FIRST_EXPENSE, 0) == 1


async def test_get_active_users_count(test_session):
    """get_active_users_count returns distinct users with events in period."""
    await track_event(test_session, user_id=1, event_type=EVENT_START)
    await track_event(test_session, user_id=2, event_type=EVENT_START)
    await track_event(test_session, user_id=1, event_type=EVENT_FIRST_EXPENSE)
    await test_session.flush()

    count = await get_active_users_count(test_session, days=7)
    assert count == 2


async def test_track_expense_added_event(test_session):
    """EVENT_EXPENSE_ADDED records amount and family_id."""
    await track_event(
        test_session,
        user_id=1,
        event_type=EVENT_EXPENSE_ADDED,
        metadata={"amount": "500.00", "family_id": 10},
    )
    await test_session.flush()

    result = await test_session.execute(
        select(AnalyticsEvent).where(AnalyticsEvent.event_type == EVENT_EXPENSE_ADDED)
    )
    event = result.scalar_one()
    data = json.loads(event.metadata_json)
    assert data["amount"] == "500.00"
    assert data["family_id"] == 10


async def test_track_income_added_event(test_session):
    """EVENT_INCOME_ADDED records amount and family_id."""
    await track_event(
        test_session,
        user_id=1,
        event_type=EVENT_INCOME_ADDED,
        metadata={"amount": "1000.00", "family_id": 5},
    )
    await test_session.flush()

    result = await test_session.execute(
        select(AnalyticsEvent).where(AnalyticsEvent.event_type == EVENT_INCOME_ADDED)
    )
    event = result.scalar_one()
    data = json.loads(event.metadata_json)
    assert data["amount"] == "1000.00"


async def test_track_family_joined_event(test_session):
    """EVENT_FAMILY_JOINED records family_id and join source."""
    await track_event(
        test_session,
        user_id=1,
        event_type=EVENT_FAMILY_JOINED,
        metadata={"family_id": 3, "via": "deep_link"},
    )
    await test_session.flush()

    result = await test_session.execute(
        select(AnalyticsEvent).where(AnalyticsEvent.event_type == EVENT_FAMILY_JOINED)
    )
    event = result.scalar_one()
    data = json.loads(event.metadata_json)
    assert data["family_id"] == 3
    assert data["via"] == "deep_link"
