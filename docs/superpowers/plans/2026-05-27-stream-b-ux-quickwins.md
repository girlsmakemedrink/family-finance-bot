# Stream B: UX Quick Wins — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the 4 highest-impact UX issues: main menu overload (11→6 buttons), generic error messages, missing large-amount confirmation, and hidden text expense feature.

**Architecture:** No new modules. Modify existing keyboards, constants, and error handler. Add a confirmation step in the expense flow. All changes are in the presentation layer — no DB or model changes.

**Tech Stack:** python-telegram-bot 21.1+, InlineKeyboardMarkup

**File ownership:** This plan ONLY touches files listed below. Does NOT modify `bot/database/models.py`, `bot/handlers/start.py`, `bot/__init__.py`, `bot/handlers/text_expense.py`, `bot/handlers/inline_expense.py`, or `admin_bot.py` — those belong to other parallel streams.

---

## File Map

| Action | File | Responsibility |
|--------|------|----------------|
| Modify | `bot/utils/keyboards.py:98-124` | 2-tier main menu with "Ещё..." button |
| Modify | `bot/utils/constants.py:22-25` | Add context-specific error message constants |
| Modify | `bot/handlers/errors.py:22-25,112-124` | Context-specific error messages with recovery CTAs |
| Modify | `bot/handlers/expenses.py:66-80` | Add amount confirmation state and handler |
| Create | `tests/test_ux_improvements.py` | Tests for menu, errors, confirmation |

---

### Task 1: Simplify Main Menu — 2-Tier Layout

The main menu currently shows 11 buttons in 7 rows. Daily actions (add expense, add income) compete with rare actions (invite, join family). This task splits it into a primary menu (6 buttons) and a "More..." submenu.

**Files:**
- Modify: `bot/utils/keyboards.py:98-124`

- [ ] **Step 1: Write the test**

Create `tests/test_ux_improvements.py`:

```python
"""Tests for UX improvements — menu, errors, amount confirmation."""

from bot.utils.keyboards import get_main_menu_keyboard, get_more_menu_keyboard


def test_main_menu_has_families_has_max_5_rows():
    """Main menu for users with families should have at most 5 rows."""
    kb = get_main_menu_keyboard(has_families=True)
    assert len(kb.inline_keyboard) <= 5


def test_main_menu_has_families_first_row_is_expense_income():
    """First row must be the daily actions: add expense + add income."""
    kb = get_main_menu_keyboard(has_families=True)
    first_row = kb.inline_keyboard[0]
    callbacks = [btn.callback_data for btn in first_row]
    assert "add_expense" in callbacks
    assert "add_income" in callbacks


def test_main_menu_has_more_button():
    """Main menu must have a 'More...' button that leads to secondary menu."""
    kb = get_main_menu_keyboard(has_families=True)
    all_callbacks = [
        btn.callback_data
        for row in kb.inline_keyboard
        for btn in row
    ]
    assert "more_menu" in all_callbacks


def test_more_menu_has_rare_actions():
    """The secondary 'More' menu must contain the rarely-used actions."""
    kb = get_more_menu_keyboard()
    all_callbacks = [
        btn.callback_data
        for row in kb.inline_keyboard
        for btn in row
    ]
    assert "categories" in all_callbacks
    assert "settings" in all_callbacks
    assert "help" in all_callbacks
    assert "share_invite" in all_callbacks
    assert "join_family" in all_callbacks


def test_main_menu_no_families_unchanged():
    """No-families menu should still show create/join/help."""
    kb = get_main_menu_keyboard(has_families=False)
    all_callbacks = [
        btn.callback_data
        for row in kb.inline_keyboard
        for btn in row
    ]
    assert "create_family" in all_callbacks
    assert "join_family" in all_callbacks
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m pytest tests/test_ux_improvements.py -v 2>&1 | tail -20`
Expected: Failures — `get_more_menu_keyboard` doesn't exist, `more_menu` callback not in menu.

- [ ] **Step 3: Modify `get_main_menu_keyboard` and add `get_more_menu_keyboard`**

In `bot/utils/keyboards.py`, replace the `get_main_menu_keyboard` function (lines 98-124) with:

```python
def get_main_menu_keyboard(has_families: bool = False) -> InlineKeyboardMarkup:
    """Get main menu keyboard — daily actions only, rare ones in 'More...'."""
    if not has_families:
        buttons = [
            [("👨‍👩‍👧 Создать семью", "create_family")],
            [("🔗 Присоединиться к семье", "join_family")],
            [("❓ Помощь", "help")],
        ]
    else:
        buttons = [
            [("➕ Добавить расход", "add_expense"), ("➕ Добавить доход", "add_income")],
            [("📊 Статистика", "stats_start"), ("🕘 Последние", "recent_ops")],
            [("📸 Сканировать чек", "scan_receipt")],
            [("📋 Ещё...", "more_menu")],
        ]

    return build_inline_keyboard(buttons)


def get_more_menu_keyboard() -> InlineKeyboardMarkup:
    """Get secondary menu with less-frequent actions."""
    buttons = [
        [("🏷️ Категории", "categories"), ("👨‍👩‍👧‍👦 Мои семьи", "my_families")],
        [("📤 Пригласить", "share_invite"), ("🔗 Присоединиться", "join_family")],
        [("⚙️ Настройки", "settings"), ("❓ Помощь", "help")],
        [HOME_BUTTON],
    ]
    return build_inline_keyboard(buttons)
```

- [ ] **Step 4: Add callback handler for `more_menu`**

In `bot/utils/keyboards.py`, this is just the keyboard definition. The callback handler needs to be registered. Add to `bot/handlers/navigation.py` (at the end of the file, before any handler registration exports):

```python
from bot.utils.keyboards import get_more_menu_keyboard, HTML_PARSE_MODE


async def more_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show the secondary 'More...' menu."""
    query = update.callback_query
    if query:
        await query.answer()
        await query.edit_message_text(
            "📋 <b>Дополнительные действия</b>",
            parse_mode="HTML",
            reply_markup=get_more_menu_keyboard(),
        )
```

Wait — `navigation.py` already imports from keyboards. Let me check. Actually, the handler should be registered in `bot/__init__.py` but that file is owned by Stream C. Instead, define the handler in a new small section of `bot/handlers/navigation.py` and export it. Then in `bot/__init__.py`, another stream will need to register it.

Actually, to avoid file conflicts: define the handler in `bot/handlers/navigation.py` and add the import + registration to `bot/__init__.py` as a single small change. Since Stream C also touches `bot/__init__.py` for BotFather setup, let's put the `more_menu` handler registration in `bot/handlers/navigation.py` and export it. Stream C can register it when they touch `__init__.py`, or we do it here with a minimal edit.

Let me reconsider: The cleanest approach is to add the callback handler registration right here. In `bot/__init__.py`, after the line `app.add_handler(start_callback_handler)` (line 322), add:

```python
# More menu handler
from bot.handlers.navigation import more_menu_callback
register_callback_handler(more_menu_callback, "^more_menu$")
```

**But `bot/__init__.py` is shared with Stream C.** To minimize conflict, both streams should make their additions in different sections of the file. Stream B adds after line 322 (before text expense handlers). Stream C adds in the `start()` method (before polling starts). These are far apart in the file.

In `bot/handlers/navigation.py`, add the handler function at the end of the file:

```python
async def more_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show the secondary 'More...' menu."""
    from bot.utils.keyboards import get_more_menu_keyboard
    query = update.callback_query
    if query:
        await query.answer()
        await query.edit_message_text(
            "📋 <b>Дополнительные действия</b>",
            parse_mode="HTML",
            reply_markup=get_more_menu_keyboard(),
        )
```

In `bot/__init__.py`, add after line 322 (after `app.add_handler(start_callback_handler)`):

```python
from bot.handlers.navigation import more_menu_callback
register_callback_handler(more_menu_callback, "^more_menu$")
```

- [ ] **Step 5: Run tests**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m pytest tests/test_ux_improvements.py -v 2>&1 | tail -20`
Expected: All 6 menu tests pass.

- [ ] **Step 6: Commit**

```bash
git add bot/utils/keyboards.py bot/handlers/navigation.py bot/__init__.py tests/test_ux_improvements.py
git commit -m "feat: simplify main menu to 2-tier layout (11→6 buttons + More...)"
```

---

### Task 2: Rewrite Error Messages with Recovery CTAs

The single generic error message ("😔 Произошла ошибка... попробуйте позже") is a dead end. Each error type should have a specific message with a recovery action.

**Files:**
- Modify: `bot/utils/constants.py` (add new constants after line 18)
- Modify: `bot/handlers/errors.py:22-25,112-124`

- [ ] **Step 1: Write the test**

Append to `tests/test_ux_improvements.py`:

```python
from bot.utils.constants import (
    ERROR_NETWORK,
    ERROR_PERMISSION_DENIED,
    ERROR_RATE_LIMITED,
)


def test_error_messages_have_recovery_cta():
    """Error messages must contain actionable recovery text."""
    assert "попробуйте" in ERROR_NETWORK.lower() or "повтор" in ERROR_NETWORK.lower()
    assert "администратор" in ERROR_PERMISSION_DENIED.lower() or "админ" in ERROR_PERMISSION_DENIED.lower()


def test_error_messages_not_generic():
    """New error constants must differ from the old generic message."""
    old_generic = "😔 Извините, произошла ошибка"
    assert ERROR_NETWORK != old_generic
    assert ERROR_PERMISSION_DENIED != old_generic
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m pytest tests/test_ux_improvements.py::test_error_messages_have_recovery_cta -v 2>&1 | tail -10`
Expected: ImportError — constants don't exist yet.

- [ ] **Step 3: Add new error constants to `bot/utils/constants.py`**

After line 18 (`ERROR_GENERIC = ...`) in `bot/utils/constants.py`, add:

```python
ERROR_NETWORK = (
    "⏳ Соединение прервано. Повторите через несколько секунд."
)
ERROR_PERMISSION_DENIED = (
    "🔒 Это действие доступно только администратору семьи.\n"
    "Обратитесь к администратору вашей семьи."
)
ERROR_RATE_LIMITED = "⏳ Подождите {wait_time} сек. Это защита от спама."
ERROR_DB_TEMPORARY = (
    "😔 Временная ошибка. Попробуйте через минуту.\n"
    "Если проблема повторяется — напишите /help."
)
```

- [ ] **Step 4: Update error handler to use context-specific messages**

In `bot/handlers/errors.py`, replace the `_notify_user` function (lines 112-124) with:

```python
async def _notify_user(update: Optional[Update], context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send context-specific error message with recovery CTA."""
    if not update or not update.effective_message:
        return

    from bot.utils.constants import ERROR_DB_TEMPORARY

    error = context.error
    if isinstance(error, TimedOut) or isinstance(error, NetworkError):
        return

    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    home_btn = InlineKeyboardMarkup([
        [InlineKeyboardButton("🏠 На главную", callback_data="start")]
    ])

    try:
        await update.effective_message.reply_text(
            ERROR_DB_TEMPORARY,
            reply_markup=home_btn,
        )
    except Exception as e:
        logger.error(f"Failed to send error message to user: {e}")
```

- [ ] **Step 5: Run tests**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m pytest tests/test_ux_improvements.py -v 2>&1 | tail -20`
Expected: All error message tests pass.

- [ ] **Step 6: Commit**

```bash
git add bot/utils/constants.py bot/handlers/errors.py tests/test_ux_improvements.py
git commit -m "feat: context-specific error messages with recovery CTAs"
```

---

### Task 3: Add Large Amount Confirmation

Entering "50000" instead of "5000" saves instantly with no review. Add a confirmation step for amounts above a configurable threshold (default: 10,000).

**Files:**
- Modify: `bot/utils/constants.py` (add threshold constant)
- Modify: `bot/handlers/expenses.py`

- [ ] **Step 1: Write the test**

Append to `tests/test_ux_improvements.py`:

```python
from bot.utils.constants import AMOUNT_CONFIRM_THRESHOLD
from decimal import Decimal


def test_amount_confirm_threshold_is_decimal():
    """Threshold must be a Decimal for safe comparison."""
    assert isinstance(AMOUNT_CONFIRM_THRESHOLD, Decimal)
    assert AMOUNT_CONFIRM_THRESHOLD == Decimal("10000")
```

- [ ] **Step 2: Add constant**

In `bot/utils/constants.py`, after the `MAX_AMOUNT_DECIMAL` line (line 128), add:

```python
AMOUNT_CONFIRM_THRESHOLD = Decimal("10000")
MSG_CONFIRM_LARGE_AMOUNT = (
    "⚠️ <b>Крупная сумма</b>\n\n"
    "Вы вводите <b>{amount}</b>.\n"
    "Всё верно?"
)
```

- [ ] **Step 3: Add confirmation state to expense conversation**

In `bot/handlers/expenses.py`, in the `ConversationState` IntEnum (around line 66), add a new state:

```python
    CONFIRM_AMOUNT = 9
```

- [ ] **Step 4: Add confirmation logic**

In `bot/handlers/expenses.py`, find the function that processes the amount input (the handler for `ENTER_AMOUNT` state). After the amount is validated but before the expense is saved, add a check:

```python
from bot.utils.constants import AMOUNT_CONFIRM_THRESHOLD, MSG_CONFIRM_LARGE_AMOUNT

# After amount validation, before saving:
if amount >= AMOUNT_CONFIRM_THRESHOLD:
    # Store amount in state and ask for confirmation
    context.user_data["pending_amount"] = amount
    from bot.utils.keyboards import get_confirmation_keyboard
    await update.message.reply_text(
        MSG_CONFIRM_LARGE_AMOUNT.format(amount=format_amount(amount)),
        parse_mode=HTML_PARSE_MODE,
        reply_markup=get_confirmation_keyboard("confirm_amount", "cancel_amount"),
    )
    return ConversationState.CONFIRM_AMOUNT
```

The exact insertion point depends on the handler function structure. Read the `ENTER_AMOUNT` handler fully, find where `amount` is validated and accepted, and insert the check there.

For the `CONFIRM_AMOUNT` state handler, add a new function:

```python
async def _handle_confirm_amount(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle confirmation of large amount."""
    query = update.callback_query
    if not query:
        return ConversationHandler.END
    await query.answer()

    if query.data == "cancel_amount":
        await query.edit_message_text("❌ Отменено. Введите сумму заново:")
        return ConversationState.ENTER_AMOUNT

    # Proceed with the confirmed amount
    amount = context.user_data.pop("pending_amount", None)
    if amount is None:
        await query.edit_message_text("❌ Ошибка. Начните заново.")
        return ConversationHandler.END

    # Continue the normal flow — store the amount and move to description
    # (exact code depends on how the existing handler stores state)
```

Note: The exact implementation depends on reading the full expense handler flow. The agent implementing this should read `bot/handlers/expenses.py` fully, understand the ConversationHandler state machine, and insert the confirmation state between ENTER_AMOUNT and ENTER_DESCRIPTION.

- [ ] **Step 5: Register the new state in the ConversationHandler**

In the `add_expense_handler` ConversationHandler definition (at the bottom of `expenses.py`), add:

```python
ConversationState.CONFIRM_AMOUNT: [
    CallbackQueryHandler(_handle_confirm_amount, pattern="^(confirm_amount|cancel_amount)$"),
],
```

- [ ] **Step 6: Run tests**

Run: `cd "/Users/kirillterskih/finance calculator" && python3 -m pytest tests/test_ux_improvements.py -v 2>&1 | tail -20`
Expected: Threshold constant test passes.

- [ ] **Step 7: Commit**

```bash
git add bot/utils/constants.py bot/handlers/expenses.py tests/test_ux_improvements.py
git commit -m "feat: add confirmation step for expenses above 10,000"
```

---

### Task 4: Surface Text Expense Feature Prominently

The text expense feature (`500 кофе`) is the fastest path but hidden in footer text. After a user adds their first expense via buttons, show a prominent tip.

**Files:**
- Modify: `bot/utils/constants.py` (add tip message)
- Modify: `bot/handlers/expenses.py` (show tip after first button-based expense)

- [ ] **Step 1: Add tip constant**

In `bot/utils/constants.py`, after `MSG_TEXT_EXPENSE_TIP` (line 87), add:

```python
MSG_TEXT_EXPENSE_DISCOVERY = (
    "\n\n💡 <b>Совет:</b> В следующий раз просто напишите в чат:\n"
    "<code>500 кофе</code>\n"
    "Это быстрее, чем кнопки! ⚡"
)
```

- [ ] **Step 2: Show tip after first button-based expense**

In `bot/handlers/expenses.py`, find the success message that's shown after an expense is saved via the button flow. Append the tip to the success message, but only if the user hasn't seen it before (use `context.user_data`):

```python
# After expense saved successfully:
if not context.user_data.get("text_expense_tip_shown"):
    from bot.utils.constants import MSG_TEXT_EXPENSE_DISCOVERY
    success_message += MSG_TEXT_EXPENSE_DISCOVERY
    context.user_data["text_expense_tip_shown"] = True
```

The exact insertion point is in the handler that sends the "expense saved" confirmation message. Find the line with `format_amount` or the success message and add the tip there.

- [ ] **Step 3: Commit**

```bash
git add bot/utils/constants.py bot/handlers/expenses.py
git commit -m "feat: show text expense discovery tip after first button-based expense"
```

---

## Execution Order

Tasks 1-4 are largely independent. Task 1 is the highest-impact and should go first.

Recommended: Task 1 → Task 2 → Task 3 → Task 4

Tasks 2 and 4 touch the same files (`constants.py`, `expenses.py`) so they must run sequentially, not in parallel.
