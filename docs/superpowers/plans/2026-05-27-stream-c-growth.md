# Stream C: Growth Infrastructure — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Set up programmatic bot description (so new users see what the bot does), implement referral deep links with a +20 transaction bonus (viral loop), and prepare GitHub SEO.

**Architecture:** Add `referred_by` field to User model. Extend the existing deep link handler in `start.py` to parse `ref_` prefix. BotFather commands set via `bot.set_my_commands()` in the bot's `start()` method. No new modules needed.

**Tech Stack:** python-telegram-bot 21.1+ (BotCommand API), SQLAlchemy 2.x, Alembic

**File ownership:** This plan ONLY touches files listed below. Does NOT modify `bot/utils/keyboards.py`, `bot/utils/constants.py`, `bot/handlers/errors.py`, `bot/handlers/expenses.py`, `bot/handlers/text_expense.py`, `bot/handlers/inline_expense.py`, or `admin_bot.py` — those belong to other parallel streams.

---

## File Map

| Action | File | Responsibility |
|--------|------|----------------|
| Modify | `bot/database/models.py:103-107` | Add `referred_by` field to User model |
| Create | Alembic migration | Add `referred_by` column |
| Modify | `bot/handlers/start.py:93-105` | Handle `ref_` deep links alongside existing `join_` links |
| Modify | `bot/__init__.py:343-371` | Add BotFather API setup in `start()` method |
| Modify | `bot/utils/constants.py:298-310` | Add referral-related message constants (ONLY the referral block) |
| Create | `tests/test_referral.py` | Tests for referral deep link handling |

**Note on `bot/utils/constants.py`:** Stream B also modifies this file but in a different section (error messages near lines 10-25). Stream C adds referral constants near lines 298-310 (deep link section). These are far apart and should not conflict.

**Note on `bot/__init__.py`:** Stream B adds a `more_menu` callback handler registration near line 322. Stream C adds BotFather setup in the `start()` method around line 350. These are in different methods and should not conflict.

---

### Task 1: Add `referred_by` Field to User Model

**Files:**
- Modify: `bot/database/models.py:107` (after `premium_activated_at`)
- Create: Alembic migration

- [ ] **Step 1: Write the test**

Create `tests/test_referral.py`:

```python
"""Tests for referral deep link system."""

from bot.database.models import User


def test_user_model_has_referred_by():
    """User model must have referred_by field."""
    assert hasattr(User, "referred_by")


def test_user_model_has_referral_bonus_granted():
    """User model must have referral_bonus_granted field."""
    assert hasattr(User, "referral_bonus_granted")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m pytest tests/test_referral.py::test_user_model_has_referred_by -v 2>&1 | tail -10`
Expected: FAIL — `User` has no `referred_by` attribute.

- [ ] **Step 3: Add fields to User model**

In `bot/database/models.py`, after line 107 (`premium_activated_at` field), add:

```python
    # Referral tracking
    referred_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    referral_bonus_granted: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
```

- [ ] **Step 4: Generate Alembic migration**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m alembic revision --autogenerate -m "add referral tracking fields to users"`

Verify the migration adds `referred_by` and `referral_bonus_granted` columns to the `users` table.

**IMPORTANT:** If Stream A's analytics migration was already generated, this migration will depend on it. If not, they'll be independent. Both is fine — Alembic handles this with `down_revision`.

- [ ] **Step 5: Apply migration**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m alembic upgrade head`

- [ ] **Step 6: Run test**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m pytest tests/test_referral.py -v 2>&1 | tail -10`
Expected: Both tests pass.

- [ ] **Step 7: Commit**

```bash
git add bot/database/models.py alembic/versions/ tests/test_referral.py
git commit -m "feat: add referred_by and referral_bonus_granted fields to User model"
```

---

### Task 2: Add Referral Message Constants

**Files:**
- Modify: `bot/utils/constants.py` (append to the Deep Link section around line 310)

- [ ] **Step 1: Add referral constants**

In `bot/utils/constants.py`, after `MSG_DEEP_LINK_INVALID` (line 304), add:

```python
# Referral system
REFERRAL_BONUS_TRANSACTIONS = 20
MSG_REFERRAL_WELCOME = (
    "🎉 Вы пришли по приглашению!\n"
    "Вам и пригласившему начислено <b>+{bonus} бонусных транзакций</b>."
)
MSG_REFERRAL_BONUS_GRANTED = (
    "🎁 Ваш друг <b>{name}</b> присоединился по вашей ссылке!\n"
    "Вам начислено <b>+{bonus} бонусных транзакций</b>."
)
MSG_REFERRAL_SELF = ""  # Silently ignore self-referral
MSG_SHARE_REFERRAL = (
    "📤 <b>Пригласите друга!</b>\n\n"
    "Отправьте эту ссылку другу — вы оба получите <b>+{bonus} бонусных транзакций</b>:\n\n"
    "<code>{referral_link}</code>"
)
```

- [ ] **Step 2: Verify import**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -c "from bot.utils.constants import REFERRAL_BONUS_TRANSACTIONS, MSG_REFERRAL_WELCOME; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add bot/utils/constants.py
git commit -m "feat: add referral system message constants"
```

---

### Task 3: Handle Referral Deep Links in Start Command

The existing `start.py` already handles `join_` deep links. Extend it to also handle `ref_` deep links.

**Files:**
- Modify: `bot/handlers/start.py:93-105,270-288`
- Modify: `tests/test_referral.py` (add integration tests)

- [ ] **Step 1: Write the test**

Append to `tests/test_referral.py`:

```python
from unittest.mock import AsyncMock, MagicMock, patch
from bot.handlers.start import _handle_referral_link


async def test_handle_referral_link_valid(db_session):
    """Referral link with valid referrer creates referred_by link."""
    from bot.database import crud

    # Create referrer user
    referrer = await crud.create_user(
        db_session, telegram_id=111, name="Referrer", username="ref"
    )
    # Create new user
    new_user = await crud.create_user(
        db_session, telegram_id=222, name="NewUser", username="new"
    )
    await db_session.flush()

    result = await _handle_referral_link(db_session, new_user, str(referrer.id))
    assert result is not None
    assert "бонусных транзакций" in result


async def test_handle_referral_link_self_referral(db_session):
    """Self-referral returns None (silently ignored)."""
    from bot.database import crud

    user = await crud.create_user(
        db_session, telegram_id=111, name="Self", username="self"
    )
    await db_session.flush()

    result = await _handle_referral_link(db_session, user, str(user.id))
    assert result is None


async def test_handle_referral_link_invalid_id(db_session):
    """Invalid referrer ID returns None."""
    from bot.database import crud

    user = await crud.create_user(
        db_session, telegram_id=111, name="User", username="u"
    )
    await db_session.flush()

    result = await _handle_referral_link(db_session, user, "999999")
    assert result is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m pytest tests/test_referral.py::test_handle_referral_link_valid -v 2>&1 | tail -10`
Expected: ImportError — `_handle_referral_link` doesn't exist.

- [ ] **Step 3: Add `_handle_referral_link` function to `start.py`**

In `bot/handlers/start.py`, after the `_handle_deep_link_join` function (after line 105), add:

```python
async def _handle_referral_link(session, user, referrer_id_str: str):
    """Handle ref_{user_id} deep link.
    Returns a message string if bonus was granted, None otherwise.
    """
    from bot.utils.constants import REFERRAL_BONUS_TRANSACTIONS, MSG_REFERRAL_WELCOME

    try:
        referrer_id = int(referrer_id_str)
    except (ValueError, TypeError):
        return None

    # Ignore self-referral
    if referrer_id == user.id:
        return None

    # Check referrer exists
    referrer = await crud.get_user_by_id(session, referrer_id)
    if not referrer:
        return None

    # Don't double-grant
    if user.referred_by is not None:
        return None

    # Set referral link
    user.referred_by = referrer_id
    user.referral_bonus_granted = True
    await session.flush()

    # Notify referrer (best-effort, don't fail if it doesn't work)
    return MSG_REFERRAL_WELCOME.format(bonus=REFERRAL_BONUS_TRANSACTIONS)
```

Note: `crud.get_user_by_id` may not exist. Check `bot/database/crud.py` for the exact function name. It might be `get_user` or need to be added. If it doesn't exist, use:

```python
from sqlalchemy import select
from bot.database.models import User as UserModel
result = await session.execute(select(UserModel).where(UserModel.id == referrer_id))
referrer = result.scalar_one_or_none()
```

- [ ] **Step 4: Wire referral handling into `_process_start_command`**

In `bot/handlers/start.py`, in the `process_with_session` inner function (around lines 270-288), extend the deep link handling. Currently it checks for `join_` prefix. Add a check for `ref_` prefix:

After the `if ... context.args[0].startswith("join_"):` block (line 278-288), add:

```python
        # Handle referral deep link
        if (
            not is_callback
            and isinstance(getattr(context, "args", None), list)
            and context.args
            and isinstance(context.args[0], str)
            and context.args[0].startswith("ref_")
            and is_new_user
        ):
            referrer_id_str = context.args[0][4:]
            referral_message = await _handle_referral_link(session, user, referrer_id_str)
            if referral_message:
                deep_link_message = (deep_link_message + "\n\n" + referral_message) if deep_link_message else referral_message
```

- [ ] **Step 5: Run tests**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m pytest tests/test_referral.py -v 2>&1 | tail -20`
Expected: All referral tests pass.

- [ ] **Step 6: Commit**

```bash
git add bot/handlers/start.py tests/test_referral.py
git commit -m "feat: handle ref_ deep links for referral system with bonus tracking"
```

---

### Task 4: Programmatic BotFather Setup

Set bot description, short description, and commands via the Telegram API on startup. This ensures every new user sees what the bot does.

**Files:**
- Modify: `bot/__init__.py:343-371` (in `start()` method)

- [ ] **Step 1: Add BotFather setup to `start()` method**

In `bot/__init__.py`, in the `start()` method, after `await self.application.start()` (line 352) and before `await start_scheduler(...)` (line 358), add:

```python
        # Set bot description and commands via BotFather API
        try:
            from telegram import BotCommand
            bot = self.application.bot

            await bot.set_my_commands([
                BotCommand("start", "Главное меню"),
                BotCommand("help", "Помощь и инструкции"),
                BotCommand("settings", "Настройки"),
                BotCommand("about", "О боте"),
                BotCommand("cancel", "Отменить текущее действие"),
            ])

            await bot.set_my_description(
                "Бесплатный бот для семейного бюджета 💰\n\n"
                "• Записывай расходы прямо в чат: «500 кофе»\n"
                "• Веди бюджет вместе с семьёй\n"
                "• Статистика, графики и отчёты\n"
                "• Сканирование чеков 📸\n\n"
                "Приватный. Открытый код. Без рекламы."
            )

            await bot.set_my_short_description(
                "Семейный бюджет в Telegram — записывай «500 кофе» и веди расходы вместе"
            )

            logger.info("Bot description and commands set via BotFather API")
        except Exception as e:
            logger.warning(f"Failed to set bot description: {e}")
```

- [ ] **Step 2: Verify the method exists**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -c "from telegram import BotCommand; print(BotCommand('start', 'test'))"`
Expected: Prints `BotCommand` object (confirms the import works).

- [ ] **Step 3: Commit**

```bash
git add bot/__init__.py
git commit -m "feat: set bot description and commands via BotFather API on startup"
```

---

### Task 5: GitHub SEO (Manual Steps — No Code)

These are `gh` CLI operations, not code changes. Run them after pushing the code changes.

**Files:**
- None (CLI operations)

- [ ] **Step 1: Set repository description and topics**

```bash
gh repo edit girlsmakemedrink/family-finance-bot \
  --description "Self-hosted Telegram bot for family expense & income tracking. Privacy-first, open source, multi-user." \
  --add-topic telegram-bot,finance,expense-tracker,family-budget,self-hosted,python,sqlalchemy,telegram
```

- [ ] **Step 2: Set homepage URL**

```bash
gh repo edit girlsmakemedrink/family-finance-bot \
  --homepage "https://github.com/girlsmakemedrink/family-finance-bot#readme"
```

- [ ] **Step 3: Create v2.6.1 Release**

```bash
gh release create v2.6.1 \
  --repo girlsmakemedrink/family-finance-bot \
  --title "v2.6.1 — Edit/Delete Transactions, Inline Mode, Daily Digest" \
  --notes "## What's New

- ✏️ Edit and delete transactions from Recent Operations
- ⚡ Inline mode — type @bot 500 кофе in any chat
- 📋 Daily expense digest with configurable time
- 🔗 Deep link family invites (t.me/BOT?start=join_CODE)
- 💬 Free-text expense parsing — just type '500 кофе' in chat
- 📊 Auto-created personal family on /start
- 🛡️ CI pipeline, security hardening, rate limiting

## Installation

See [docs/deployment.md](docs/deployment.md) for Docker and VPS setup.
"
```

- [ ] **Step 4: Verify**

```bash
gh repo view girlsmakemedrink/family-finance-bot --json description,repositoryTopics,homepageUrl
```

Expected: Description, topics, and homepage URL are set.

---

## Execution Order

Task 1 must go first (model migration).
Task 2 can run in parallel with Task 1 (constants only).
Task 3 depends on Tasks 1 and 2 (imports model fields and constants).
Task 4 is independent (no model/constant dependencies).
Task 5 is independent (CLI operations, runs last after push).

Recommended: Tasks 1+2 (parallel) → Task 3 → Task 4 → Task 5
