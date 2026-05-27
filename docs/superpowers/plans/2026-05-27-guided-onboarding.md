# Guided Onboarding Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the first-launch experience so new users see a prominent CTA instead of empty data, get a celebration on their first expense, and a nudge toward adding income.

**Architecture:** A new CRUD query (`get_user_expense_count`) detects onboarding state. `start.py` conditionally suppresses the balance block and shows a CTA keyboard for users with 0 expenses. Both expense save paths (`expenses.py`, `text_expense.py`) check if the saved expense is the user's first and show a celebration + income nudge instead of the standard confirmation.

**Tech Stack:** Python, python-telegram-bot, SQLAlchemy 2.0 async, pytest (asyncio_mode=auto)

---

### Task 1: Add `get_user_expense_count` to CRUD

**Files:**
- Modify: `bot/database/crud.py`
- Test: `tests/test_database.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_database.py`:

```python
class TestGetUserExpenseCount:
    async def test_zero_when_no_expenses(self, session, test_user):
        count = await crud.get_user_expense_count(session, test_user.id)
        assert count == 0

    async def test_counts_expenses(self, session, test_user, test_family):
        category = await crud.get_categories(session, test_family.id)
        cat_id = category[0].id
        await crud.create_expense(session, test_user.id, test_family.id, cat_id, Decimal("100"))
        await crud.create_expense(session, test_user.id, test_family.id, cat_id, Decimal("200"))
        count = await crud.get_user_expense_count(session, test_user.id)
        assert count == 2

    async def test_does_not_count_other_users(self, session, test_user, test_family):
        category = await crud.get_categories(session, test_family.id)
        cat_id = category[0].id
        await crud.create_expense(session, test_user.id, test_family.id, cat_id, Decimal("100"))
        other_user = await crud.create_user(session, telegram_id=99999, name="Other")
        count = await crud.get_user_expense_count(session, other_user.id)
        assert count == 0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_database.py::TestGetUserExpenseCount -v`
Expected: FAIL — `AttributeError: module 'bot.database.crud' has no attribute 'get_user_expense_count'`

- [ ] **Step 3: Implement `get_user_expense_count`**

Add to `bot/database/crud.py`, near the other aggregate query functions (around line 2708):

```python
async def get_user_expense_count(session: AsyncSession, user_id: int) -> int:
    """Return the total number of expenses for a user."""
    result = await session.execute(
        select(func.count(Expense.id)).where(Expense.user_id == user_id)
    )
    return result.scalar() or 0
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_database.py::TestGetUserExpenseCount -v`
Expected: 3 PASSED

- [ ] **Step 5: Commit**

```bash
git add bot/database/crud.py tests/test_database.py
git commit -m "feat: add get_user_expense_count CRUD function for onboarding detection"
```

---

### Task 2: Add onboarding constants and keyboard functions

**Files:**
- Modify: `bot/utils/constants.py`
- Modify: `bot/utils/keyboards.py`
- Test: `tests/test_keyboards.py` (create if needed)

- [ ] **Step 1: Add new message constants**

Add to `bot/utils/constants.py`, after the existing `WELCOME_NEW_USER_WITH_FAMILY` block (after line 97):

```python
MSG_FIRST_EXPENSE_CTA = "✨ Записать первый расход"

MSG_FIRST_EXPENSE_CELEBRATION = (
    "🎉 <b>Отлично! Первый расход записан!</b>\n\n"
    "{expense_details}\n\n"
    "💡 <b>Совет:</b> Добавь доход, чтобы увидеть баланс!\n"
    "Напиши: <code>+50000 зарплата</code>"
)

MSG_FIRST_EXPENSE_CELEBRATION_TEXT = (
    "🎉 <b>Первый расход записан!</b>\n\n"
    "{expense_line}\n\n"
    "💡 <b>Совет:</b> Добавь доход, чтобы увидеть баланс!\n"
    "Напиши: <code>+50000 зарплата</code>"
)
```

- [ ] **Step 2: Add keyboard functions**

Add to `bot/utils/keyboards.py`, after the existing `get_add_another_keyboard` function (after line 355):

```python
def get_first_launch_keyboard() -> InlineKeyboardMarkup:
    """Keyboard for new users: prominent CTA + standard menu."""
    buttons = [
        [(MSG_FIRST_EXPENSE_CTA, "add_expense")],
        [("➕ Добавить расход", "add_expense"), ("➕ Добавить доход", "add_income")],
        [("📊 Статистика", "stats_start"), ("🕘 Последние", "recent_ops")],
        [("📸 Сканировать чек", "scan_receipt")],
        [("📋 Ещё...", "more_menu")],
    ]
    return build_inline_keyboard(buttons)


def get_first_expense_celebration_keyboard() -> InlineKeyboardMarkup:
    """Keyboard shown after first expense: income CTA + secondary options."""
    buttons = [
        [("➕ Добавить доход", "add_income")],
        [HOME_BUTTON, ("➕ Ещё расход", "add_expense")],
    ]
    return build_inline_keyboard(buttons)
```

Import `MSG_FIRST_EXPENSE_CTA` at the top of `keyboards.py`:

```python
from bot.utils.constants import MSG_FIRST_EXPENSE_CTA
```

- [ ] **Step 3: Write tests for new keyboards**

Add to `tests/test_keyboards.py` (create the file if it doesn't exist):

```python
from bot.utils.keyboards import (
    get_first_launch_keyboard,
    get_first_expense_celebration_keyboard,
)


class TestOnboardingKeyboards:
    def test_first_launch_keyboard_has_cta(self):
        keyboard = get_first_launch_keyboard()
        buttons = keyboard.inline_keyboard
        assert len(buttons) >= 2
        cta_button = buttons[0][0]
        assert "первый расход" in cta_button.text.lower()
        assert cta_button.callback_data == "add_expense"

    def test_first_launch_keyboard_has_full_menu(self):
        keyboard = get_first_launch_keyboard()
        buttons = keyboard.inline_keyboard
        all_callbacks = [btn.callback_data for row in buttons for btn in row]
        assert "add_expense" in all_callbacks
        assert "add_income" in all_callbacks
        assert "stats_start" in all_callbacks
        assert "more_menu" in all_callbacks

    def test_first_expense_celebration_keyboard(self):
        keyboard = get_first_expense_celebration_keyboard()
        buttons = keyboard.inline_keyboard
        assert buttons[0][0].callback_data == "add_income"
        all_callbacks = [btn.callback_data for row in buttons for btn in row]
        assert "start" in all_callbacks
        assert "add_expense" in all_callbacks
```

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest tests/test_keyboards.py::TestOnboardingKeyboards -v`
Expected: 3 PASSED

- [ ] **Step 5: Commit**

```bash
git add bot/utils/constants.py bot/utils/keyboards.py tests/test_keyboards.py
git commit -m "feat: add onboarding constants and keyboard functions"
```

---

### Task 3: Modify start handler to suppress balance block and show CTA

**Files:**
- Modify: `bot/handlers/start.py`
- Test: `tests/test_onboarding.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_onboarding.py`:

```python
from unittest.mock import AsyncMock, MagicMock, patch
from bot.handlers.start import _build_welcome_message


class TestNewUserOnboarding:
    @patch("bot.handlers.start.crud.get_user_expense_count", new_callable=AsyncMock, return_value=0)
    async def test_new_user_no_balance_block(self, mock_count):
        """New users with 0 expenses should not see the balance block."""
        from bot.handlers.start import _should_show_balance_block

        assert await _should_show_balance_block(AsyncMock(), 1) is False

    @patch("bot.handlers.start.crud.get_user_expense_count", new_callable=AsyncMock, return_value=1)
    async def test_returning_user_sees_balance_block(self, mock_count):
        """Users with >=1 expense should see the balance block."""
        from bot.handlers.start import _should_show_balance_block

        assert await _should_show_balance_block(AsyncMock(), 1) is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_onboarding.py::TestNewUserOnboarding -v`
Expected: FAIL — `ImportError: cannot import name '_should_show_balance_block'`

- [ ] **Step 3: Implement changes in `start.py`**

Add import at the top of `bot/handlers/start.py` (add `get_user_expense_count` to the crud usage):

```python
from bot.utils.keyboards import get_main_menu_keyboard, get_first_launch_keyboard
```

Note: `get_main_menu_keyboard` is already imported — just add `get_first_launch_keyboard` to the existing import.

Add a new helper function after `_save_user_to_context` (around line 186):

```python
async def _should_show_balance_block(session, user_id: int) -> bool:
    """Show balance block only if the user has at least one expense."""
    count = await crud.get_user_expense_count(session, user_id)
    return count > 0
```

Modify `_process_start_command` — the section starting at line 372. Replace lines 372–389:

```python
        # Get user's families
        families = await crud.get_user_families(session, user.id)

        # Check if user has any transactions (for onboarding state)
        show_balance = await _should_show_balance_block(session, user.id)

        # Build welcome message
        welcome_message = _build_welcome_message(
            user, families, is_new_user and not is_callback
        )

        # Add family balance block only if user has transactions
        if show_balance:
            welcome_message += await _build_family_balance_block(session, context, families)

        # Move "quick actions" hint to the very end (right above the buttons)
        if families and show_balance:
            welcome_message += "\n\n" + MSG_QUICK_ACTIONS_FOOTER

        if deep_link_message:
            welcome_message = deep_link_message + "\n\n" + welcome_message

        # Get appropriate keyboard — CTA keyboard for new users, standard for returning
        if not show_balance and bool(families):
            reply_markup = get_first_launch_keyboard()
        else:
            reply_markup = get_main_menu_keyboard(has_families=bool(families))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_onboarding.py::TestNewUserOnboarding -v`
Expected: 2 PASSED

- [ ] **Step 5: Run full test suite to check for regressions**

Run: `python3 -m pytest tests/ -v --timeout=30`
Expected: All tests pass (227+)

- [ ] **Step 6: Commit**

```bash
git add bot/handlers/start.py tests/test_onboarding.py
git commit -m "feat: suppress balance block and show CTA for new users"
```

---

### Task 4: Add first-expense celebration to button-based expense flow

**Files:**
- Modify: `bot/handlers/expenses.py`
- Test: `tests/test_onboarding.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_onboarding.py`:

```python
class TestFirstExpenseCelebration:
    def test_celebration_message_contains_celebration(self):
        from bot.utils.constants import MSG_FIRST_EXPENSE_CELEBRATION

        result = MSG_FIRST_EXPENSE_CELEBRATION.format(
            expense_details="📝 кофе\n💰 500 ₽\n🏷 Продукты"
        )
        assert "🎉" in result
        assert "Первый расход" in result
        assert "+50000 зарплата" in result
        assert "кофе" in result
```

- [ ] **Step 2: Run test to verify it passes** (this tests the constant from Task 2)

Run: `python3 -m pytest tests/test_onboarding.py::TestFirstExpenseCelebration -v`
Expected: PASS

- [ ] **Step 3: Modify `_save_expense_and_reply` in `expenses.py`**

Add imports at the top of `bot/handlers/expenses.py`:

```python
from bot.utils.analytics import track_event, EVENT_EXPENSE_ADDED, EVENT_FIRST_EXPENSE
from bot.utils.constants import MSG_FIRST_EXPENSE_CELEBRATION
from bot.utils.keyboards import get_add_another_keyboard, get_first_expense_celebration_keyboard
```

Note: `track_event` and `EVENT_EXPENSE_ADDED` are already imported — add `EVENT_FIRST_EXPENSE`. Same for `get_add_another_keyboard` — add `get_first_expense_celebration_keyboard`. `MSG_FIRST_EXPENSE_CELEBRATION` is new. `get_db` is already imported from `bot.database`.

Modify `_save_expense_and_reply` function. After the line `expense, user, category = result` (line 1390), and replacing the message-building section (lines 1395–1402):

```python
    expense, user, category = result

    # Update expense_data with category info
    expense_data.category_name = category.name

    # Check if this is the user's first expense
    is_first_expense = False
    async for session in get_db():
        expense_count = await crud.get_user_expense_count(session, user.id)
        is_first_expense = expense_count == 1
        if is_first_expense:
            await track_event(
                session, user_id=user.id,
                event_type=EVENT_FIRST_EXPENSE,
                metadata={"via": "button"},
            )

    if is_first_expense:
        expense_details = MessageBuilder.build_expense_created_message(expense_data, expense, user)
        # Strip the standard header — celebration replaces it
        message = MSG_FIRST_EXPENSE_CELEBRATION.format(expense_details=expense_details)
        reply_markup = get_first_expense_celebration_keyboard()
    else:
        message = MessageBuilder.build_expense_created_message(expense_data, expense, user)
        if not context.user_data.get("text_expense_tip_shown"):
            message += MSG_TEXT_EXPENSE_DISCOVERY
            context.user_data["text_expense_tip_shown"] = True
        elif should_show_text_expense_tip(context):
            message += MSG_TEXT_EXPENSE_TIP
            increment_tip_counter(context)
        reply_markup = get_add_another_keyboard()
```

- [ ] **Step 4: Run full test suite**

Run: `python3 -m pytest tests/ -v --timeout=30`
Expected: All tests pass

- [ ] **Step 5: Commit**

```bash
git add bot/handlers/expenses.py tests/test_onboarding.py
git commit -m "feat: add first-expense celebration to button-based expense flow"
```

---

### Task 5: Add first-expense celebration to text-based expense flow

**Files:**
- Modify: `bot/handlers/text_expense.py`
- Test: `tests/test_onboarding.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_onboarding.py`:

```python
class TestFirstExpenseCelebrationText:
    def test_text_celebration_message_format(self):
        from bot.utils.constants import MSG_FIRST_EXPENSE_CELEBRATION_TEXT

        result = MSG_FIRST_EXPENSE_CELEBRATION_TEXT.format(
            expense_line="✅ ☕ Продукты: 500 ₽ — кофе"
        )
        assert "🎉" in result
        assert "Первый расход" in result
        assert "+50000 зарплата" in result
        assert "Продукты" in result
```

- [ ] **Step 2: Run test**

Run: `python3 -m pytest tests/test_onboarding.py::TestFirstExpenseCelebrationText -v`
Expected: PASS

- [ ] **Step 3: Modify `_save_and_reply` in `text_expense.py`**

Add imports at the top of `bot/handlers/text_expense.py`:

```python
from bot.utils.analytics import track_event, EVENT_TEXT_EXPENSE, EVENT_FIRST_EXPENSE
from bot.utils.constants import MSG_FIRST_EXPENSE_CELEBRATION_TEXT
from bot.database import crud
```

Note: `track_event` and `EVENT_TEXT_EXPENSE` are already imported — add `EVENT_FIRST_EXPENSE`. `crud` is already imported. `MSG_FIRST_EXPENSE_CELEBRATION_TEXT` is new.

Modify `_save_and_reply` function. After the expense is saved and the standard `msg` is built (around line 195), before the `track_event` call (line 197), add the first-expense check:

```python
    # Check if this is the user's first expense (only for expense path, not income)
    is_first_expense = False
    if not parsed.is_income:
        expense_count = await crud.get_user_expense_count(session, user_id)
        if expense_count == 1:
            is_first_expense = True
            msg = MSG_FIRST_EXPENSE_CELEBRATION_TEXT.format(expense_line=msg)
            await track_event(
                session, user_id=user_id,
                event_type=EVENT_FIRST_EXPENSE,
                metadata={"via": "text"},
            )

    await track_event(session, user_id=user_id, event_type=EVENT_TEXT_EXPENSE, metadata={"amount": str(parsed.amount)})

    await update.message.reply_text(msg, parse_mode=HTML_PARSE_MODE)
```

Note: `_save_and_reply` already receives `session` as a parameter (line 149), so no extra session is needed — unlike `expenses.py`.

- [ ] **Step 4: Run full test suite**

Run: `python3 -m pytest tests/ -v --timeout=30`
Expected: All tests pass

- [ ] **Step 5: Commit**

```bash
git add bot/handlers/text_expense.py tests/test_onboarding.py
git commit -m "feat: add first-expense celebration to text-based expense flow"
```

---

### Task 6: Integration test and final verification

**Files:**
- Modify: `tests/test_onboarding.py`

- [ ] **Step 1: Write integration-style tests for the full onboarding flow**

Add to `tests/test_onboarding.py`:

```python
from decimal import Decimal
from bot.database import crud


class TestOnboardingFlow:
    async def test_new_user_has_zero_expenses(self, session, test_user):
        """Verify a fresh user has 0 expenses."""
        count = await crud.get_user_expense_count(session, test_user.id)
        assert count == 0

    async def test_after_first_expense_count_is_one(self, session, test_user, test_family):
        """After adding one expense, count should be 1 (triggers celebration)."""
        categories = await crud.get_categories(session, test_family.id)
        cat_id = categories[0].id
        await crud.create_expense(
            session, test_user.id, test_family.id, cat_id, Decimal("500"),
            description="кофе"
        )
        count = await crud.get_user_expense_count(session, test_user.id)
        assert count == 1

    async def test_after_second_expense_count_is_two(self, session, test_user, test_family):
        """After second expense, no celebration (count != 1)."""
        categories = await crud.get_categories(session, test_family.id)
        cat_id = categories[0].id
        await crud.create_expense(session, test_user.id, test_family.id, cat_id, Decimal("500"))
        await crud.create_expense(session, test_user.id, test_family.id, cat_id, Decimal("300"))
        count = await crud.get_user_expense_count(session, test_user.id)
        assert count == 2
```

- [ ] **Step 2: Run the full test suite**

Run: `python3 -m pytest tests/ -v --timeout=30`
Expected: All tests pass (230+ total)

- [ ] **Step 3: Run lint and type checks**

Run: `python3 -m flake8 bot/handlers/start.py bot/handlers/expenses.py bot/handlers/text_expense.py bot/utils/keyboards.py bot/utils/constants.py bot/database/crud.py --max-line-length=100`
Expected: No errors

Run: `python3 -m mypy bot/handlers/start.py bot/handlers/expenses.py bot/handlers/text_expense.py bot/utils/keyboards.py bot/database/crud.py --ignore-missing-imports`
Expected: No errors

- [ ] **Step 4: Commit**

```bash
git add tests/test_onboarding.py
git commit -m "test: add integration tests for onboarding flow"
```

- [ ] **Step 5: Final commit — update PROJECT_PLAN.md**

Update `docs/PROJECT_PLAN.md` to mark guided onboarding as complete and add a session log entry. Then:

```bash
git add docs/PROJECT_PLAN.md
git commit -m "docs: mark guided onboarding as complete in project plan"
```
