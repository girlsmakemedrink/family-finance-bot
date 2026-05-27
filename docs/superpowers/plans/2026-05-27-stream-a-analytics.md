# Stream A: Analytics Instrumentation — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add event tracking so we can measure user activation, retention, K-factor, and feature usage. Without this, every growth metric is unmeasurable.

**Architecture:** New `AnalyticsEvent` model stores events in the existing DB. A lightweight `track_event()` async function writes events without blocking handlers. Events are surfaced in the admin bot via a new `/analytics` command. No external services — everything stays in-DB.

**Tech Stack:** SQLAlchemy 2.x async, Alembic, python-telegram-bot

**File ownership:** This plan ONLY touches files listed below. Does NOT modify `keyboards.py`, `errors.py`, `start.py`, `bot/__init__.py`, or `constants.py` — those belong to other parallel streams.

---

## File Map

| Action | File | Responsibility |
|--------|------|----------------|
| Create | `bot/utils/analytics.py` | Event tracking module — `track_event()` function + event type constants |
| Create | `tests/test_analytics.py` | Tests for event tracking |
| Modify | `bot/database/models.py:369` | Add `AnalyticsEvent` model (append after `ExpenseTemplate`) |
| Create | `alembic/versions/xxx_add_analytics_events.py` | Migration for analytics_events table |
| Modify | `bot/handlers/text_expense.py:29` | Add `track_event` import and call after saving expense |
| Modify | `bot/handlers/inline_expense.py` | Track inline expense usage |
| Modify | `admin_bot.py` | Add `/analytics` command showing event counts |

---

### Task 1: Create AnalyticsEvent Model

Add the model to the existing models file, appended after `ExpenseTemplate`.

**Files:**
- Modify: `bot/database/models.py` (append after line 368)

- [ ] **Step 1: Add AnalyticsEvent model**

Append to the end of `bot/database/models.py` (after line 368, after the `ExpenseTemplate` class):

```python


class AnalyticsEvent(Base):
    """Lightweight event tracking for growth analytics."""

    __tablename__ = "analytics_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False, index=True
    )

    __table_args__ = (
        Index("ix_analytics_user_event", "user_id", "event_type"),
        Index("ix_analytics_created", "created_at"),
    )
```

- [ ] **Step 2: Verify model imports work**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -c "from bot.database.models import AnalyticsEvent; print(AnalyticsEvent.__tablename__)"`
Expected: `analytics_events`

- [ ] **Step 3: Generate Alembic migration**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m alembic revision --autogenerate -m "add analytics_events table"`

Verify the generated migration creates the `analytics_events` table with the expected columns and indexes.

- [ ] **Step 4: Apply migration**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m alembic upgrade head`
Expected: Migration applies successfully.

- [ ] **Step 5: Commit**

```bash
git add bot/database/models.py alembic/versions/
git commit -m "feat: add AnalyticsEvent model and migration for growth analytics"
```

---

### Task 2: Create Analytics Tracking Module

**Files:**
- Create: `bot/utils/analytics.py`
- Create: `tests/test_analytics.py`

- [ ] **Step 1: Write the test file**

Create `tests/test_analytics.py`:

```python
"""Tests for analytics event tracking."""

import json
from datetime import datetime, timedelta

from sqlalchemy import select

from bot.database.models import AnalyticsEvent
from bot.utils.analytics import (
    EVENT_FIRST_EXPENSE,
    EVENT_INLINE_EXPENSE,
    EVENT_REFERRAL_JOIN,
    EVENT_START,
    track_event,
    get_event_counts,
    get_active_users_count,
)


async def test_track_event_basic(db_session):
    """track_event writes a row to analytics_events."""
    await track_event(db_session, user_id=1, event_type=EVENT_START)
    await db_session.flush()

    result = await db_session.execute(
        select(AnalyticsEvent).where(AnalyticsEvent.user_id == 1)
    )
    event = result.scalar_one()
    assert event.event_type == EVENT_START
    assert event.metadata_json is None


async def test_track_event_with_metadata(db_session):
    """track_event stores metadata as JSON string."""
    await track_event(
        db_session,
        user_id=1,
        event_type=EVENT_REFERRAL_JOIN,
        metadata={"referrer_id": 42},
    )
    await db_session.flush()

    result = await db_session.execute(
        select(AnalyticsEvent).where(AnalyticsEvent.event_type == EVENT_REFERRAL_JOIN)
    )
    event = result.scalar_one()
    data = json.loads(event.metadata_json)
    assert data["referrer_id"] == 42


async def test_track_event_without_user(db_session):
    """track_event works with user_id=None for anonymous events."""
    await track_event(db_session, user_id=None, event_type=EVENT_START)
    await db_session.flush()

    result = await db_session.execute(
        select(AnalyticsEvent).where(AnalyticsEvent.user_id.is_(None))
    )
    event = result.scalar_one()
    assert event.event_type == EVENT_START


async def test_get_event_counts(db_session):
    """get_event_counts returns counts grouped by event_type."""
    await track_event(db_session, user_id=1, event_type=EVENT_START)
    await track_event(db_session, user_id=2, event_type=EVENT_START)
    await track_event(db_session, user_id=1, event_type=EVENT_FIRST_EXPENSE)
    await db_session.flush()

    counts = await get_event_counts(db_session, days=7)
    assert counts.get(EVENT_START, 0) == 2
    assert counts.get(EVENT_FIRST_EXPENSE, 0) == 1


async def test_get_active_users_count(db_session):
    """get_active_users_count returns distinct users with events in period."""
    await track_event(db_session, user_id=1, event_type=EVENT_START)
    await track_event(db_session, user_id=2, event_type=EVENT_START)
    await track_event(db_session, user_id=1, event_type=EVENT_FIRST_EXPENSE)
    await db_session.flush()

    count = await get_active_users_count(db_session, days=7)
    assert count == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m pytest tests/test_analytics.py -v 2>&1 | tail -20`
Expected: ImportError — `bot.utils.analytics` does not exist yet.

- [ ] **Step 3: Create the analytics module**

Create `bot/utils/analytics.py`:

```python
"""Lightweight analytics event tracking.

Usage in handlers:
    from bot.utils.analytics import track_event, EVENT_START
    await track_event(session, user_id=user.id, event_type=EVENT_START)
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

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


async def track_event(
    session: AsyncSession,
    user_id: Optional[int],
    event_type: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """Record an analytics event. Fire-and-forget — errors are logged, not raised."""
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
    return dict(result.all())


async def get_active_users_count(
    session: AsyncSession,
    days: int = 7,
) -> int:
    """Return count of distinct users with any event in the last N days."""
    since = datetime.utcnow() - timedelta(days=days)
    result = await session.execute(
        select(func.count(distinct(AnalyticsEvent.user_id))).where(
            AnalyticsEvent.created_at >= since,
            AnalyticsEvent.user_id.isnot(None),
        )
    )
    return result.scalar_one()
```

- [ ] **Step 4: Run tests**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m pytest tests/test_analytics.py -v 2>&1 | tail -20`
Expected: All 5 tests pass. If `db_session` fixture isn't compatible, adjust the test to use the existing `async_session` fixture from `conftest.py`.

- [ ] **Step 5: Commit**

```bash
git add bot/utils/analytics.py tests/test_analytics.py
git commit -m "feat: add analytics event tracking module with tests"
```

---

### Task 3: Instrument Text Expense Handler

The text expense flow (`500 кофе`) is the fastest expense path. Track it separately to measure adoption.

**Files:**
- Modify: `bot/handlers/text_expense.py`

- [ ] **Step 1: Add tracking to text expense save**

In `bot/handlers/text_expense.py`, add the import at the top (after line 33, after `logger = logging.getLogger(__name__)`):

```python
from bot.utils.analytics import track_event, EVENT_TEXT_EXPENSE
```

Then find the function that saves the expense after category resolution. Inside the `async for session in get_db():` block where the expense is actually created (where `crud.create_expense` is called), add after the expense is saved:

```python
await track_event(session, user_id=user_id, event_type=EVENT_TEXT_EXPENSE, metadata={"amount": str(parsed.amount)})
```

- [ ] **Step 2: Verify import works**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -c "from bot.handlers.text_expense import text_expense_handler; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add bot/handlers/text_expense.py
git commit -m "feat: track text expense events for analytics"
```

---

### Task 4: Instrument Inline Expense Handler

**Files:**
- Modify: `bot/handlers/inline_expense.py`

- [ ] **Step 1: Add tracking to chosen inline result handler**

In `bot/handlers/inline_expense.py`, add the import near the top:

```python
from bot.utils.analytics import track_event, EVENT_INLINE_EXPENSE
```

Find the `handle_chosen_inline_result` function. After the expense/income is successfully saved (after `crud.create_expense` or `crud.create_income` call), add:

```python
await track_event(session, user_id=user_id, event_type=EVENT_INLINE_EXPENSE, metadata={"amount": str(amount)})
```

- [ ] **Step 2: Verify import works**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -c "from bot.handlers.inline_expense import inline_query_handler; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add bot/handlers/inline_expense.py
git commit -m "feat: track inline expense events for analytics"
```

---

### Task 5: Add Analytics Command to Admin Bot

**Files:**
- Modify: `admin_bot.py`

- [ ] **Step 1: Add analytics command**

In `admin_bot.py`, add the import near the top (after line 37):

```python
from bot.utils.analytics import get_event_counts, get_active_users_count
```

Add a new handler function (before the `main()` function or wherever other command handlers are defined):

```python
async def analytics_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show analytics dashboard."""
    if not update.message or not update.effective_user:
        return
    if update.effective_user.id not in settings.ADMIN_USER_IDS:
        return

    async for session in get_db():
        counts_7d = await get_event_counts(session, days=7)
        counts_30d = await get_event_counts(session, days=30)
        wau = await get_active_users_count(session, days=7)
        mau = await get_active_users_count(session, days=30)

    text = (
        "📊 <b>Analytics Dashboard</b>\n\n"
        f"<b>Active users:</b> WAU={wau}, MAU={mau}\n\n"
        "<b>Last 7 days:</b>\n"
    )
    for event_type, count in sorted(counts_7d.items()):
        text += f"  • {event_type}: {count}\n"

    text += "\n<b>Last 30 days:</b>\n"
    for event_type, count in sorted(counts_30d.items()):
        text += f"  • {event_type}: {count}\n"

    await update.message.reply_text(text, parse_mode=ParseMode.HTML)
```

Then register it in the admin bot's handler setup (find where other `CommandHandler`s are added and add):

```python
app.add_handler(CommandHandler("analytics", analytics_command))
```

- [ ] **Step 2: Verify import works**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -c "from bot.utils.analytics import get_event_counts, get_active_users_count; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add admin_bot.py
git commit -m "feat: add /analytics command to admin bot for growth metrics"
```

---

## Execution Order

Tasks 1 → 2 → 3,4 (parallel) → 5

Task 1 must be first (creates the model and migration).
Task 2 depends on Task 1 (imports the model).
Tasks 3 and 4 are independent and can run in parallel.
Task 5 depends on Task 2 (imports analytics functions).
