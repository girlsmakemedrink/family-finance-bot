# In-Bot Feedback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add thumbs-up/down feedback buttons after key milestone actions, with complaint categories and optional free-text comments for negative feedback, plus an admin `/feedback` command.

**Architecture:** New `Feedback` model stores votes. A utility module (`bot/utils/feedback.py`) provides `should_show_feedback()` and `build_feedback_keyboard()`. A handler module (`bot/handlers/feedback.py`) processes callback buttons and text comments. Four existing handlers are modified to inject feedback buttons at milestones: 10th expense, goal completed, first budget alert, first scan. Admin bot gets a `/feedback` command.

**Tech Stack:** Python, SQLAlchemy 2.0 async, python-telegram-bot, pytest, Alembic

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `bot/database/models.py` | Modify | Add `Feedback` model |
| `bot/database/crud.py` | Modify | Add feedback CRUD functions |
| `bot/utils/constants.py` | Modify | Add feedback messages and complaint categories |
| `bot/utils/analytics.py` | Modify | Add 2 new event constants |
| `bot/utils/feedback.py` | Create | `should_show_feedback()`, `build_feedback_keyboard()`, `append_feedback_row()` |
| `bot/handlers/feedback.py` | Create | Callback handlers for feedback buttons + comment MessageHandler |
| `bot/__init__.py` | Modify | Register feedback handlers |
| `bot/handlers/text_expense.py` | Modify | Inject feedback at 10th expense |
| `bot/handlers/expenses.py` | Modify | Inject feedback at 10th expense (button flow) |
| `bot/handlers/goals.py` | Modify | Inject feedback at goal completion |
| `bot/utils/budget_checker.py` | Modify | Inject feedback at first budget alert |
| `bot/handlers/screenshot.py` | Modify | Inject feedback at first scan completion |
| `admin_bot.py` | Modify | Add `/feedback` command |
| `tests/test_feedback.py` | Create | All feedback tests |
| `alembic/versions/` | Create | Migration for `feedback` table |

---

### Task 1: Feedback Model and Migration

**Files:**
- Modify: `bot/database/models.py` (append after `RecurringTransaction` class, ~line 601)
- Test: `tests/test_feedback.py`

- [ ] **Step 1: Write model test**

Create `tests/test_feedback.py`:

```python
"""Tests for in-bot feedback feature."""

from datetime import datetime

import pytest_asyncio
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_feedback.py::TestFeedbackModel -v`
Expected: FAIL — `ImportError: cannot import name 'Feedback' from 'bot.database.models'`

- [ ] **Step 3: Add Feedback model**

In `bot/database/models.py`, add after the `RecurringTransaction` class (after line 601):

```python
class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    trigger_type: Mapped[str] = mapped_column(String(50), nullable=False)
    trigger_entity_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_positive: Mapped[bool] = mapped_column(Boolean, nullable=False)
    complaint_category: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True
    )
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    user: Mapped["User"] = relationship("User")

    __table_args__ = (
        UniqueConstraint(
            "user_id", "trigger_type", "trigger_entity_id",
            name="uq_feedback_user_trigger",
        ),
        Index("ix_feedback_user_trigger", "user_id", "trigger_type"),
        Index("ix_feedback_created", "created_at"),
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_feedback.py::TestFeedbackModel -v`
Expected: 3 tests PASS

- [ ] **Step 5: Generate Alembic migration**

Run: `make migrate MSG="add feedback table"`

Verify the generated migration contains `create_table('feedback', ...)` with all columns, indexes, and the unique constraint.

- [ ] **Step 6: Commit**

```bash
git add bot/database/models.py tests/test_feedback.py alembic/versions/*feedback*
git commit -m "feat: add Feedback model with migration"
```

---

### Task 2: Constants and Analytics Events

**Files:**
- Modify: `bot/utils/constants.py` (append feedback section at end)
- Modify: `bot/utils/analytics.py` (add 2 event constants)

- [ ] **Step 1: Add feedback constants**

Append to `bot/utils/constants.py` after the recurring transactions section:

```python
# ============================================================================
# Feedback
# ============================================================================

FEEDBACK_TRIGGER_10TH_EXPENSE = "10th_expense"
FEEDBACK_TRIGGER_GOAL_COMPLETED = "goal_completed"
FEEDBACK_TRIGGER_BUDGET_ALERT = "budget_alert"
FEEDBACK_TRIGGER_FIRST_SCAN = "first_scan"

FEEDBACK_COMPLAINT_SLOW = "slow"
FEEDBACK_COMPLAINT_CONFUSING = "confusing"
FEEDBACK_COMPLAINT_WRONG = "wrong"
FEEDBACK_COMPLAINT_OTHER = "other"

FEEDBACK_COMPLAINT_LABELS = {
    FEEDBACK_COMPLAINT_SLOW: "🐌 Медленно",
    FEEDBACK_COMPLAINT_CONFUSING: "😕 Непонятно",
    FEEDBACK_COMPLAINT_WRONG: "❌ Ошибка",
    FEEDBACK_COMPLAINT_OTHER: "💬 Другое",
}

MSG_FEEDBACK_THANKS_POSITIVE = "Спасибо! 😊"
MSG_FEEDBACK_POSITIVE_ASK_COMMENT = "Спасибо! 😊 Что мы могли бы улучшить, добавить или изменить?"
MSG_FEEDBACK_SELECT_COMPLAINT = "Что именно не понравилось?"
MSG_FEEDBACK_WANT_COMMENT = "Спасибо за отзыв! Хочешь написать подробнее?"
MSG_FEEDBACK_ASK_COMMENT = "Напиши, что можно улучшить, добавить или изменить:"
MSG_FEEDBACK_THANKS_NEGATIVE = "Спасибо за отзыв! Мы учтём это."
MSG_FEEDBACK_COMMENT_SAVED = "Спасибо! Мы обязательно это рассмотрим. 🙏"
MSG_FEEDBACK_WRITE_BUTTON = "✏️ Написать"
MSG_FEEDBACK_NO_THANKS = "Нет, спасибо"
MSG_FEEDBACK_10TH_EXPENSE = "\n\n💬 Тебе нравится бот? Оцени!"
```

- [ ] **Step 2: Add analytics event constants**

In `bot/utils/analytics.py`, add after the `EVENT_RECURRING_EXECUTED` line:

```python
EVENT_FEEDBACK_POSITIVE = "feedback_positive"
EVENT_FEEDBACK_NEGATIVE = "feedback_negative"
```

- [ ] **Step 3: Commit**

```bash
git add bot/utils/constants.py bot/utils/analytics.py
git commit -m "feat: add feedback constants and analytics events"
```

---

### Task 3: Feedback CRUD Functions

**Files:**
- Modify: `bot/database/crud.py` (append new section at end)
- Test: `tests/test_feedback.py` (add `TestFeedbackCRUD` class)

- [ ] **Step 1: Write CRUD tests**

Append to `tests/test_feedback.py`:

```python
import pytest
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_feedback.py::TestFeedbackCRUD -v`
Expected: FAIL — `AttributeError: module 'bot.database.crud' has no attribute 'create_feedback'`

- [ ] **Step 3: Implement CRUD functions**

Append to `bot/database/crud.py` (after the recurring transactions section, at the end of the file):

```python
# ============================================================================
# Feedback CRUD operations
# ============================================================================


async def create_feedback(
    session: AsyncSession,
    user_id: int,
    trigger_type: str,
    trigger_entity_id: int = 0,
    is_positive: bool = True,
    complaint_category: Optional[str] = None,
    comment: Optional[str] = None,
) -> "Feedback":
    from .models import Feedback

    fb = Feedback(
        user_id=user_id,
        trigger_type=trigger_type,
        trigger_entity_id=trigger_entity_id,
        is_positive=is_positive,
        complaint_category=complaint_category,
        comment=comment,
    )
    session.add(fb)
    await session.flush()
    return fb


async def get_feedback_by_user_trigger(
    session: AsyncSession,
    user_id: int,
    trigger_type: str,
    trigger_entity_id: int = 0,
) -> Optional["Feedback"]:
    from .models import Feedback

    result = await session.execute(
        select(Feedback).where(
            Feedback.user_id == user_id,
            Feedback.trigger_type == trigger_type,
            Feedback.trigger_entity_id == trigger_entity_id,
        )
    )
    return result.scalar_one_or_none()


async def get_feedback_by_id(
    session: AsyncSession, feedback_id: int
) -> Optional["Feedback"]:
    from .models import Feedback

    result = await session.execute(
        select(Feedback).where(Feedback.id == feedback_id)
    )
    return result.scalar_one_or_none()


async def update_feedback_comment(
    session: AsyncSession, feedback_id: int, comment: str
) -> bool:
    from .models import Feedback

    result = await session.execute(
        select(Feedback).where(Feedback.id == feedback_id)
    )
    fb = result.scalar_one_or_none()
    if not fb:
        return False
    fb.comment = comment
    await session.flush()
    return True


async def get_feedback_stats(
    session: AsyncSession, days: int = 30
) -> dict:
    from sqlalchemy import func
    from .models import Feedback

    from datetime import timedelta
    since = datetime.utcnow() - timedelta(days=days)

    pos = await session.execute(
        select(func.count(Feedback.id)).where(
            Feedback.created_at >= since,
            Feedback.is_positive == True,  # noqa: E712
        )
    )
    neg = await session.execute(
        select(func.count(Feedback.id)).where(
            Feedback.created_at >= since,
            Feedback.is_positive == False,  # noqa: E712
        )
    )
    complaints_result = await session.execute(
        select(Feedback.complaint_category, func.count(Feedback.id))
        .where(
            Feedback.created_at >= since,
            Feedback.is_positive == False,  # noqa: E712
            Feedback.complaint_category.isnot(None),
        )
        .group_by(Feedback.complaint_category)
    )

    return {
        "positive": pos.scalar() or 0,
        "negative": neg.scalar() or 0,
        "complaints": dict(complaints_result.all()),
    }


async def get_recent_feedback_comments(
    session: AsyncSession, limit: int = 10
) -> list:
    from .models import Feedback

    result = await session.execute(
        select(Feedback)
        .where(Feedback.comment.isnot(None))
        .order_by(Feedback.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())
```

- [ ] **Step 4: Add Feedback import to crud.py imports**

At the top of `bot/database/crud.py`, add `Feedback` to the import from `.models`:

```python
from .models import (
    ...
    Feedback,
    ...
)
```

Then remove the `from .models import Feedback` local imports inside each function above (they become unnecessary).

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_feedback.py -v`
Expected: ALL PASS (model tests + CRUD tests)

- [ ] **Step 6: Commit**

```bash
git add bot/database/crud.py tests/test_feedback.py
git commit -m "feat: add feedback CRUD functions with tests"
```

---

### Task 4: Feedback Utility Module

**Files:**
- Create: `bot/utils/feedback.py`
- Test: `tests/test_feedback.py` (add `TestFeedbackUtils` class)

- [ ] **Step 1: Write utility tests**

Append to `tests/test_feedback.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_feedback.py::TestFeedbackUtils -v`
Expected: FAIL — `ImportError: cannot import name 'build_feedback_keyboard' from 'bot.utils.feedback'`

- [ ] **Step 3: Create feedback utility module**

Create `bot/utils/feedback.py`:

```python
"""Feedback utilities for milestone-triggered user feedback."""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database import crud


async def should_show_feedback(
    session: AsyncSession,
    user_id: int,
    trigger_type: str,
    entity_id: int = 0,
) -> bool:
    existing = await crud.get_feedback_by_user_trigger(
        session, user_id, trigger_type, entity_id
    )
    return existing is None


def build_feedback_keyboard(
    trigger_type: str, entity_id: int = 0
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "👍", callback_data=f"feedback_pos_{trigger_type}_{entity_id}"
                ),
                InlineKeyboardButton(
                    "👎", callback_data=f"feedback_neg_{trigger_type}_{entity_id}"
                ),
            ]
        ]
    )


def append_feedback_row(
    existing_keyboard: InlineKeyboardMarkup,
    trigger_type: str,
    entity_id: int = 0,
) -> InlineKeyboardMarkup:
    fb_kb = build_feedback_keyboard(trigger_type, entity_id)
    rows = list(existing_keyboard.inline_keyboard) + list(fb_kb.inline_keyboard)
    return InlineKeyboardMarkup(rows)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_feedback.py::TestFeedbackUtils -v`
Expected: ALL PASS

- [ ] **Step 5: Commit**

```bash
git add bot/utils/feedback.py tests/test_feedback.py
git commit -m "feat: add feedback utility module"
```

---

### Task 5: Feedback Callback Handlers

**Files:**
- Create: `bot/handlers/feedback.py`
- Test: `tests/test_feedback.py` (add `TestFeedbackHandlers` class)

- [ ] **Step 1: Write handler tests**

Append to `tests/test_feedback.py`:

```python
from unittest.mock import AsyncMock, MagicMock, patch

from bot.handlers.feedback import (
    handle_feedback_positive,
    handle_feedback_negative,
    handle_complaint_category,
    handle_feedback_comment_accept,
    handle_feedback_comment_decline,
    handle_feedback_comment_text,
)
from bot.database.models import Feedback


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
        mock_fb = MagicMock(spec=Feedback)
        mock_fb.id = 1

        async def _gen():
            yield mock_session

        mock_get_db.return_value = _gen()

        with patch("bot.handlers.feedback.crud") as mock_crud:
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
                # Positive flow now asks for optional comment
                update.callback_query.edit_message_text.assert_called_once()

    @patch("bot.handlers.feedback.get_db")
    async def test_negative_feedback_shows_complaints(self, mock_get_db):
        mock_session = AsyncMock()
        mock_fb = MagicMock(spec=Feedback)
        mock_fb.id = 1

        async def _gen():
            yield mock_session

        mock_get_db.return_value = _gen()

        with patch("bot.handlers.feedback.crud") as mock_crud:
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
        mock_fb = MagicMock(spec=Feedback)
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_feedback.py::TestFeedbackHandlers -v`
Expected: FAIL — `ImportError: cannot import name 'handle_feedback_positive' from 'bot.handlers.feedback'`

- [ ] **Step 3: Create feedback handler module**

Create `bot/handlers/feedback.py`:

```python
"""Handlers for in-bot feedback buttons and comment flow."""

import logging
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CallbackQueryHandler, ContextTypes, MessageHandler, filters

from bot.database import crud, get_db
from bot.utils.analytics import (
    EVENT_FEEDBACK_NEGATIVE,
    EVENT_FEEDBACK_POSITIVE,
    track_event,
)
from bot.utils.constants import (
    FEEDBACK_COMPLAINT_LABELS,
    HTML_PARSE_MODE,
    MSG_FEEDBACK_ASK_COMMENT,
    MSG_FEEDBACK_COMMENT_SAVED,
    MSG_FEEDBACK_NO_THANKS,
    MSG_FEEDBACK_POSITIVE_ASK_COMMENT,
    MSG_FEEDBACK_SELECT_COMPLAINT,
    MSG_FEEDBACK_THANKS_NEGATIVE,
    MSG_FEEDBACK_THANKS_POSITIVE,
    MSG_FEEDBACK_WANT_COMMENT,
    MSG_FEEDBACK_WRITE_BUTTON,
)
from bot.utils.helpers import answer_query_safely

logger = logging.getLogger(__name__)


def _parse_feedback_callback(data: str) -> tuple:
    parts = data.split("_", 3)
    # feedback_pos_trigger_entity or feedback_neg_trigger_entity
    direction = parts[1]  # "pos" or "neg"
    rest = data[len(f"feedback_{direction}_"):]
    last_underscore = rest.rfind("_")
    trigger_type = rest[:last_underscore]
    entity_id = int(rest[last_underscore + 1:])
    return direction, trigger_type, entity_id


async def handle_feedback_positive(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    await answer_query_safely(query)

    _, trigger_type, entity_id = _parse_feedback_callback(query.data)
    telegram_id = update.effective_user.id

    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, telegram_id)
        if not user:
            return

        existing = await crud.get_feedback_by_user_trigger(
            session, user.id, trigger_type, entity_id
        )
        if existing:
            return

        await crud.create_feedback(
            session,
            user_id=user.id,
            trigger_type=trigger_type,
            trigger_entity_id=entity_id,
            is_positive=True,
        )
        await track_event(
            session,
            user_id=user.id,
            event_type=EVENT_FEEDBACK_POSITIVE,
            metadata={"trigger": trigger_type},
        )
        await session.commit()

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    MSG_FEEDBACK_WRITE_BUTTON,
                    callback_data=f"feedback_comment_{feedback_id}",
                ),
                InlineKeyboardButton(
                    MSG_FEEDBACK_NO_THANKS,
                    callback_data=f"feedback_done_pos_{feedback_id}",
                ),
            ]
        ]
    )

    try:
        await query.edit_message_text(
            MSG_FEEDBACK_POSITIVE_ASK_COMMENT,
            parse_mode=HTML_PARSE_MODE,
            reply_markup=keyboard,
        )
    except Exception:
        pass


async def handle_feedback_negative(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    await answer_query_safely(query)

    _, trigger_type, entity_id = _parse_feedback_callback(query.data)
    telegram_id = update.effective_user.id

    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, telegram_id)
        if not user:
            return

        existing = await crud.get_feedback_by_user_trigger(
            session, user.id, trigger_type, entity_id
        )
        if existing:
            return

        fb = await crud.create_feedback(
            session,
            user_id=user.id,
            trigger_type=trigger_type,
            trigger_entity_id=entity_id,
            is_positive=False,
        )
        await track_event(
            session,
            user_id=user.id,
            event_type=EVENT_FEEDBACK_NEGATIVE,
            metadata={"trigger": trigger_type},
        )
        await session.commit()
        feedback_id = fb.id

    buttons = [
        [
            InlineKeyboardButton(
                label, callback_data=f"feedback_cat_{key}_{feedback_id}"
            )
        ]
        for key, label in FEEDBACK_COMPLAINT_LABELS.items()
    ]
    keyboard = InlineKeyboardMarkup(buttons)

    try:
        await query.edit_message_text(
            MSG_FEEDBACK_SELECT_COMPLAINT,
            parse_mode=HTML_PARSE_MODE,
            reply_markup=keyboard,
        )
    except Exception:
        pass


async def handle_complaint_category(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    await answer_query_safely(query)

    # feedback_cat_{category}_{feedback_id}
    match = re.match(r"^feedback_cat_(\w+)_(\d+)$", query.data)
    if not match:
        return
    category = match.group(1)
    feedback_id = int(match.group(2))

    async for session in get_db():
        fb = await crud.get_feedback_by_id(session, feedback_id)
        if not fb:
            return
        fb.complaint_category = category
        await session.flush()
        await session.commit()

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    MSG_FEEDBACK_WRITE_BUTTON,
                    callback_data=f"feedback_comment_{feedback_id}",
                ),
                InlineKeyboardButton(
                    MSG_FEEDBACK_NO_THANKS,
                    callback_data=f"feedback_done_{feedback_id}",
                ),
            ]
        ]
    )

    try:
        await query.edit_message_text(
            MSG_FEEDBACK_WANT_COMMENT,
            parse_mode=HTML_PARSE_MODE,
            reply_markup=keyboard,
        )
    except Exception:
        pass


async def handle_feedback_comment_accept(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    await answer_query_safely(query)

    match = re.match(r"^feedback_comment_(\d+)$", query.data)
    if not match:
        return
    feedback_id = int(match.group(1))

    context.user_data["awaiting_feedback_comment"] = feedback_id

    try:
        await query.edit_message_text(
            MSG_FEEDBACK_ASK_COMMENT, parse_mode=HTML_PARSE_MODE
        )
    except Exception:
        pass


async def handle_feedback_comment_decline(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    await answer_query_safely(query)

    is_positive = "feedback_done_pos_" in query.data
    thanks_msg = MSG_FEEDBACK_THANKS_POSITIVE if is_positive else MSG_FEEDBACK_THANKS_NEGATIVE

    try:
        await query.edit_message_text(thanks_msg, parse_mode=HTML_PARSE_MODE)
    except Exception:
        pass


async def handle_feedback_comment_text(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    feedback_id = context.user_data.get("awaiting_feedback_comment")
    if not feedback_id:
        return
    context.user_data.pop("awaiting_feedback_comment", None)

    comment = update.message.text.strip()[:500]

    async for session in get_db():
        await crud.update_feedback_comment(session, feedback_id, comment)
        await session.commit()

    await update.message.reply_text(
        MSG_FEEDBACK_COMMENT_SAVED, parse_mode=HTML_PARSE_MODE
    )


# ---------------------------------------------------------------------------
# Handler objects for registration in bot/__init__.py
# ---------------------------------------------------------------------------

feedback_positive_handler = CallbackQueryHandler(
    handle_feedback_positive, pattern=r"^feedback_pos_"
)
feedback_negative_handler = CallbackQueryHandler(
    handle_feedback_negative, pattern=r"^feedback_neg_"
)
feedback_complaint_handler = CallbackQueryHandler(
    handle_complaint_category, pattern=r"^feedback_cat_"
)
feedback_comment_accept_handler = CallbackQueryHandler(
    handle_feedback_comment_accept, pattern=r"^feedback_comment_\d+$"
)
feedback_comment_decline_handler = CallbackQueryHandler(
    handle_feedback_comment_decline, pattern=r"^feedback_done_(pos_)?\d+$"
)
feedback_comment_text_handler = MessageHandler(
    filters.TEXT & ~filters.COMMAND,
    handle_feedback_comment_text,
)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_feedback.py::TestFeedbackHandlers -v`
Expected: ALL PASS

- [ ] **Step 5: Commit**

```bash
git add bot/handlers/feedback.py tests/test_feedback.py
git commit -m "feat: add feedback callback handlers"
```

---

### Task 6: Register Feedback Handlers in bot/__init__.py

**Files:**
- Modify: `bot/__init__.py`

- [ ] **Step 1: Add imports**

In `bot/__init__.py`, add after the `from bot.handlers.recurring import (...)` block (~line 169):

```python
from bot.handlers.feedback import (
    feedback_positive_handler,
    feedback_negative_handler,
    feedback_complaint_handler,
    feedback_comment_accept_handler,
    feedback_comment_decline_handler,
    feedback_comment_text_handler,
)
```

- [ ] **Step 2: Register handlers**

In `bot/__init__.py`, add feedback handlers after the recurring transaction callback handlers block (after line 385: `app.add_handler(recurring_confirm_delete_handler)`), and BEFORE the `start_callback_handler`:

```python
# Register feedback handlers
app.add_handler(feedback_positive_handler)
app.add_handler(feedback_negative_handler)
app.add_handler(feedback_complaint_handler)
app.add_handler(feedback_comment_accept_handler)
app.add_handler(feedback_comment_decline_handler)
```

Then register `feedback_comment_text_handler` immediately before `text_expense_handler` (before line 402: `app.add_handler(text_expense_handler)`). The comment handler's `handle_feedback_comment_text` checks for the `awaiting_feedback_comment` flag and returns early if not set — but since `MessageHandler(TEXT)` matches all text, it must be registered before `text_expense_handler` so it gets first shot. **Important:** the handler function returns `None` (not raising `ApplicationHandlerStop`) when the flag is not set, so the update falls through to text_expense_handler naturally. But `MessageHandler` in PTB does NOT fall through by default. To make it fall through, we need a group approach:

Instead of registering `feedback_comment_text_handler` as a standalone handler, register it in `group=1` (a separate handler group from the default group 0). This way it processes the text independently. Actually, simpler approach: **do NOT register the comment text handler as a MessageHandler at all**. Instead, check for `awaiting_feedback_comment` inside the existing `text_expense_handler` entry function, before parsing. Let me revise:

**Revised approach:** Don't register a separate `MessageHandler` for comment text. Instead, in Task 8 we'll add a check at the top of `text_expense.py`'s `text_expense_handler_fn` that intercepts text when `awaiting_feedback_comment` is set. This avoids handler ordering issues entirely.

So for this task, only register the 5 callback handlers:

```python
# Register feedback handlers (after recurring handlers, before start_callback_handler)
app.add_handler(feedback_positive_handler)
app.add_handler(feedback_negative_handler)
app.add_handler(feedback_complaint_handler)
app.add_handler(feedback_comment_accept_handler)
app.add_handler(feedback_comment_decline_handler)
```

- [ ] **Step 3: Run full test suite**

Run: `pytest -x -q`
Expected: All existing tests pass (no regressions from import/registration changes)

- [ ] **Step 4: Commit**

```bash
git add bot/__init__.py
git commit -m "feat: register feedback handlers"
```

---

### Task 7: Inject Feedback at Text Expense Milestones

**Files:**
- Modify: `bot/handlers/text_expense.py`
- Test: `tests/test_feedback.py` (add `TestFeedback10thExpense` class)

This task modifies the text expense handler to show feedback buttons when a user records their 10th expense. It also intercepts text messages when `awaiting_feedback_comment` is set.

- [ ] **Step 1: Write integration test**

Append to `tests/test_feedback.py`:

```python
class TestFeedback10thExpense:
    async def test_10th_expense_triggers_feedback(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        """After creating 10 expenses, should_show_feedback returns True for 10th_expense."""
        from bot.database.models import Expense, FamilyMember, RoleEnum
        from decimal import Decimal

        member = FamilyMember(
            user_id=test_user.id, family_id=test_family.id, role=RoleEnum.ADMIN
        )
        test_session.add(member)
        await test_session.flush()

        for i in range(10):
            expense = Expense(
                user_id=test_user.id,
                family_id=test_family.id,
                category_id=test_category.id,
                amount=Decimal("100"),
                description=f"expense {i+1}",
            )
            test_session.add(expense)
        await test_session.flush()

        count = await crud.get_user_expense_count(test_session, test_user.id)
        assert count == 10

        show = await should_show_feedback(
            test_session, test_user.id, "10th_expense"
        )
        assert show is True

    async def test_9th_expense_no_feedback(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        """Before 10th expense, count != 10 so feedback should not trigger."""
        from bot.database.models import Expense, FamilyMember, RoleEnum
        from decimal import Decimal

        member = FamilyMember(
            user_id=test_user.id, family_id=test_family.id, role=RoleEnum.ADMIN
        )
        test_session.add(member)
        await test_session.flush()

        for i in range(9):
            expense = Expense(
                user_id=test_user.id,
                family_id=test_family.id,
                category_id=test_category.id,
                amount=Decimal("100"),
                description=f"expense {i+1}",
            )
            test_session.add(expense)
        await test_session.flush()

        count = await crud.get_user_expense_count(test_session, test_user.id)
        assert count == 9
        # At 9 expenses, we should NOT show 10th_expense feedback
```

- [ ] **Step 2: Run tests to verify they pass** (these just test existing functions)

Run: `pytest tests/test_feedback.py::TestFeedback10thExpense -v`
Expected: PASS

- [ ] **Step 3: Modify text_expense.py — add comment interception and 10th-expense feedback**

In `bot/handlers/text_expense.py`, add imports:

```python
from bot.utils.feedback import build_feedback_keyboard, should_show_feedback
from bot.utils.constants import FEEDBACK_TRIGGER_10TH_EXPENSE, MSG_FEEDBACK_10TH_EXPENSE
from bot.handlers.feedback import handle_feedback_comment_text
```

Find the `_save_and_respond` function (the one that calls `await update.message.reply_text(msg, ...)`). There are two places where text expenses are saved — the direct save path (~line 220) and the family-selection callback path (~line 380). In both places, after the line that checks for first expense celebration, add a check for 10th expense:

After the block:
```python
    # Check if this is the user's first expense
    if not parsed.is_income:
        expense_count = await crud.get_user_expense_count(session, user_id)
        if expense_count == 1:
            ...
```

Add:
```python
    # Check if this is the user's 10th expense — show feedback
    feedback_keyboard = None
    if not parsed.is_income:
        expense_count_for_feedback = await crud.get_user_expense_count(session, user_id)
        if expense_count_for_feedback == 10:
            if await should_show_feedback(session, user_id, FEEDBACK_TRIGGER_10TH_EXPENSE):
                feedback_keyboard = build_feedback_keyboard(FEEDBACK_TRIGGER_10TH_EXPENSE)
                msg += MSG_FEEDBACK_10TH_EXPENSE
```

Then modify the `reply_text` call to include `reply_markup=feedback_keyboard` when it's set:

```python
    await update.message.reply_text(
        msg, parse_mode=HTML_PARSE_MODE, reply_markup=feedback_keyboard
    )
```

Note: The existing `reply_text` call at ~line 220 does not have a `reply_markup`, so adding one when `feedback_keyboard` is not None is safe. When `feedback_keyboard` is None, PTB treats `reply_markup=None` as no keyboard.

Also, at the top of the main `text_expense_handler_fn` function, add a check for the feedback comment flow:

```python
async def text_expense_handler_fn(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Intercept text if awaiting a feedback comment
    if context.user_data.get("awaiting_feedback_comment"):
        await handle_feedback_comment_text(update, context)
        return
    # ... rest of existing handler
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_feedback.py -v && pytest tests/test_text_parser.py -v`
Expected: ALL PASS

- [ ] **Step 5: Commit**

```bash
git add bot/handlers/text_expense.py tests/test_feedback.py
git commit -m "feat: inject feedback at 10th text expense"
```

---

### Task 8: Inject Feedback at Button Expense Milestone

**Files:**
- Modify: `bot/handlers/expenses.py`

- [ ] **Step 1: Add imports to expenses.py**

Add to the imports:

```python
from bot.utils.feedback import append_feedback_row, should_show_feedback
from bot.utils.constants import FEEDBACK_TRIGGER_10TH_EXPENSE, MSG_FEEDBACK_10TH_EXPENSE
```

- [ ] **Step 2: Inject feedback at 10th expense**

In `bot/handlers/expenses.py`, find the section after the first-expense check (~line 1418) where it builds the `reply_markup`. In the `else` branch (not first expense), after `reply_markup = get_add_another_keyboard()` (~line 1434), add:

```python
        # Check if 10th expense — show feedback
        if expense_count == 10:
            async for session in get_db():
                if await should_show_feedback(session, user.id, FEEDBACK_TRIGGER_10TH_EXPENSE):
                    reply_markup = append_feedback_row(reply_markup, FEEDBACK_TRIGGER_10TH_EXPENSE)
                    message += MSG_FEEDBACK_10TH_EXPENSE
```

Note: `expense_count` is already computed on line 1408 from the existing first-expense check, so reuse it.

- [ ] **Step 3: Run tests**

Run: `pytest -x -q`
Expected: ALL PASS

- [ ] **Step 4: Commit**

```bash
git add bot/handlers/expenses.py
git commit -m "feat: inject feedback at 10th button expense"
```

---

### Task 9: Inject Feedback at Goal Completion

**Files:**
- Modify: `bot/handlers/goals.py`

- [ ] **Step 1: Add imports**

Add to the imports in `bot/handlers/goals.py`:

```python
from bot.utils.feedback import append_feedback_row, should_show_feedback
from bot.utils.constants import FEEDBACK_TRIGGER_GOAL_COMPLETED
```

- [ ] **Step 2: Inject feedback at goal completion**

In `bot/handlers/goals.py`, find the deposit completion section (~line 713-733). In the `if completed:` branch, after building the keyboard (~line 728), add:

```python
        if completed:
            bar = format_progress_bar(...)
            text = MSG_GOAL_COMPLETED.format(...)

            buttons = [
                [("◀️ К цели", f"goal_{goal_id}"), HOME_BUTTON],
            ]
            keyboard = build_inline_keyboard(buttons)

            # Add feedback buttons for goal completion
            if await should_show_feedback(
                session, user_id, FEEDBACK_TRIGGER_GOAL_COMPLETED, entity_id=goal_id
            ):
                keyboard = append_feedback_row(
                    keyboard, FEEDBACK_TRIGGER_GOAL_COMPLETED, entity_id=goal_id
                )
```

Note: The session is already available here (inside `async for session in get_db()` block). The `user_id` variable is already set. The `goal_id` is also already set.

Wait — looking at the code more carefully, the `session` context is already closed by line 711 (`await session.commit()`). The `reply_text` is outside the `async for session` block. So we need to check feedback inside the session block. Let me look at this more carefully.

Looking at lines 695-736 in goals.py: the `async for session in get_db()` block runs from roughly line 683 to line 710 (with `await session.commit()` on line 711). The message building and reply_text happen after the session block.

To fix: we need to query `should_show_feedback` INSIDE the session block and store the result. Then use it when building the keyboard.

```python
        # Inside the session block, after commit:
        show_goal_feedback = False
        if completed:
            show_goal_feedback = await should_show_feedback(
                session, user_id, FEEDBACK_TRIGGER_GOAL_COMPLETED, entity_id=goal_id
            )

        await session.commit()

    # Outside session block, when building the keyboard:
    if completed:
        ...
        keyboard = build_inline_keyboard(buttons)
        if show_goal_feedback:
            keyboard = append_feedback_row(
                keyboard, FEEDBACK_TRIGGER_GOAL_COMPLETED, entity_id=goal_id
            )
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/test_goals.py -v && pytest tests/test_feedback.py -v`
Expected: ALL PASS

- [ ] **Step 4: Commit**

```bash
git add bot/handlers/goals.py
git commit -m "feat: inject feedback at goal completion"
```

---

### Task 10: Inject Feedback at First Budget Alert

**Files:**
- Modify: `bot/utils/budget_checker.py`

- [ ] **Step 1: Add imports**

Add to the imports in `bot/utils/budget_checker.py`:

```python
from bot.utils.feedback import build_feedback_keyboard, should_show_feedback
from bot.utils.constants import FEEDBACK_TRIGGER_BUDGET_ALERT
```

- [ ] **Step 2: Inject feedback after budget alert**

In `bot/utils/budget_checker.py`, inside the `for user, _fm in members:` loop (~line 83), after the `await bot.send_message(...)` call on line 85-87, add feedback check:

```python
            try:
                await bot.send_message(
                    chat_id=user.telegram_id, text=text, parse_mode=HTML_PARSE_MODE
                )
                await crud.record_budget_notification(
                    session, limit.id, user.id, year_month, threshold, total
                )
                await track_event(session, user_id=user.id, event_type=event_type)

                # Show feedback buttons on first budget alert for this user
                if await should_show_feedback(
                    session, user.id, FEEDBACK_TRIGGER_BUDGET_ALERT
                ):
                    fb_keyboard = build_feedback_keyboard(FEEDBACK_TRIGGER_BUDGET_ALERT)
                    await bot.send_message(
                        chat_id=user.telegram_id,
                        text="💬 Полезно ли оповещение о лимите? Оцени!",
                        parse_mode=HTML_PARSE_MODE,
                        reply_markup=fb_keyboard,
                    )
```

Note: We send feedback as a SEPARATE message because the budget alert is sent to all family members and we don't want to modify the alert message structure. Also, budget alerts are sent via `bot.send_message` (not `reply_text`), so we can't easily append buttons to the existing message without refactoring the loop.

Also add the new message constant to `bot/utils/constants.py`:

```python
MSG_FEEDBACK_BUDGET_ALERT = "💬 Полезно ли оповещение о лимите? Оцени!"
```

And use `MSG_FEEDBACK_BUDGET_ALERT` instead of the inline string.

- [ ] **Step 3: Run tests**

Run: `pytest tests/test_budget_limits.py -v && pytest tests/test_feedback.py -v`
Expected: ALL PASS

- [ ] **Step 4: Commit**

```bash
git add bot/utils/budget_checker.py bot/utils/constants.py
git commit -m "feat: inject feedback at first budget alert"
```

---

### Task 11: Inject Feedback at First Scan Completion

**Files:**
- Modify: `bot/handlers/screenshot.py`

- [ ] **Step 1: Add imports**

Add to the imports in `bot/handlers/screenshot.py`:

```python
from bot.utils.feedback import append_feedback_row, should_show_feedback
from bot.utils.constants import FEEDBACK_TRIGGER_FIRST_SCAN
from bot.utils.analytics import EVENT_SCAN_RECEIPT, track_event
```

- [ ] **Step 2: Inject feedback at scan summary**

In `bot/handlers/screenshot.py`, find the `_build_summary` function (~line 735). This function returns a `(text, keyboard)` tuple. It's called from `_show_summary_msg` on line 729.

Modify `_show_summary_msg` to check for first scan and append feedback:

```python
async def _show_summary_msg(message, context: ContextTypes.DEFAULT_TYPE) -> int:
    scan_data = ScanData.from_context(context)
    text, keyboard = _build_summary(scan_data)

    # Check if this is user's first scan — show feedback
    user_id = context.user_data.get("user_id")
    if user_id and scan_data.saved_count > 0:
        async for session in get_db():
            if await should_show_feedback(
                session, user_id, FEEDBACK_TRIGGER_FIRST_SCAN
            ):
                keyboard = append_feedback_row(keyboard, FEEDBACK_TRIGGER_FIRST_SCAN)

    await message.edit_text(text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard)
    scan_data.clear_from_context(context)
    return ConversationHandler.END
```

We need to add `from bot.database import get_db` to the imports if not already present.

- [ ] **Step 3: Run tests**

Run: `pytest tests/test_screenshot.py -v && pytest tests/test_feedback.py -v`
Expected: ALL PASS

- [ ] **Step 4: Commit**

```bash
git add bot/handlers/screenshot.py
git commit -m "feat: inject feedback at first scan completion"
```

---

### Task 12: Admin Bot /feedback Command

**Files:**
- Modify: `admin_bot.py`
- Test: `tests/test_feedback.py` (add `TestAdminFeedbackCommand` class)

- [ ] **Step 1: Write test**

Append to `tests/test_feedback.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it passes** (it uses CRUD from Task 3)

Run: `pytest tests/test_feedback.py::TestAdminFeedbackStats -v`
Expected: PASS

- [ ] **Step 3: Add /feedback command to admin_bot.py**

In `admin_bot.py`, add the feedback command function (after the `analytics_command` function, ~line 890):

```python
async def feedback_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show feedback statistics."""
    if await _deny_if_not_admin(update):
        return

    from bot.utils.constants import FEEDBACK_COMPLAINT_LABELS

    lines = ["📊 <b>Feedback Report</b>\n"]

    async for session in get_db():
        stats_7 = await crud.get_feedback_stats(session, days=7)
        stats_30 = await crud.get_feedback_stats(session, days=30)

        total_7 = stats_7["positive"] + stats_7["negative"]
        pct_7 = int(stats_7["positive"] / total_7 * 100) if total_7 else 0
        total_30 = stats_30["positive"] + stats_30["negative"]
        pct_30 = int(stats_30["positive"] / total_30 * 100) if total_30 else 0

        lines.append(f"📅 <b>Last 7 days:</b>")
        lines.append(f"  👍 {stats_7['positive']} | 👎 {stats_7['negative']} ({pct_7}% positive)")
        lines.append("")
        lines.append(f"📅 <b>Last 30 days:</b>")
        lines.append(f"  👍 {stats_30['positive']} | 👎 {stats_30['negative']} ({pct_30}% positive)")

        if stats_30["complaints"]:
            lines.append("")
            lines.append("😕 <b>Top complaints (30d):</b>")
            for key, count in sorted(
                stats_30["complaints"].items(), key=lambda x: x[1], reverse=True
            ):
                label = FEEDBACK_COMPLAINT_LABELS.get(key, key)
                lines.append(f"  {label}: {count}")

        comments = await crud.get_recent_feedback_comments(session, limit=10)
        if comments:
            lines.append("")
            lines.append("💬 <b>Recent comments:</b>")
            for c in comments:
                date_str = c.created_at.strftime("%Y-%m-%d")
                user_id = c.user_id
                comment_text = html.escape(c.comment[:100])
                lines.append(f"  • [{date_str}] User {user_id}: \"{comment_text}\"")

    text = "\n".join(lines)
    await update.effective_message.reply_text(text, parse_mode=ParseMode.HTML)
```

- [ ] **Step 4: Register the command handler**

In `admin_bot.py` `AdminBotRunner.setup()` method, add after the analytics command registration (~line 867):

```python
self.application.add_handler(CommandHandler("feedback", feedback_command))
```

- [ ] **Step 5: Run tests**

Run: `pytest tests/test_feedback.py -v`
Expected: ALL PASS

- [ ] **Step 6: Commit**

```bash
git add admin_bot.py tests/test_feedback.py
git commit -m "feat: add /feedback admin command"
```

---

### Task 13: Final Integration Test and Cleanup

**Files:**
- Test: `tests/test_feedback.py` (verify all tests)

- [ ] **Step 1: Run full test suite**

Run: `pytest -v`
Expected: ALL tests pass (existing 310 + new feedback tests)

- [ ] **Step 2: Run linter and formatter**

Run: `make format && make lint`
Expected: No errors

- [ ] **Step 3: Update PROJECT_PLAN.md**

In `docs/PROJECT_PLAN.md`, update the in-bot feedback item (~line 128):

Change:
```
- [ ] [MEDIUM] [Designer] [KPI: UX] In-bot feedback: thumbs-up/down after key actions, monthly NPS micro-survey
      Status: not started
```
To:
```
- [x] [MEDIUM] [Designer] [KPI: UX] In-bot feedback: thumbs-up/down after key milestones
      Status: DONE (2026-05-28)
```

Also update the "Next action" line (~line 8) to point to the next task.

- [ ] **Step 4: Commit everything**

```bash
git add docs/PROJECT_PLAN.md
git commit -m "docs: mark in-bot feedback as complete in project plan"
```

- [ ] **Step 5: Run Alembic upgrade to verify migration**

Run: `make upgrade`
Expected: Migration applies cleanly

---

## Summary

| Task | Description | Files | Tests |
|------|-------------|-------|-------|
| 1 | Feedback model + migration | models.py, migration | 3 model tests |
| 2 | Constants + analytics events | constants.py, analytics.py | — |
| 3 | CRUD functions | crud.py | 7 CRUD tests |
| 4 | Feedback utility module | utils/feedback.py | 5 utility tests |
| 5 | Callback handlers | handlers/feedback.py | 4 handler tests |
| 6 | Register handlers | __init__.py | — (run full suite) |
| 7 | 10th text expense injection | text_expense.py | 2 integration tests |
| 8 | 10th button expense injection | expenses.py | — (run full suite) |
| 9 | Goal completion injection | goals.py | — (run full suite) |
| 10 | Budget alert injection | budget_checker.py | — (run full suite) |
| 11 | First scan injection | screenshot.py | — (run full suite) |
| 12 | Admin /feedback command | admin_bot.py | 1 stats test |
| 13 | Integration test + cleanup | PROJECT_PLAN.md | full suite |
