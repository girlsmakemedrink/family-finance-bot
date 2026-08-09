"""Lightweight analytics event tracking.

Usage in handlers:
    from bot.utils.analytics import track_event, EVENT_START
    await track_event(session, user_id=user.id, event_type=EVENT_START)
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, Optional

from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import AnalyticsEvent

logger = logging.getLogger(__name__)

# Event type constants
EVENT_START = "start"
EVENT_FIRST_EXPENSE = "first_expense"
EVENT_EXPENSE_ADDED = "expense_added"
EVENT_INCOME_ADDED = "income_added"
EVENT_INLINE_EXPENSE = "inline_expense"
EVENT_REFERRAL_JOIN = "referral_join"
EVENT_FAMILY_CREATED = "family_created"
EVENT_FAMILY_JOINED = "family_joined"
EVENT_PREMIUM_HIT = "premium_limit_hit"
EVENT_PREMIUM_BUY = "premium_buy"
EVENT_TEXT_EXPENSE = "text_expense"
EVENT_SCAN_RECEIPT = "scan_receipt"
EVENT_GOAL_CREATED = "goal_created"
EVENT_GOAL_DEPOSIT = "goal_deposit"
EVENT_GOAL_COMPLETED = "goal_completed"
EVENT_BUDGET_CREATED = "budget_created"
EVENT_BUDGET_80_TRIGGERED = "budget_80_triggered"
EVENT_BUDGET_100_TRIGGERED = "budget_100_triggered"
EVENT_RECURRING_CREATED = "recurring_created"
EVENT_RECURRING_EXECUTED = "recurring_executed"
EVENT_FEEDBACK_POSITIVE = "feedback_positive"
EVENT_FEEDBACK_NEGATIVE = "feedback_negative"

# Events the system emits on the user's behalf (scheduler, background jobs).
# They mean "the bot touched this user", not "this user used the bot", so they
# are excluded from active-user counts.
SYSTEM_EVENT_TYPES = frozenset({EVENT_RECURRING_EXECUTED})

# Windows used for the active-users metric: DAU / WAU / MAU.
ACTIVE_USER_WINDOWS = (1, 7, 30)


async def track_event(
    session: AsyncSession,
    user_id: Optional[int],
    event_type: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """Record an analytics event. Fire-and-forget -- errors are logged, not raised."""
    try:
        event = AnalyticsEvent(
            user_id=user_id,
            event_type=event_type,
            metadata_json=json.dumps(metadata) if metadata else None,
        )
        session.add(event)
    except Exception:
        logger.exception("Failed to track analytics event %s", event_type)


async def get_event_counts(
    session: AsyncSession,
    days: int = 7,
) -> Dict[str, int]:
    """Return {event_type: count} for the last N days."""
    since = datetime.utcnow() - timedelta(days=days)
    result = await session.execute(
        select(AnalyticsEvent.event_type, func.count())
        .where(AnalyticsEvent.created_at >= since)
        .group_by(AnalyticsEvent.event_type)
    )
    return dict(result.tuples().all())


async def get_active_users_count(
    session: AsyncSession,
    days: int = 7,
    exclude_system: bool = True,
) -> int:
    """Return count of distinct users with any event in the last N days.

    Args:
        session: Database session
        days: Size of the look-back window in days
        exclude_system: Skip events the system emits on the user's behalf
            (see SYSTEM_EVENT_TYPES), so a user the scheduler touched while
            they were away is not counted as active.
    """
    since = datetime.utcnow() - timedelta(days=days)
    conditions = [
        AnalyticsEvent.created_at >= since,
        AnalyticsEvent.user_id.isnot(None),
    ]
    if exclude_system:
        conditions.append(AnalyticsEvent.event_type.notin_(SYSTEM_EVENT_TYPES))

    result = await session.execute(
        select(func.count(distinct(AnalyticsEvent.user_id))).where(*conditions)
    )
    return result.scalar_one()


async def get_active_users_breakdown(
    session: AsyncSession,
    windows: Iterable[int] = ACTIVE_USER_WINDOWS,
) -> Dict[int, int]:
    """Return {window_in_days: active_users} -- by default DAU / WAU / MAU."""
    return {days: await get_active_users_count(session, days=days) for days in windows}
