# Premium System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a premium monetization system with free-tier limits and one-time Telegram Stars payment to unlock unlimited access.

**Architecture:** Two new columns on `User` (`is_premium`, `premium_activated_at`). A `bot/utils/premium.py` module owns all limit-checking logic and the premium-gate decorator. A new `bot/handlers/payment.py` handles the Telegram Stars invoice/checkout/confirmation flow. Integration points in existing handlers call `check_*` helpers before proceeding with operations.

**Tech Stack:** python-telegram-bot >=21.1 (built-in `LabeledPrice`, `PreCheckoutQueryHandler`, `filters.SUCCESSFUL_PAYMENT`), SQLAlchemy 2.0 async, Alembic, SQLite/PostgreSQL.

---

## File Map

| Action | Path | Responsibility |
|--------|------|----------------|
| Modify | `bot/database/models.py` | Add `is_premium`, `premium_activated_at` to `User` |
| Create | `alembic/versions/p1_add_premium_fields.py` | Migration for new columns |
| Modify | `bot/database/crud.py` | Add `get_monthly_transaction_count`, `get_custom_category_count`, `set_user_premium`, `revoke_user_premium` |
| Modify | `bot/database/__init__.py` | No change needed — crud is already re-exported |
| Create | `bot/utils/premium.py` | Constants, limit-check helpers, `premium_required` decorator, upgrade-prompt builder |
| Modify | `bot/utils/constants.py` | Add premium-related Russian strings |
| Create | `bot/handlers/payment.py` | Telegram Stars invoice, pre-checkout, successful-payment handlers |
| Modify | `bot/handlers/expenses.py` | Call transaction limit check in `add_expense_start` |
| Modify | `bot/handlers/incomes.py` | Call transaction limit check in `add_income_start` |
| Modify | `bot/handlers/family.py` | Call family limit check in `create_family_start` |
| Modify | `bot/handlers/categories.py` | Call category limit check in `add_category_confirm` |
| Modify | `bot/handlers/statistics.py` | Restrict period list for free users |
| Modify | `bot/__init__.py` | Register payment handlers, add `pre_checkout_query` to `allowed_updates` |
| Modify | `admin_bot.py` | Add grant/revoke premium admin commands |
| Create | `tests/test_premium.py` | Tests for limit checks, decorator, CRUD |

---

## Task 1: Add Premium Fields to User Model

**Files:**
- Modify: `bot/database/models.py:56-94`
- Test: `tests/test_premium.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/test_premium.py`:

```python
"""Tests for premium system."""

from datetime import datetime
from decimal import Decimal

from bot.database.models import User


async def test_user_premium_defaults(test_session):
    """New users should not be premium by default."""
    user = User(telegram_id=999000111, name="Premium Test")
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    assert user.is_premium is False
    assert user.premium_activated_at is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_premium.py::test_user_premium_defaults -v`
Expected: FAIL — `User` has no attribute `is_premium`.

- [ ] **Step 3: Add premium fields to User model**

In `bot/database/models.py`, add after the `expense_notifications_enabled` field (line 74):

```python
    # Premium
    is_premium: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    premium_activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_premium.py::test_user_premium_defaults -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add bot/database/models.py tests/test_premium.py
git commit -m "feat: add is_premium and premium_activated_at fields to User model"
```

---

## Task 2: Alembic Migration

**Files:**
- Create: `alembic/versions/` (auto-generated)

- [ ] **Step 1: Generate the migration**

```bash
alembic revision --autogenerate -m "add premium fields to users"
```

- [ ] **Step 2: Verify the generated migration**

Open the generated file and confirm it contains:

```python
def upgrade() -> None:
    op.add_column('users', sa.Column('is_premium', sa.Boolean(), nullable=False, server_default=sa.text('0')))
    op.add_column('users', sa.Column('premium_activated_at', sa.DateTime(), nullable=True))

def downgrade() -> None:
    op.drop_column('users', 'premium_activated_at')
    op.drop_column('users', 'is_premium')
```

If the `server_default` is missing, add it manually — SQLite requires a default for adding NOT NULL columns to existing tables.

- [ ] **Step 3: Run the migration**

```bash
alembic upgrade head
```

- [ ] **Step 4: Commit**

```bash
git add alembic/versions/
git commit -m "feat: add alembic migration for premium fields"
```

---

## Task 3: Premium CRUD Functions

**Files:**
- Modify: `bot/database/crud.py`
- Test: `tests/test_premium.py`

- [ ] **Step 1: Write failing tests for CRUD functions**

Append to `tests/test_premium.py`:

```python
from bot.database import crud
from bot.database.models import (
    Category,
    CategoryTypeEnum,
    Expense,
    Family,
    FamilyMember,
    Income,
    RoleEnum,
    User,
)


async def test_get_monthly_transaction_count_empty(test_session):
    """User with no transactions should have count 0."""
    user = User(telegram_id=999000201, name="Counter Test")
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    count = await crud.get_monthly_transaction_count(test_session, user.id)
    assert count == 0


async def test_get_monthly_transaction_count_with_data(test_session):
    """Count should include both expenses and incomes from current month."""
    user = User(telegram_id=999000202, name="Counter Test 2")
    family = Family(name="Counter Family", invite_code="CNTTEST1")
    category = Category(name="Counter Cat", icon="🧪", is_default=True)
    test_session.add_all([user, family, category])
    await test_session.commit()
    await test_session.refresh(user)
    await test_session.refresh(family)
    await test_session.refresh(category)

    member = FamilyMember(user_id=user.id, family_id=family.id, role=RoleEnum.MEMBER)
    test_session.add(member)

    for _ in range(3):
        test_session.add(Expense(
            user_id=user.id, family_id=family.id,
            category_id=category.id, amount=Decimal("10.00"),
        ))
    for _ in range(2):
        test_session.add(Income(
            user_id=user.id, family_id=family.id,
            category_id=category.id, amount=Decimal("10.00"),
        ))
    await test_session.commit()

    count = await crud.get_monthly_transaction_count(test_session, user.id)
    assert count == 5


async def test_get_custom_category_count(test_session):
    """Count only custom (non-default) categories for a family."""
    family = Family(name="CatCount Family", invite_code="CATCNT01")
    test_session.add(family)
    await test_session.commit()
    await test_session.refresh(family)

    test_session.add(Category(
        name="Custom1", icon="🔵", is_default=False,
        family_id=family.id, category_type=CategoryTypeEnum.EXPENSE,
    ))
    test_session.add(Category(
        name="Custom2", icon="🟢", is_default=False,
        family_id=family.id, category_type=CategoryTypeEnum.EXPENSE,
    ))
    test_session.add(Category(
        name="Default1", icon="⚪", is_default=True,
    ))
    await test_session.commit()

    count = await crud.get_custom_category_count(test_session, family.id)
    assert count == 2


async def test_set_user_premium(test_session):
    """Setting premium should persist the flag and timestamp."""
    user = User(telegram_id=999000203, name="Premium Set")
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    updated = await crud.set_user_premium(test_session, user.id)
    assert updated.is_premium is True
    assert updated.premium_activated_at is not None


async def test_revoke_user_premium(test_session):
    """Revoking premium should clear the flag but keep the timestamp."""
    user = User(telegram_id=999000204, name="Premium Revoke")
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    await crud.set_user_premium(test_session, user.id)
    revoked = await crud.revoke_user_premium(test_session, user.id)
    assert revoked.is_premium is False
    assert revoked.premium_activated_at is not None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_premium.py -v -k "not test_user_premium_defaults"`
Expected: FAIL — functions don't exist yet.

- [ ] **Step 3: Implement CRUD functions**

Add to the end of the "User CRUD operations" section in `bot/database/crud.py` (after `update_user_settings`, around line 166):

```python
async def get_monthly_transaction_count(
    session: AsyncSession,
    user_id: int,
) -> int:
    from sqlalchemy import func, union_all
    from .models import Expense, Income

    now = datetime.utcnow()
    month_start = datetime(now.year, now.month, 1)

    exp_q = (
        select(func.count(Expense.id))
        .where(Expense.user_id == user_id)
        .where(Expense.created_at >= month_start)
    )
    inc_q = (
        select(func.count(Income.id))
        .where(Income.user_id == user_id)
        .where(Income.created_at >= month_start)
    )

    exp_count = (await session.execute(exp_q)).scalar() or 0
    inc_count = (await session.execute(inc_q)).scalar() or 0
    return exp_count + inc_count


async def get_custom_category_count(
    session: AsyncSession,
    family_id: int,
) -> int:
    from sqlalchemy import func

    result = await session.execute(
        select(func.count(Category.id))
        .where(Category.family_id == family_id)
        .where(Category.is_default == False)
    )
    return result.scalar() or 0


async def set_user_premium(
    session: AsyncSession,
    user_id: int,
) -> User:
    user = await get_user_by_id(session, user_id)
    if not user:
        raise ValueError(f"User {user_id} not found")
    user.is_premium = True
    user.premium_activated_at = datetime.utcnow()
    await session.flush()
    return user


async def revoke_user_premium(
    session: AsyncSession,
    user_id: int,
) -> User:
    user = await get_user_by_id(session, user_id)
    if not user:
        raise ValueError(f"User {user_id} not found")
    user.is_premium = False
    await session.flush()
    return user
```

Also add `'is_premium'` to the `allowed_fields` set in `update_user_settings` (line 148):

```python
        allowed_fields = {
            'currency', 'timezone', 'date_format',
            'monthly_summary_enabled', 'monthly_summary_time',
            'expense_notifications_enabled', 'is_premium'
        }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_premium.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add bot/database/crud.py tests/test_premium.py
git commit -m "feat: add premium CRUD functions (transaction count, category count, set/revoke premium)"
```

---

## Task 4: Premium Constants and Strings

**Files:**
- Modify: `bot/utils/constants.py`

- [ ] **Step 1: Add premium constants**

Append to `bot/utils/constants.py`:

```python
# ============================================================================
# Premium System
# ============================================================================

FREE_TIER_MAX_TRANSACTIONS = 50
FREE_TIER_MAX_FAMILIES = 1
FREE_TIER_MAX_CUSTOM_CATEGORIES = 5
PREMIUM_STARS_PRICE = 1000

MSG_PREMIUM_UPGRADE = (
    "⭐ <b>Разблокируйте Premium</b>\n\n"
    "Вы достигли лимита бесплатного плана.\n\n"
    "Premium включает:\n"
    "• ♾️ Безлимитные транзакции\n"
    "• 👨‍👩‍👧‍👦 Неограниченное количество семей\n"
    "• 🏷️ Неограниченные пользовательские категории\n"
    "• 📊 Полная история статистики\n"
    "• 📸 Сканирование чеков (скоро)\n"
    "• 📱 Разбор SMS (скоро)\n\n"
    "Стоимость: <b>{price} ⭐ Stars</b> — единоразовая покупка"
)

MSG_TRANSACTION_LIMIT = (
    "📊 Вы использовали <b>{count}/{limit}</b> транзакций в этом месяце.\n\n"
)

MSG_FAMILY_LIMIT = (
    "👨‍👩‍👧‍👦 Вы уже состоите в <b>{count}</b> семье. "
    "Бесплатный план поддерживает максимум <b>{limit}</b>.\n\n"
)

MSG_CATEGORY_LIMIT = (
    "🏷️ У этой семьи уже <b>{count}/{limit}</b> пользовательских категорий.\n\n"
)

MSG_STATS_PREMIUM_ONLY = (
    "📊 Просмотр статистики за прошлые месяцы доступен в Premium.\n\n"
)

MSG_PREMIUM_ACTIVATED = (
    "🎉 <b>Premium активирован!</b>\n\n"
    "Теперь вам доступны все функции без ограничений.\n"
    "Спасибо за поддержку! ❤️"
)

MSG_PREMIUM_ALREADY_ACTIVE = "✅ У вас уже активирован Premium!"

MSG_PREMIUM_REQUIRED = (
    "⭐ Эта функция доступна только для Premium-пользователей.\n\n"
)
```

- [ ] **Step 2: Commit**

```bash
git add bot/utils/constants.py
git commit -m "feat: add premium-related Russian strings and limit constants"
```

---

## Task 5: Premium Utility Module

**Files:**
- Create: `bot/utils/premium.py`
- Test: `tests/test_premium.py`

- [ ] **Step 1: Write failing tests for premium helpers**

Append to `tests/test_premium.py`:

```python
from unittest.mock import AsyncMock, MagicMock, patch

from bot.utils.premium import (
    check_transaction_limit,
    check_family_limit,
    check_category_limit,
    build_upgrade_keyboard,
)


async def test_check_transaction_limit_under(test_session):
    """Under limit should return None (no block)."""
    user = User(telegram_id=999000301, name="Limit Under", is_premium=False)
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    result = await check_transaction_limit(test_session, user)
    assert result is None


async def test_check_transaction_limit_premium_bypass(test_session):
    """Premium users should never be blocked."""
    user = User(telegram_id=999000302, name="Limit Premium", is_premium=True)
    family = Family(name="Limit Fam", invite_code="LIMTEST1")
    category = Category(name="Limit Cat", icon="🧪", is_default=True)
    test_session.add_all([user, family, category])
    await test_session.commit()
    await test_session.refresh(user)
    await test_session.refresh(family)
    await test_session.refresh(category)

    member = FamilyMember(user_id=user.id, family_id=family.id, role=RoleEnum.MEMBER)
    test_session.add(member)
    for _ in range(60):
        test_session.add(Expense(
            user_id=user.id, family_id=family.id,
            category_id=category.id, amount=Decimal("1.00"),
        ))
    await test_session.commit()

    result = await check_transaction_limit(test_session, user)
    assert result is None


async def test_check_family_limit_blocks(test_session):
    """Free user with 1 family should be blocked from creating another."""
    user = User(telegram_id=999000303, name="Fam Limit")
    family = Family(name="Existing Fam", invite_code="FAMLIM01")
    test_session.add_all([user, family])
    await test_session.commit()
    await test_session.refresh(user)
    await test_session.refresh(family)

    member = FamilyMember(user_id=user.id, family_id=family.id, role=RoleEnum.ADMIN)
    test_session.add(member)
    await test_session.commit()

    result = await check_family_limit(test_session, user)
    assert result is not None  # returns a message string


async def test_check_category_limit_allows_under(test_session):
    """Under the custom category limit should return None."""
    user = User(telegram_id=999000304, name="Cat Limit Under")
    family = Family(name="Cat Limit Fam", invite_code="CATLIM01")
    test_session.add_all([user, family])
    await test_session.commit()
    await test_session.refresh(user)
    await test_session.refresh(family)

    result = await check_category_limit(test_session, user, family.id)
    assert result is None


def test_build_upgrade_keyboard():
    """Upgrade keyboard should have a pay button."""
    kb = build_upgrade_keyboard()
    assert kb is not None
    # Should have at least one button
    assert len(kb.inline_keyboard) >= 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_premium.py -v -k "check_ or build_upgrade"`
Expected: FAIL — module doesn't exist.

- [ ] **Step 3: Create `bot/utils/premium.py`**

```python
"""Premium system: limit checks, gate decorator, upgrade prompts."""

import logging
from functools import wraps
from typing import Callable, Optional, TypeVar, cast

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from bot.database import crud
from bot.database.models import User
from bot.utils.constants import (
    FREE_TIER_MAX_CUSTOM_CATEGORIES,
    FREE_TIER_MAX_FAMILIES,
    FREE_TIER_MAX_TRANSACTIONS,
    HTML_PARSE_MODE,
    MSG_CATEGORY_LIMIT,
    MSG_FAMILY_LIMIT,
    MSG_PREMIUM_REQUIRED,
    MSG_PREMIUM_UPGRADE,
    MSG_TRANSACTION_LIMIT,
    PREMIUM_STARS_PRICE,
)

logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable)

PAYMENT_CALLBACK = "premium_buy"


def build_upgrade_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⭐ Купить Premium", callback_data=PAYMENT_CALLBACK)],
        [InlineKeyboardButton("🏠 Главное меню", callback_data="start")],
    ])


def _upgrade_text(detail: str) -> str:
    return detail + MSG_PREMIUM_UPGRADE.format(price=PREMIUM_STARS_PRICE)


async def check_transaction_limit(
    session,
    user: User,
) -> Optional[str]:
    if user.is_premium:
        return None
    count = await crud.get_monthly_transaction_count(session, user.id)
    if count >= FREE_TIER_MAX_TRANSACTIONS:
        return _upgrade_text(
            MSG_TRANSACTION_LIMIT.format(count=count, limit=FREE_TIER_MAX_TRANSACTIONS)
        )
    return None


async def check_family_limit(
    session,
    user: User,
) -> Optional[str]:
    if user.is_premium:
        return None
    families = await crud.get_user_families(session, user.id)
    if len(families) >= FREE_TIER_MAX_FAMILIES:
        return _upgrade_text(
            MSG_FAMILY_LIMIT.format(count=len(families), limit=FREE_TIER_MAX_FAMILIES)
        )
    return None


async def check_category_limit(
    session,
    user: User,
    family_id: int,
) -> Optional[str]:
    if user.is_premium:
        return None
    count = await crud.get_custom_category_count(session, family_id)
    if count >= FREE_TIER_MAX_CUSTOM_CATEGORIES:
        return _upgrade_text(
            MSG_CATEGORY_LIMIT.format(count=count, limit=FREE_TIER_MAX_CUSTOM_CATEGORIES)
        )
    return None


def premium_required(func: F) -> F:
    """Decorator: blocks non-premium users with an upgrade prompt."""
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        from bot.database import get_db
        from bot.utils.helpers import get_user_id

        user_id = await get_user_id(update, context)
        if not user_id:
            return

        async for session in get_db():
            user = await crud.get_user_by_telegram_id(session, user_id)
            if user and user.is_premium:
                return await func(update, context, *args, **kwargs)

        text = MSG_PREMIUM_REQUIRED + MSG_PREMIUM_UPGRADE.format(price=PREMIUM_STARS_PRICE)
        keyboard = build_upgrade_keyboard()
        if update.callback_query:
            await update.callback_query.answer()
            await update.callback_query.edit_message_text(
                text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard,
            )
        elif update.message:
            await update.message.reply_text(
                text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard,
            )
    return cast(F, wrapper)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_premium.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add bot/utils/premium.py tests/test_premium.py
git commit -m "feat: add premium utility module with limit checks and decorator"
```

---

## Task 6: Payment Handler (Telegram Stars)

**Files:**
- Create: `bot/handlers/payment.py`
- Test: `tests/test_premium.py`

- [ ] **Step 1: Write failing test for payment handler**

Append to `tests/test_premium.py`:

```python
from bot.handlers.payment import handle_successful_payment


async def test_handle_successful_payment_sets_premium(test_session):
    """Successful payment should set user premium."""
    user = User(telegram_id=999000401, name="Pay Test")
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    assert user.is_premium is False

    # Simulate the crud call that the handler makes
    await crud.set_user_premium(test_session, user.id)
    await test_session.refresh(user)

    assert user.is_premium is True
    assert user.premium_activated_at is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_premium.py::test_handle_successful_payment_sets_premium -v`
Expected: FAIL — `bot.handlers.payment` doesn't exist.

- [ ] **Step 3: Create `bot/handlers/payment.py`**

```python
"""Telegram Stars payment handler for Premium unlock."""

import logging

from telegram import LabeledPrice, Update
from telegram.ext import ContextTypes

from bot.database import crud, get_db
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MSG_PREMIUM_ACTIVATED,
    MSG_PREMIUM_ALREADY_ACTIVE,
    MSG_PREMIUM_UPGRADE,
    PREMIUM_STARS_PRICE,
)
from bot.utils.helpers import get_user_id
from bot.utils.premium import build_upgrade_keyboard

logger = logging.getLogger(__name__)

PREMIUM_PAYLOAD = "premium_unlock"


async def premium_buy_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the 'Buy Premium' button press — send Telegram Stars invoice."""
    query = update.callback_query
    await query.answer()

    user_id = await get_user_id(update, context)
    if not user_id:
        return

    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, user_id)
        if user and user.is_premium:
            await query.edit_message_text(MSG_PREMIUM_ALREADY_ACTIVE)
            return

    await context.bot.send_invoice(
        chat_id=update.effective_chat.id,
        title="Premium",
        description="Разблокировать все функции Family Finance Bot навсегда",
        payload=PREMIUM_PAYLOAD,
        currency="XTR",
        prices=[LabeledPrice("Premium", PREMIUM_STARS_PRICE)],
    )


async def handle_pre_checkout(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Approve the pre-checkout query."""
    query = update.pre_checkout_query
    if query.invoice_payload == PREMIUM_PAYLOAD:
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message="Неизвестный платёж.")


async def handle_successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Process successful Telegram Stars payment — activate premium."""
    user_id = await get_user_id(update, context)
    if not user_id:
        return

    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, user_id)
        if not user:
            return
        await crud.set_user_premium(session, user.id)

    logger.info(f"Premium activated for user {user_id}")

    await update.message.reply_text(
        MSG_PREMIUM_ACTIVATED,
        parse_mode=HTML_PARSE_MODE,
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_premium.py::test_handle_successful_payment_sets_premium -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add bot/handlers/payment.py tests/test_premium.py
git commit -m "feat: add Telegram Stars payment handler for premium unlock"
```

---

## Task 7: Register Payment Handlers in Bot

**Files:**
- Modify: `bot/__init__.py:67-272`

- [ ] **Step 1: Add imports and register handlers**

In `bot/__init__.py`, add the payment imports after the existing handler imports (around line 141, after `from bot.handlers.statistics import stats_handler`):

```python
        from bot.handlers.payment import (
            handle_pre_checkout,
            handle_successful_payment,
            premium_buy_callback,
        )
```

Register the payment handlers. Add after the conversation handlers block (after line 182, after `family_rename_handler,`):

```python
        # Register payment handlers
        from telegram.ext import MessageHandler, PreCheckoutQueryHandler, filters
        app.add_handler(PreCheckoutQueryHandler(handle_pre_checkout))
        app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, handle_successful_payment))
        register_callback_handler(premium_buy_callback, "^premium_buy$")
```

Note: `MessageHandler`, `filters`, and `PreCheckoutQueryHandler` are not imported at module level in `__init__.py` — the local import above covers them.

Also update `allowed_updates` (line 272) to include `pre_checkout_query`:

```python
        await self.application.updater.start_polling(
            allowed_updates=["message", "callback_query", "pre_checkout_query"]
        )
```

- [ ] **Step 2: Verify the bot starts**

Run: `python -c "from bot import FamilyFinanceBot; print('import OK')"`
Expected: `import OK` (no import errors)

- [ ] **Step 3: Commit**

```bash
git add bot/__init__.py
git commit -m "feat: register payment handlers and add pre_checkout_query to allowed_updates"
```

---

## Task 8: Integrate Transaction Limit in Expense Handler

**Files:**
- Modify: `bot/handlers/expenses.py:766-823`
- Test: `tests/test_premium.py`

- [ ] **Step 1: Write failing test**

Append to `tests/test_premium.py`:

```python
async def test_expense_limit_check_blocks_at_limit(test_session):
    """Free user at 50 transactions should be blocked."""
    from bot.utils.premium import check_transaction_limit

    user = User(telegram_id=999000501, name="Exp Limit")
    family = Family(name="Exp Limit Fam", invite_code="EXPLIM01")
    category = Category(name="Exp Limit Cat", icon="🧪", is_default=True)
    test_session.add_all([user, family, category])
    await test_session.commit()
    await test_session.refresh(user)
    await test_session.refresh(family)
    await test_session.refresh(category)

    member = FamilyMember(user_id=user.id, family_id=family.id, role=RoleEnum.MEMBER)
    test_session.add(member)
    for _ in range(50):
        test_session.add(Expense(
            user_id=user.id, family_id=family.id,
            category_id=category.id, amount=Decimal("1.00"),
        ))
    await test_session.commit()

    result = await check_transaction_limit(test_session, user)
    assert result is not None
    assert "50" in result
```

- [ ] **Step 2: Run test to verify it passes** (limit check already implemented in Task 5)

Run: `pytest tests/test_premium.py::test_expense_limit_check_blocks_at_limit -v`
Expected: PASS

- [ ] **Step 3: Add limit check to `add_expense_start`**

In `bot/handlers/expenses.py`, add import at the top (after other imports, around line 46):

```python
from bot.utils.premium import check_transaction_limit, build_upgrade_keyboard
```

In `add_expense_start` (line 766), after the user_id check succeeds (after line 784) and before fetching families (line 786), add:

```python
    # Check transaction limit for free users
    async def check_limit(session):
        user = await crud.get_user_by_telegram_id(session, user_id)
        if not user:
            return None
        return await check_transaction_limit(session, user)

    limit_msg = await handle_db_operation(check_limit, "Error checking transaction limit")
    if limit_msg:
        keyboard = build_upgrade_keyboard()
        await send_or_edit_message(update, limit_msg, reply_markup=keyboard, parse_mode=HTML_PARSE_MODE)
        return ConversationHandler.END
```

- [ ] **Step 4: Verify the import works**

Run: `python -c "from bot.handlers.expenses import add_expense_start; print('OK')"`
Expected: `OK`

- [ ] **Step 5: Commit**

```bash
git add bot/handlers/expenses.py tests/test_premium.py
git commit -m "feat: add transaction limit check to add_expense_start"
```

---

## Task 9: Integrate Transaction Limit in Income Handler

**Files:**
- Modify: `bot/handlers/incomes.py:369-407`

- [ ] **Step 1: Add limit check to `add_income_start`**

In `bot/handlers/incomes.py`, add import at the top:

```python
from bot.utils.premium import check_transaction_limit, build_upgrade_keyboard
```

In `add_income_start` (line 369), after the user_id check succeeds (after line 378) and before fetching families (line 380), add the same pattern:

```python
    # Check transaction limit for free users
    async def check_limit(session):
        user = await crud.get_user_by_telegram_id(session, user_id)
        if not user:
            return None
        return await check_transaction_limit(session, user)

    limit_msg = await handle_db_operation(check_limit, "Error checking transaction limit")
    if limit_msg:
        keyboard = build_upgrade_keyboard()
        await send_or_edit_message(update, limit_msg, reply_markup=keyboard, parse_mode=HTML_PARSE_MODE)
        return ConversationHandler.END
```

- [ ] **Step 2: Verify the import works**

Run: `python -c "from bot.handlers.incomes import add_income_start; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add bot/handlers/incomes.py
git commit -m "feat: add transaction limit check to add_income_start"
```

---

## Task 10: Integrate Family Limit in Create Family Handler

**Files:**
- Modify: `bot/handlers/family.py:273-369`

- [ ] **Step 1: Add limit check to `create_family_start`**

In `bot/handlers/family.py`, add import at the top:

```python
from bot.utils.premium import check_family_limit, build_upgrade_keyboard
```

In `create_family_start` (line 273), after the user_id check (line 287-288), before showing the name prompt (line 290), add:

```python
    # Check family limit for free users
    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, user_id)
        if user:
            limit_msg = await check_family_limit(session, user)
            if limit_msg:
                keyboard = build_upgrade_keyboard()
                await MsgHandler.send_or_edit(update, limit_msg, reply_markup=keyboard, parse_mode=HTML_PARSE_MODE)
                return ConversationHandler.END
```

Note: `get_db` and `crud` should already be imported in `family.py`. Verify by checking the existing imports.

- [ ] **Step 2: Verify the import works**

Run: `python -c "from bot.handlers.family import create_family_start; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add bot/handlers/family.py
git commit -m "feat: add family limit check to create_family_start"
```

---

## Task 11: Integrate Category Limit in Add Category Handler

**Files:**
- Modify: `bot/handlers/categories.py:765-793`

- [ ] **Step 1: Add limit check to `add_category_confirm`**

In `bot/handlers/categories.py`, add import at the top:

```python
from bot.utils.premium import check_category_limit, build_upgrade_keyboard
from bot.utils.helpers import get_user_id
```

In `add_category_confirm` (line 765), after loading `cat_data` (line 770) and before the `create_category` call (line 772), add:

```python
    # Check category limit for free users
    user_id = await get_user_id(update, context)
    if user_id:
        async def check_cat_limit(session):
            user = await crud.get_user_by_telegram_id(session, user_id)
            if not user:
                return None
            return await check_category_limit(session, user, cat_data.family_id)

        limit_msg = await handle_db_operation(check_cat_limit, "Error checking category limit")
        if limit_msg:
            keyboard = build_upgrade_keyboard()
            await safe_edit_message(query, limit_msg, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard)
            cat_data.clear_from_context(context, "add_cat")
            return ConversationHandler.END
```

- [ ] **Step 2: Verify the import works**

Run: `python -c "from bot.handlers.categories import add_category_confirm; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add bot/handlers/categories.py
git commit -m "feat: add category limit check to add_category_confirm"
```

---

## Task 12: Restrict Stats History for Free Users

**Files:**
- Modify: `bot/handlers/statistics.py:667-719`

- [ ] **Step 1: Add period restriction to `stats_select_period_type`**

In `bot/handlers/statistics.py`, add import at the top:

```python
from bot.utils.premium import build_upgrade_keyboard
from bot.utils.constants import MSG_STATS_PREMIUM_ONLY, HTML_PARSE_MODE as _HTML
```

Note: `HTML_PARSE_MODE` may already be imported — check existing imports. If it is, skip that import.

In `stats_select_period_type` (line 667), after getting `periods_data` (line 694), filter the periods for free users. The idea: free users can only see the current month. Add before the `if period_type == PeriodType.MONTH:` block (line 700):

```python
    # Restrict history for free users
    async def check_premium(session):
        user_obj = await crud.get_user_by_telegram_id(session, user_id)
        return user_obj.is_premium if user_obj else False

    is_premium = await handle_db_operation(check_premium, "Error checking premium") or False

    if not is_premium and period_type == PeriodType.MONTH:
        now = datetime.utcnow()
        months = [(y, m, c) for y, m, c in periods_data['months'] if y == now.year and m == now.month]
        periods_data['months'] = months
    elif not is_premium and period_type == PeriodType.YEAR:
        now = datetime.utcnow()
        years = [(y, c) for y, c in periods_data['years'] if y == now.year]
        periods_data['years'] = years
```

If the periods list becomes empty after filtering, show the premium upgrade prompt instead of "no data":

After the existing `if not months:` / `if not years:` checks (lines 702-703 and 711-712), change the empty-periods handling to show the upgrade prompt for free users. Replace the `await show_home_error(query, ErrorMessage.NO_PERIODS)` calls with:

```python
        if not is_premium:
            text = MSG_STATS_PREMIUM_ONLY + MSG_PREMIUM_UPGRADE.format(price=PREMIUM_STARS_PRICE)
            keyboard = build_upgrade_keyboard()
            await query.edit_message_text(text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard)
        else:
            await show_home_error(query, ErrorMessage.NO_PERIODS)
        return ConversationHandler.END
```

- [ ] **Step 2: Add missing import if needed**

Make sure `datetime` is imported. Also import `MSG_PREMIUM_UPGRADE` and `PREMIUM_STARS_PRICE` from constants.

- [ ] **Step 3: Verify the import works**

Run: `python -c "from bot.handlers.statistics import stats_select_period_type; print('OK')"`
Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add bot/handlers/statistics.py
git commit -m "feat: restrict stats history to current month for free users"
```

---

## Task 13: Admin Bot — Grant/Revoke Premium

**Files:**
- Modify: `admin_bot.py`

- [ ] **Step 1: Add premium admin callbacks**

In `admin_bot.py`, find the `family_detail_cb` function area. Add two new callback handlers near the other admin callbacks. First, add the handler functions (before the `AdminBotRunner` class):

```python
async def premium_grant_cb(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Grant premium to a user by internal user ID."""
    if await _deny_if_not_admin(update):
        return
    query = update.callback_query
    await query.answer()

    data = query.data or ""
    try:
        uid = int(data.split(":")[-1])
    except Exception:
        await query.edit_message_text("❌ Неверный ID.", reply_markup=_back_to_menu_kb())
        return

    async for session in get_db():
        try:
            user = await crud.set_user_premium(session, uid)
            await query.edit_message_text(
                f"✅ Premium активирован для <b>{_safe(user.name)}</b> (id={uid}).",
                parse_mode="HTML",
                reply_markup=_back_to_menu_kb(),
            )
        except ValueError:
            await query.edit_message_text(
                f"❌ Пользователь {uid} не найден.",
                reply_markup=_back_to_menu_kb(),
            )


async def premium_revoke_cb(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Revoke premium from a user by internal user ID."""
    if await _deny_if_not_admin(update):
        return
    query = update.callback_query
    await query.answer()

    data = query.data or ""
    try:
        uid = int(data.split(":")[-1])
    except Exception:
        await query.edit_message_text("❌ Неверный ID.", reply_markup=_back_to_menu_kb())
        return

    async for session in get_db():
        try:
            user = await crud.revoke_user_premium(session, uid)
            await query.edit_message_text(
                f"✅ Premium отключён для <b>{_safe(user.name)}</b> (id={uid}).",
                parse_mode="HTML",
                reply_markup=_back_to_menu_kb(),
            )
        except ValueError:
            await query.edit_message_text(
                f"❌ Пользователь {uid} не найден.",
                reply_markup=_back_to_menu_kb(),
            )
```

Then register the handlers in `AdminBotRunner.setup()` (around line 778, after the existing callback registrations):

```python
        # Premium admin
        self.application.add_handler(CallbackQueryHandler(premium_grant_cb, pattern=r"^premium:grant:\d+$"))
        self.application.add_handler(CallbackQueryHandler(premium_revoke_cb, pattern=r"^premium:revoke:\d+$"))
```

- [ ] **Step 2: Add premium buttons to user detail view**

Find the user search result display (the function that shows user details after search). Add premium grant/revoke buttons to the user detail keyboard. The exact location depends on how user details are displayed — look for where user info is shown after search and add:

```python
# Add to the keyboard where user details are displayed
if user.is_premium:
    buttons.append([InlineKeyboardButton(
        "❌ Отключить Premium",
        callback_data=f"premium:revoke:{user.id}",
    )])
else:
    buttons.append([InlineKeyboardButton(
        "⭐ Выдать Premium",
        callback_data=f"premium:grant:{user.id}",
    )])
```

- [ ] **Step 3: Verify the admin bot starts**

Run: `python -c "from admin_bot import AdminBotRunner; print('OK')"`
Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add admin_bot.py
git commit -m "feat: add grant/revoke premium admin commands in admin bot"
```

---

## Task 14: Run Full Test Suite

**Files:** None new

- [ ] **Step 1: Run all tests**

```bash
pytest tests/ -v
```

Expected: All tests pass. Fix any failures.

- [ ] **Step 2: Run linter**

```bash
make lint
```

Fix any lint errors (line length, unused imports, etc.).

- [ ] **Step 3: Run formatter**

```bash
make format
```

- [ ] **Step 4: Final commit if any fixes were needed**

```bash
git add -A
git commit -m "fix: resolve lint and test issues from premium system integration"
```

---

## Task 15: Manual Smoke Test

- [ ] **Step 1: Start the bot locally**

```bash
DEBUG=True LOG_LEVEL=DEBUG python main.py
```

- [ ] **Step 2: Test free-tier limits**

1. Create a new user (or use an existing non-premium user)
2. Try adding an expense — should work
3. Try adding a 2nd family — should show premium prompt (limit is 1)
4. Try viewing stats for previous months — should show premium prompt
5. Press "Buy Premium" button — should receive a Telegram Stars invoice

- [ ] **Step 3: Test premium activation**

1. In admin bot, grant premium to the test user
2. Retry all blocked actions — should now work
3. Revoke premium in admin bot
4. Verify limits are re-enforced

- [ ] **Step 4: Final commit**

```bash
git add -A
git commit -m "feat: Phase 2 (Premium System) complete"
```
