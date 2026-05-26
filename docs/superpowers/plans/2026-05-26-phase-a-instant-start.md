# Phase A: «Мгновенный старт» Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Eliminate onboarding friction and enable 1-message expense tracking so new users can start recording expenses within seconds of opening the bot.

**Architecture:** Four independent features delivered in order: (1) auto-create personal family on `/start` so users skip manual setup, (2) free-text expense parser that creates transactions from messages like `500 кофе`, (3) deep link invitations for families, (4) daily expense digest via scheduler. Each feature is independently testable and deployable.

**Tech Stack:** Python 3.11+, python-telegram-bot 21.x, SQLAlchemy 2.0 async, Alembic, pytest (asyncio_mode=auto), aiosqlite (test)

---

## File Structure

### New Files
| File | Responsibility |
|------|----------------|
| `bot/utils/text_parser.py` | Pure parsing logic: extract amount, description, income flag from free text |
| `bot/handlers/text_expense.py` | Telegram MessageHandler that uses text_parser to create expenses from chat messages |
| `tests/test_text_parser.py` | Unit tests for text_parser (no DB, no mocking) |
| `tests/test_text_expense.py` | Integration tests for text_expense handler |
| `tests/test_onboarding.py` | Tests for auto-family creation and tip display |
| `tests/test_deep_links.py` | Tests for deep link join flow |
| `tests/test_daily_digest.py` | Tests for daily digest formatter and scheduler logic |
| `alembic/versions/xxxx_add_daily_summary_fields.py` | Migration for daily_summary_enabled/time fields |

### Modified Files
| File | Changes |
|------|---------|
| `bot/utils/constants.py` | Add `CATEGORY_KEYWORDS`, `INCOME_CATEGORY_KEYWORDS`, new messages for onboarding/text-expense/deep-links/daily-digest |
| `bot/handlers/start.py` | Auto-create family on new user; parse `join_` deep link args |
| `bot/handlers/expenses.py` | Show text-expense tip after saving via buttons (first 3 times) |
| `bot/__init__.py` | Register `text_expense_handler` after all other handlers; import deep link changes |
| `bot/handlers/family_settings.py` | Add "📤 Пригласить в семью" button with deep link generation |
| `bot/utils/keyboards.py` | Update `get_family_settings_keyboard` with invite button; add `get_daily_summary_time_keyboard` |
| `bot/database/models.py` | Add `daily_summary_enabled`, `daily_summary_time` fields to `User` |
| `bot/database/crud.py` | Add `get_user_daily_summary_data()` |
| `bot/utils/formatters.py` | Add `format_daily_digest()` |
| `bot/scheduler.py` | Add `check_and_send_daily_digests()` alongside monthly |
| `bot/handlers/settings.py` | Add daily digest toggle handler |

---

## Feature 1: A2 — Frictionless Onboarding

### Task 1: Auto-create personal family on /start — tests

**Files:**
- Create: `tests/test_onboarding.py`

- [ ] **Step 1: Write tests for auto-family creation**

```python
"""Tests for frictionless onboarding — auto-family creation on /start."""

from unittest.mock import AsyncMock, MagicMock, patch

from bot.database import crud
from bot.database.models import RoleEnum


class TestAutoFamilyCreation:
    """Test that new users get a personal family automatically."""

    async def test_new_user_gets_auto_family(self, test_session, mock_settings):
        """New user should have a family 'Мои финансы' after _get_or_create_user."""
        from bot.handlers.start import _get_or_create_user_with_family

        user, is_new, family = await _get_or_create_user_with_family(
            test_session, telegram_id=999888777, full_name="Новый Юзер", username="newuser"
        )

        assert is_new is True
        assert user is not None

        families = await crud.get_user_families(test_session, user.id)
        assert len(families) == 1
        assert families[0].name == "Мои финансы"

        is_admin = await crud.is_family_admin(test_session, user.id, families[0].id)
        assert is_admin is True

    async def test_existing_user_no_duplicate_family(self, test_session, test_user, mock_settings):
        """Existing user should NOT get another auto-family."""
        from bot.handlers.start import _get_or_create_user_with_family

        user, is_new, family = await _get_or_create_user_with_family(
            test_session, telegram_id=test_user.telegram_id, full_name=test_user.name, username=test_user.username
        )

        assert is_new is False
        assert family is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_onboarding.py -v`
Expected: FAIL — `_get_or_create_user_with_family` does not exist yet

- [ ] **Step 3: Commit test file**

```bash
git add tests/test_onboarding.py
git commit -m "test: add onboarding auto-family creation tests"
```

---

### Task 2: Implement auto-family creation in start.py

**Files:**
- Modify: `bot/handlers/start.py`
- Modify: `bot/utils/constants.py`

- [ ] **Step 4: Add new constants for onboarding messages**

In `bot/utils/constants.py`, add after `MSG_WITHOUT_FAMILIES`:

```python
# Auto-created family name
AUTO_FAMILY_NAME = "Мои финансы"

# New streamlined welcome for new users
WELCOME_NEW_USER_WITH_FAMILY = (
    "👋 Привет, <b>{name}</b>! Я помогу вести бюджет.\n\n"
    "Просто напиши расход — например:\n"
    "<code>500 кофе</code>\n"
    "<code>такси 350</code>\n\n"
    "Или нажми кнопку ниже 👇"
)

# Tip shown after adding expense via buttons
MSG_TEXT_EXPENSE_TIP = "\n\n💡 <b>Совет:</b> можно просто написать «500 кофе» в чат, без кнопок!"
```

- [ ] **Step 5: Add `_get_or_create_user_with_family` function in start.py**

In `bot/handlers/start.py`, add import for `AUTO_FAMILY_NAME` and `WELCOME_NEW_USER_WITH_FAMILY` from constants. Add import for `RoleEnum` from `bot.database.models`. Then add a new function after `_get_or_create_user`:

```python
async def _get_or_create_user_with_family(
    session, telegram_id: int, full_name: str, username: Optional[str]
) -> Tuple[object, bool, Optional[object]]:
    """Get existing user or create new one with auto-family.

    Returns:
        Tuple of (user, is_new_user, auto_created_family_or_None)
    """
    user, is_new = await _get_or_create_user(session, telegram_id, full_name, username)

    if not is_new:
        return user, False, None

    family = await crud.create_family(session, name=AUTO_FAMILY_NAME)
    await crud.add_family_member(session, user_id=user.id, family_id=family.id, role=RoleEnum.ADMIN)
    await session.commit()

    logger.info(f"Auto-created family '{AUTO_FAMILY_NAME}' for new user {user.id}")
    return user, True, family
```

- [ ] **Step 6: Update `_process_start_command` to use the new function**

In `_process_start_command`, replace the call to `_get_or_create_user` with `_get_or_create_user_with_family`. Update the `_build_welcome_message` logic: when `is_new_user` is True, use `WELCOME_NEW_USER_WITH_FAMILY` instead of `WELCOME_NEW_USER`.

In `_build_welcome_message`, change the `is_new_user` branch:

```python
def _build_welcome_message(user, families, is_new_user: bool = False) -> str:
    if is_new_user:
        message = WELCOME_NEW_USER_WITH_FAMILY.format(name=user.name)
    else:
        message = WELCOME_RETURNING_USER.format(name=user.name)

    if families:
        families_list = format_families_list(families)
        message += MSG_WITH_FAMILIES.format(families_list=families_list)
    else:
        message += MSG_WITHOUT_FAMILIES

    return message
```

In `process_with_session`, replace:
```python
user, is_new_user = await _get_or_create_user(
    session, telegram_id, full_name, username
)
```
with:
```python
user, is_new_user, _ = await _get_or_create_user_with_family(
    session, telegram_id, full_name, username
)
```

- [ ] **Step 7: Run tests**

Run: `pytest tests/test_onboarding.py -v`
Expected: PASS

- [ ] **Step 8: Commit**

```bash
git add bot/handlers/start.py bot/utils/constants.py
git commit -m "feat(onboarding): auto-create personal family on /start"
```

---

### Task 3: Text expense tip after button-based expense — tests

**Files:**
- Modify: `tests/test_onboarding.py`

- [ ] **Step 9: Add tip counter tests**

Append to `tests/test_onboarding.py`:

```python
class TestTextExpenseTip:
    """Test that tip is shown for first 3 button-based expenses."""

    def test_should_show_tip_first_time(self):
        from bot.handlers.expenses import should_show_text_expense_tip
        context = MagicMock()
        context.user_data = {}
        assert should_show_text_expense_tip(context) is True

    def test_should_show_tip_second_time(self):
        from bot.handlers.expenses import should_show_text_expense_tip
        context = MagicMock()
        context.user_data = {"tips_shown": 1}
        assert should_show_text_expense_tip(context) is True

    def test_should_show_tip_third_time(self):
        from bot.handlers.expenses import should_show_text_expense_tip
        context = MagicMock()
        context.user_data = {"tips_shown": 2}
        assert should_show_text_expense_tip(context) is True

    def test_should_not_show_tip_fourth_time(self):
        from bot.handlers.expenses import should_show_text_expense_tip
        context = MagicMock()
        context.user_data = {"tips_shown": 3}
        assert should_show_text_expense_tip(context) is False

    def test_increment_tip_counter(self):
        from bot.handlers.expenses import increment_tip_counter
        context = MagicMock()
        context.user_data = {}
        increment_tip_counter(context)
        assert context.user_data["tips_shown"] == 1

    def test_increment_tip_counter_existing(self):
        from bot.handlers.expenses import increment_tip_counter
        context = MagicMock()
        context.user_data = {"tips_shown": 2}
        increment_tip_counter(context)
        assert context.user_data["tips_shown"] == 3
```

- [ ] **Step 10: Run tests to verify they fail**

Run: `pytest tests/test_onboarding.py::TestTextExpenseTip -v`
Expected: FAIL — functions don't exist yet

---

### Task 4: Implement tip display in expenses handler

**Files:**
- Modify: `bot/handlers/expenses.py`

- [ ] **Step 11: Add tip helper functions in expenses.py**

Near the top of `bot/handlers/expenses.py`, after the imports, add import for `MSG_TEXT_EXPENSE_TIP` from constants. Then add these functions in the helper section:

```python
MAX_TIPS_SHOWN = 3


def should_show_text_expense_tip(context: ContextTypes.DEFAULT_TYPE) -> bool:
    return context.user_data.get("tips_shown", 0) < MAX_TIPS_SHOWN


def increment_tip_counter(context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data["tips_shown"] = context.user_data.get("tips_shown", 0) + 1
```

- [ ] **Step 12: Append tip to expense success message**

In `description_received` (around line 1394-1421), after building the `message` with `MessageBuilder.build_expense_created_message(...)`, add:

```python
    if should_show_text_expense_tip(context):
        message += MSG_TEXT_EXPENSE_TIP
        increment_tip_counter(context)
```

Do the same in the `skip_description` path (around line 1324-1343), after `message = MessageBuilder.build_expense_created_message(...)`:

```python
    if should_show_text_expense_tip(context):
        message += MSG_TEXT_EXPENSE_TIP
        increment_tip_counter(context)
```

- [ ] **Step 13: Run all onboarding tests**

Run: `pytest tests/test_onboarding.py -v`
Expected: PASS

- [ ] **Step 14: Run full test suite to check for regressions**

Run: `pytest -v`
Expected: All existing tests PASS

- [ ] **Step 15: Commit**

```bash
git add bot/handlers/expenses.py bot/utils/constants.py tests/test_onboarding.py
git commit -m "feat(onboarding): show text-expense tip after button-based expenses"
```

---

## Feature 2: A1 — Free-Text Expense Parsing

### Task 5: Category keywords dictionary

**Files:**
- Modify: `bot/utils/constants.py`

- [ ] **Step 16: Add CATEGORY_KEYWORDS and INCOME_CATEGORY_KEYWORDS to constants.py**

Append to `bot/utils/constants.py`:

```python
# ============================================================================
# Text Expense Parsing — Category Keywords
# ============================================================================

CATEGORY_KEYWORDS: Dict[str, list[str]] = {
    "Продукты": [
        "кофе", "кафе", "ресторан", "обед", "завтрак", "ужин", "продукты",
        "магазин", "пятёрочка", "пятерочка", "перекрёсток", "перекресток",
        "ашан", "вкусвилл", "столовая", "еда", "пицца", "бургер", "суши",
        "фастфуд", "доставка еды", "супермаркет", "лента", "дикси",
        "мясо", "хлеб", "молоко", "макдоналдс",
    ],
    "Транспорт": [
        "такси", "метро", "автобус", "бензин", "парковка", "яндекс го",
        "убер", "каршеринг", "электричка", "поезд", "самолёт", "самолет",
        "билет на поезд", "проезд", "трамвай", "троллейбус",
    ],
    "Здоровье": [
        "аптека", "врач", "стоматолог", "клиника", "анализы", "лекарства",
        "больница", "медицина", "витамины", "линзы",
    ],
    "Развлечения": [
        "кино", "театр", "бар", "клуб", "концерт", "игра", "музей",
        "билет", "подписка", "netflix", "spotify", "кинотеатр",
    ],
    "Одежда": [
        "одежда", "обувь", "куртка", "джинсы", "футболка", "платье",
        "кроссовки", "сумка",
    ],
}

INCOME_CATEGORY_KEYWORDS: Dict[str, list[str]] = {
    "Зарплата": ["зарплата", "зп", "оклад", "аванс"],
    "Премия": ["премия", "бонус"],
    "Подарки": ["подарок", "подарки"],
    "Кэшбэк": ["кэшбэк", "кешбэк", "cashback", "возврат"],
}

# Text expense confirmation message
MSG_TEXT_EXPENSE_SAVED = "✅ {icon} {category}: {amount} — {description}"
MSG_TEXT_EXPENSE_SAVED_NO_DESC = "✅ {icon} {category}: {amount}"
MSG_TEXT_INCOME_SAVED = "✅ Доход: {amount} — {description}"
MSG_TEXT_INCOME_SAVED_NO_DESC = "✅ Доход: {amount}"
MSG_TEXT_EXPENSE_SELECT_CATEGORY = (
    "💰 <b>Сумма:</b> {amount}\n"
    "📝 <b>Описание:</b> {description}\n\n"
    "Выберите категорию:"
)
MSG_TEXT_EXPENSE_SELECT_FAMILY = (
    "💰 <b>Сумма:</b> {amount}\n"
    "📝 <b>Описание:</b> {description}\n\n"
    "Выберите семью:"
)
```

- [ ] **Step 17: Commit**

```bash
git add bot/utils/constants.py
git commit -m "feat(text-expense): add category keywords dictionary"
```

---

### Task 6: Text parser — tests

**Files:**
- Create: `tests/test_text_parser.py`

- [ ] **Step 18: Write unit tests for text_parser**

```python
"""Unit tests for free-text expense parser (pure logic, no DB)."""

from decimal import Decimal

from bot.utils.text_parser import parse_transaction_text, ParsedTransaction


class TestParseTransactionText:
    """Test free-text parsing of expenses and incomes."""

    # --- Basic formats from spec ---

    def test_amount_first_then_description(self):
        result = parse_transaction_text("500 кофе")
        assert result == ParsedTransaction(amount=Decimal("500"), description="кофе", is_income=False)

    def test_description_first_then_amount(self):
        result = parse_transaction_text("такси 350")
        assert result == ParsedTransaction(amount=Decimal("350"), description="такси", is_income=False)

    def test_multiword_description_with_currency_suffix(self):
        result = parse_transaction_text("обед в столовой 280р")
        assert result == ParsedTransaction(amount=Decimal("280"), description="обед в столовой", is_income=False)

    def test_amount_first_multiword_description(self):
        result = parse_transaction_text("1200 продукты пятёрочка")
        assert result == ParsedTransaction(amount=Decimal("1200"), description="продукты пятёрочка", is_income=False)

    def test_income_with_plus_prefix(self):
        result = parse_transaction_text("+50000 зарплата")
        assert result == ParsedTransaction(amount=Decimal("50000"), description="зарплата", is_income=True)

    # --- Currency suffixes ---

    def test_ruble_sign_suffix(self):
        result = parse_transaction_text("300₽ метро")
        assert result.amount == Decimal("300")

    def test_rub_suffix(self):
        result = parse_transaction_text("300руб метро")
        assert result.amount == Decimal("300")

    def test_dollar_suffix(self):
        result = parse_transaction_text("50$ lunch")
        assert result.amount == Decimal("50")

    def test_euro_suffix(self):
        result = parse_transaction_text("25€ кофе")
        assert result.amount == Decimal("25")

    # --- Thousands separator ---

    def test_space_thousands_separator(self):
        result = parse_transaction_text("1 200 продукты")
        assert result.amount == Decimal("1200")
        assert result.description == "продукты"

    def test_large_space_separated(self):
        result = parse_transaction_text("50 000 аренда")
        assert result.amount == Decimal("50000")

    # --- Decimal amounts ---

    def test_decimal_with_dot(self):
        result = parse_transaction_text("199.99 подписка")
        assert result.amount == Decimal("199.99")

    def test_decimal_with_comma(self):
        result = parse_transaction_text("199,50 подписка")
        assert result.amount == Decimal("199.50")

    # --- Edge cases ---

    def test_no_number_returns_none(self):
        assert parse_transaction_text("просто текст без цифр") is None

    def test_empty_string_returns_none(self):
        assert parse_transaction_text("") is None

    def test_whitespace_only_returns_none(self):
        assert parse_transaction_text("   ") is None

    def test_zero_amount_returns_none(self):
        assert parse_transaction_text("0 кофе") is None

    def test_negative_amount_returns_none(self):
        assert parse_transaction_text("-500 кофе") is None

    def test_amount_exceeds_max_returns_none(self):
        assert parse_transaction_text("9999999999 кофе") is None

    def test_only_number_no_description(self):
        result = parse_transaction_text("500")
        assert result.amount == Decimal("500")
        assert result.description == ""

    def test_income_only_number(self):
        result = parse_transaction_text("+1000")
        assert result.amount == Decimal("1000")
        assert result.is_income is True

    def test_strips_whitespace(self):
        result = parse_transaction_text("  500 кофе  ")
        assert result.amount == Decimal("500")
        assert result.description == "кофе"


class TestMatchCategory:
    """Test keyword-based category matching."""

    def test_match_food_category(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("кофе в старбаксе", CATEGORY_KEYWORDS)
        assert result == "Продукты"

    def test_match_transport_category(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("такси до работы", CATEGORY_KEYWORDS)
        assert result == "Транспорт"

    def test_match_health_category(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("аптека лекарства", CATEGORY_KEYWORDS)
        assert result == "Здоровье"

    def test_no_match_returns_none(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("что-то непонятное", CATEGORY_KEYWORDS)
        assert result is None

    def test_case_insensitive(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import CATEGORY_KEYWORDS

        result = match_category_by_keywords("ТАКСИ домой", CATEGORY_KEYWORDS)
        assert result == "Транспорт"

    def test_match_income_category(self):
        from bot.utils.text_parser import match_category_by_keywords
        from bot.utils.constants import INCOME_CATEGORY_KEYWORDS

        result = match_category_by_keywords("зарплата за май", INCOME_CATEGORY_KEYWORDS)
        assert result == "Зарплата"
```

- [ ] **Step 19: Run tests to verify they fail**

Run: `pytest tests/test_text_parser.py -v`
Expected: FAIL — `bot.utils.text_parser` module does not exist

- [ ] **Step 20: Commit**

```bash
git add tests/test_text_parser.py
git commit -m "test: add text parser unit tests"
```

---

### Task 7: Text parser — implementation

**Files:**
- Create: `bot/utils/text_parser.py`

- [ ] **Step 21: Implement text_parser.py**

```python
"""Free-text transaction parser.

Extracts amount, description, and income/expense type from messages like:
  500 кофе          → expense 500, "кофе"
  такси 350         → expense 350, "такси"
  +50000 зарплата   → income 50000, "зарплата"
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Dict, Optional

from bot.utils.constants import MAX_AMOUNT_DECIMAL

_CURRENCY_SUFFIX = r"(?:₽|р\.?|руб\.?|\$|€)"

_AMOUNT_WITH_SPACES = re.compile(
    r"(\d{1,3}(?:\s\d{3})+)"
    r"([.,]\d{1,2})?"
    r"\s*" + _CURRENCY_SUFFIX + r"?"
)

_AMOUNT_SIMPLE = re.compile(
    r"(\d+)"
    r"([.,]\d{1,2})?"
    r"\s*" + _CURRENCY_SUFFIX + r"?"
)


@dataclass(frozen=True)
class ParsedTransaction:
    amount: Decimal
    description: str
    is_income: bool


def _try_extract_amount(text: str, pattern: re.Pattern) -> Optional[tuple[Decimal, int, int]]:
    """Try to extract amount using given pattern. Returns (amount, start, end) or None."""
    match = pattern.search(text)
    if not match:
        return None

    int_part = match.group(1).replace(" ", "")
    dec_part = (match.group(2) or "").replace(",", ".")
    try:
        amount = Decimal(int_part + dec_part)
    except InvalidOperation:
        return None

    if amount <= 0 or amount > MAX_AMOUNT_DECIMAL:
        return None

    return amount, match.start(), match.end()


def parse_transaction_text(text: str) -> Optional[ParsedTransaction]:
    """Parse free-form text into a transaction."""
    text = text.strip()
    if not text:
        return None

    is_income = text.startswith("+")
    if is_income:
        text = text[1:].lstrip()

    for pattern in (_AMOUNT_WITH_SPACES, _AMOUNT_SIMPLE):
        result = _try_extract_amount(text, pattern)
        if result is None:
            continue

        amount, start, end = result
        desc = (text[:start] + " " + text[end:]).strip()
        desc = re.sub(r"\s+", " ", desc)

        return ParsedTransaction(amount=amount, description=desc, is_income=is_income)

    return None


def match_category_by_keywords(
    description: str, keywords_map: Dict[str, list[str]]
) -> Optional[str]:
    """Match description text to a category name using keyword lookup.

    Args:
        description: Transaction description text.
        keywords_map: Dict mapping category names to keyword lists.

    Returns:
        Matched category name or None.
    """
    desc_lower = description.lower()
    for category_name, keywords in keywords_map.items():
        for keyword in keywords:
            if keyword in desc_lower:
                return category_name
    return None
```

- [ ] **Step 22: Run parser tests**

Run: `pytest tests/test_text_parser.py -v`
Expected: All PASS

- [ ] **Step 23: Commit**

```bash
git add bot/utils/text_parser.py
git commit -m "feat(text-expense): implement free-text transaction parser"
```

---

### Task 8: Text expense handler — tests

**Files:**
- Create: `tests/test_text_expense.py`

- [ ] **Step 24: Write integration tests for text_expense handler**

```python
"""Integration tests for text expense handler."""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

from bot.database import crud
from bot.database.models import RoleEnum, CategoryTypeEnum, Category


class TestHandleTextMessage:
    """Test the text expense message handler."""

    async def test_ignores_text_without_number(
        self, test_session, test_user, test_family, test_family_member, mock_settings
    ):
        """Text without a number should be silently ignored."""
        from bot.handlers.text_expense import handle_text_message

        update = MagicMock()
        update.message.text = "просто текст"
        update.effective_user.id = test_user.telegram_id
        update.message.reply_text = AsyncMock()

        context = MagicMock()
        context.user_data = {"user_id": test_user.id, "telegram_id": test_user.telegram_id}

        with patch("bot.handlers.text_expense.get_db") as mock_get_db:
            mock_get_db.return_value = _async_gen(test_session)
            await handle_text_message(update, context)

        update.message.reply_text.assert_not_called()

    async def test_creates_expense_with_matched_category(
        self, test_session, test_user, test_family, test_family_member, mock_settings
    ):
        """'500 кофе' should create expense in Продукты category."""
        from bot.handlers.text_expense import handle_text_message

        food_cat = Category(
            name="Продукты", icon="🛒", is_default=True, category_type=CategoryTypeEnum.EXPENSE
        )
        test_session.add(food_cat)
        await test_session.commit()
        await test_session.refresh(food_cat)

        update = MagicMock()
        update.message.text = "500 кофе"
        update.effective_user.id = test_user.telegram_id
        update.message.reply_text = AsyncMock()

        context = MagicMock()
        context.user_data = {"user_id": test_user.id, "telegram_id": test_user.telegram_id}
        context.bot = AsyncMock()

        with patch("bot.handlers.text_expense.get_db") as mock_get_db:
            mock_get_db.return_value = _async_gen(test_session)
            await handle_text_message(update, context)

        update.message.reply_text.assert_called_once()
        call_text = update.message.reply_text.call_args[0][0]
        assert "500" in call_text
        assert "✅" in call_text

    async def test_no_user_ignores(self, test_session, mock_settings):
        """If user is not registered, ignore the message."""
        from bot.handlers.text_expense import handle_text_message

        update = MagicMock()
        update.message.text = "500 кофе"
        update.effective_user.id = 999999
        update.message.reply_text = AsyncMock()

        context = MagicMock()
        context.user_data = {}

        with patch("bot.handlers.text_expense.get_db") as mock_get_db:
            mock_get_db.return_value = _async_gen(test_session)
            await handle_text_message(update, context)

        update.message.reply_text.assert_not_called()


async def _async_gen(session):
    """Helper to create async generator from a session for mocking get_db."""
    yield session
```

- [ ] **Step 25: Run tests to verify they fail**

Run: `pytest tests/test_text_expense.py -v`
Expected: FAIL — `bot.handlers.text_expense` does not exist

- [ ] **Step 26: Commit**

```bash
git add tests/test_text_expense.py
git commit -m "test: add text expense handler integration tests"
```

---

### Task 9: Text expense handler — implementation

**Files:**
- Create: `bot/handlers/text_expense.py`

- [ ] **Step 27: Implement text_expense.py**

```python
"""Handler for free-text expense/income messages.

Parses messages like '500 кофе' and creates transactions directly.
Registered AFTER all ConversationHandlers so it never intercepts
messages meant for active conversations.
"""

import logging
from typing import Optional

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes, MessageHandler, filters

from bot.database import crud, get_db
from bot.database.models import CategoryTypeEnum
from bot.utils.constants import (
    CATEGORY_KEYWORDS,
    HTML_PARSE_MODE,
    INCOME_CATEGORY_KEYWORDS,
    MSG_TEXT_EXPENSE_SAVED,
    MSG_TEXT_EXPENSE_SAVED_NO_DESC,
    MSG_TEXT_EXPENSE_SELECT_CATEGORY,
    MSG_TEXT_EXPENSE_SELECT_FAMILY,
    MSG_TEXT_INCOME_SAVED,
    MSG_TEXT_INCOME_SAVED_NO_DESC,
)
from bot.utils.formatters import format_amount
from bot.utils.helpers import notify_expense_to_family, notify_income_to_family
from bot.utils.text_parser import ParsedTransaction, match_category_by_keywords, parse_transaction_text

logger = logging.getLogger(__name__)


def _find_category_id(
    parsed: ParsedTransaction,
    categories: list,
) -> Optional[int]:
    """Match parsed description to a category from the DB list."""
    keywords_map = INCOME_CATEGORY_KEYWORDS if parsed.is_income else CATEGORY_KEYWORDS
    matched_name = match_category_by_keywords(parsed.description, keywords_map)

    if matched_name is None:
        return None

    for cat in categories:
        if cat.name == matched_name:
            return cat.id
    return None


async def handle_text_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle free-text expense/income messages."""
    if not update.message or not update.message.text or not update.effective_user:
        return

    parsed = parse_transaction_text(update.message.text)
    if parsed is None:
        return

    user_id = context.user_data.get("user_id")
    if not user_id:
        return

    async for session in get_db():
        families = await crud.get_user_families(session, user_id)
        if not families:
            return

        if len(families) == 1:
            family = families[0]
        else:
            context.user_data["text_expense_parsed"] = {
                "amount": str(parsed.amount),
                "description": parsed.description,
                "is_income": parsed.is_income,
            }
            buttons = [
                [(f"👨‍👩‍👧 {f.name}", f"text_family_{f.id}")]
                for f in families
            ]
            keyboard = InlineKeyboardMarkup(
                [[InlineKeyboardButton(t, callback_data=d)] for [(t, d)] in buttons]
            )
            await update.message.reply_text(
                MSG_TEXT_EXPENSE_SELECT_FAMILY.format(
                    amount=format_amount(parsed.amount),
                    description=parsed.description or "—",
                ),
                parse_mode=HTML_PARSE_MODE,
                reply_markup=keyboard,
            )
            return

        cat_type = CategoryTypeEnum.INCOME if parsed.is_income else CategoryTypeEnum.EXPENSE
        categories = await crud.get_family_categories(session, family.id)
        categories = [c for c in categories if c.category_type == cat_type]

        category_id = _find_category_id(parsed, categories)

        if category_id is None:
            context.user_data["text_expense_parsed"] = {
                "amount": str(parsed.amount),
                "description": parsed.description,
                "is_income": parsed.is_income,
                "family_id": family.id,
            }
            buttons = [
                [InlineKeyboardButton(
                    f"{c.icon} {c.name}", callback_data=f"text_cat_{c.id}"
                )]
                for c in categories
            ]
            keyboard = InlineKeyboardMarkup(buttons)
            await update.message.reply_text(
                MSG_TEXT_EXPENSE_SELECT_CATEGORY.format(
                    amount=format_amount(parsed.amount),
                    description=parsed.description or "—",
                ),
                parse_mode=HTML_PARSE_MODE,
                reply_markup=keyboard,
            )
            return

        await _save_and_reply(
            update, context, session, user_id, family.id,
            category_id, parsed, categories,
        )


async def _save_and_reply(
    update, context, session, user_id, family_id,
    category_id, parsed, categories,
) -> None:
    """Create the transaction and send confirmation."""
    category = next((c for c in categories if c.id == category_id), None)

    if parsed.is_income:
        income = await crud.create_income(
            session,
            user_id=user_id,
            family_id=family_id,
            category_id=category_id,
            amount=parsed.amount,
            description=parsed.description or None,
        )
        family_members = await crud.get_family_members(session, family_id)
        await notify_income_to_family(context.bot, income, family_members)

        if parsed.description:
            msg = MSG_TEXT_INCOME_SAVED.format(
                amount=format_amount(parsed.amount),
                description=parsed.description,
            )
        else:
            msg = MSG_TEXT_INCOME_SAVED_NO_DESC.format(amount=format_amount(parsed.amount))
    else:
        expense = await crud.create_expense(
            session,
            user_id=user_id,
            family_id=family_id,
            category_id=category_id,
            amount=parsed.amount,
            description=parsed.description or None,
        )
        family_members = await crud.get_family_members(session, family_id)
        await notify_expense_to_family(context.bot, expense, family_members)

        icon = category.icon if category else "📦"
        cat_name = category.name if category else "Прочее"
        if parsed.description:
            msg = MSG_TEXT_EXPENSE_SAVED.format(
                icon=icon, category=cat_name,
                amount=format_amount(parsed.amount),
                description=parsed.description,
            )
        else:
            msg = MSG_TEXT_EXPENSE_SAVED_NO_DESC.format(
                icon=icon, category=cat_name,
                amount=format_amount(parsed.amount),
            )

    await update.message.reply_text(msg, parse_mode=HTML_PARSE_MODE)

    logger.info(
        f"Text {'income' if parsed.is_income else 'expense'}: "
        f"user={user_id}, amount={parsed.amount}, desc='{parsed.description}'"
    )


text_expense_handler = MessageHandler(
    filters.TEXT & ~filters.COMMAND, handle_text_message
)
```

- [ ] **Step 28: Run handler tests**

Run: `pytest tests/test_text_expense.py -v`
Expected: PASS (or adjust mocking if needed)

- [ ] **Step 29: Commit**

```bash
git add bot/handlers/text_expense.py
git commit -m "feat(text-expense): implement free-text expense handler"
```

---

### Task 10: Text expense callback handlers (family/category selection)

**Files:**
- Modify: `bot/handlers/text_expense.py`

- [ ] **Step 30: Add callback handlers for family and category selection**

Append to `bot/handlers/text_expense.py`:

```python
from decimal import Decimal
from telegram.ext import CallbackQueryHandler


async def text_family_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle family selection for text expense."""
    if not update.callback_query or not update.effective_user:
        return

    await update.callback_query.answer()

    data = context.user_data.get("text_expense_parsed")
    if not data:
        await update.callback_query.edit_message_text("❌ Данные устарели, попробуйте снова.")
        return

    family_id = int(update.callback_query.data.replace("text_family_", ""))
    user_id = context.user_data.get("user_id")

    parsed = ParsedTransaction(
        amount=Decimal(data["amount"]),
        description=data["description"],
        is_income=data["is_income"],
    )

    cat_type = CategoryTypeEnum.INCOME if parsed.is_income else CategoryTypeEnum.EXPENSE

    async for session in get_db():
        categories = await crud.get_family_categories(session, family_id)
        categories = [c for c in categories if c.category_type == cat_type]

        category_id = _find_category_id(parsed, categories)

        if category_id is None:
            context.user_data["text_expense_parsed"]["family_id"] = family_id
            buttons = [
                [InlineKeyboardButton(
                    f"{c.icon} {c.name}", callback_data=f"text_cat_{c.id}"
                )]
                for c in categories
            ]
            keyboard = InlineKeyboardMarkup(buttons)
            await update.callback_query.edit_message_text(
                MSG_TEXT_EXPENSE_SELECT_CATEGORY.format(
                    amount=format_amount(parsed.amount),
                    description=parsed.description or "—",
                ),
                parse_mode=HTML_PARSE_MODE,
                reply_markup=keyboard,
            )
            return

        await _save_and_reply_callback(
            update, context, session, user_id, family_id,
            category_id, parsed, categories,
        )

    context.user_data.pop("text_expense_parsed", None)


async def text_category_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle category selection for text expense."""
    if not update.callback_query or not update.effective_user:
        return

    await update.callback_query.answer()

    data = context.user_data.get("text_expense_parsed")
    if not data:
        await update.callback_query.edit_message_text("❌ Данные устарели, попробуйте снова.")
        return

    category_id = int(update.callback_query.data.replace("text_cat_", ""))
    family_id = data.get("family_id")
    user_id = context.user_data.get("user_id")

    parsed = ParsedTransaction(
        amount=Decimal(data["amount"]),
        description=data["description"],
        is_income=data["is_income"],
    )

    async for session in get_db():
        categories = await crud.get_family_categories(session, family_id)
        await _save_and_reply_callback(
            update, context, session, user_id, family_id,
            category_id, parsed, categories,
        )

    context.user_data.pop("text_expense_parsed", None)


async def _save_and_reply_callback(
    update, context, session, user_id, family_id,
    category_id, parsed, categories,
) -> None:
    """Create transaction and edit the callback message with confirmation."""
    category = next((c for c in categories if c.id == category_id), None)

    if parsed.is_income:
        income = await crud.create_income(
            session, user_id=user_id, family_id=family_id,
            category_id=category_id, amount=parsed.amount,
            description=parsed.description or None,
        )
        family_members = await crud.get_family_members(session, family_id)
        await notify_income_to_family(context.bot, income, family_members)

        if parsed.description:
            msg = MSG_TEXT_INCOME_SAVED.format(
                amount=format_amount(parsed.amount), description=parsed.description)
        else:
            msg = MSG_TEXT_INCOME_SAVED_NO_DESC.format(amount=format_amount(parsed.amount))
    else:
        expense = await crud.create_expense(
            session, user_id=user_id, family_id=family_id,
            category_id=category_id, amount=parsed.amount,
            description=parsed.description or None,
        )
        family_members = await crud.get_family_members(session, family_id)
        await notify_expense_to_family(context.bot, expense, family_members)

        icon = category.icon if category else "📦"
        cat_name = category.name if category else "Прочее"
        if parsed.description:
            msg = MSG_TEXT_EXPENSE_SAVED.format(
                icon=icon, category=cat_name,
                amount=format_amount(parsed.amount), description=parsed.description)
        else:
            msg = MSG_TEXT_EXPENSE_SAVED_NO_DESC.format(
                icon=icon, category=cat_name, amount=format_amount(parsed.amount))

    await update.callback_query.edit_message_text(msg, parse_mode=HTML_PARSE_MODE)


text_family_callback_handler = CallbackQueryHandler(
    text_family_selected, pattern=r"^text_family_\d+$"
)
text_category_callback_handler = CallbackQueryHandler(
    text_category_selected, pattern=r"^text_cat_\d+$"
)
```

- [ ] **Step 31: Commit**

```bash
git add bot/handlers/text_expense.py
git commit -m "feat(text-expense): add family/category selection callbacks"
```

---

### Task 11: Register text expense handler in bot/__init__.py

**Files:**
- Modify: `bot/__init__.py`

- [ ] **Step 32: Register handlers in bot/__init__.py**

Add import in the handler import section of `setup()`:

```python
from bot.handlers.text_expense import (
    text_category_callback_handler,
    text_expense_handler,
    text_family_callback_handler,
)
```

Register AFTER the start_callback_handler and BEFORE error handlers (i.e., after line `app.add_handler(start_callback_handler)` and before `app.add_error_handler(enhanced_error_handler)`):

```python
        # Register text expense handlers (MUST be last — catches all text)
        register_handlers(
            text_family_callback_handler,
            text_category_callback_handler,
        )
        app.add_handler(text_expense_handler)
```

- [ ] **Step 33: Run full test suite**

Run: `pytest -v`
Expected: All tests PASS

- [ ] **Step 34: Commit**

```bash
git add bot/__init__.py
git commit -m "feat(text-expense): register text expense handler in bot setup"
```

---

## Feature 3: A4 — Share Deep Links

### Task 12: Deep link join via /start — tests

**Files:**
- Create: `tests/test_deep_links.py`

- [ ] **Step 35: Write tests for deep link join flow**

```python
"""Tests for deep link family invitation flow."""

from unittest.mock import AsyncMock, MagicMock, patch

from bot.database import crud
from bot.database.models import RoleEnum, Family


class TestDeepLinkJoin:
    """Test /start?start=join_{invite_code} deep link."""

    async def test_join_family_via_deep_link(
        self, test_session, test_user, test_family, mock_settings
    ):
        """User should join family when starting with join_ deep link."""
        from bot.handlers.start import _handle_deep_link_join

        result = await _handle_deep_link_join(
            test_session, test_user, test_family.invite_code
        )

        assert result is not None
        family, already_member = result
        assert family.id == test_family.id
        assert already_member is False

        is_member = await crud.is_user_in_family(test_session, test_user.id, test_family.id)
        assert is_member is True

    async def test_deep_link_already_member(
        self, test_session, test_user, test_family, test_family_member, mock_settings
    ):
        """If already a member, should return already_member=True."""
        from bot.handlers.start import _handle_deep_link_join

        result = await _handle_deep_link_join(
            test_session, test_user, test_family.invite_code
        )

        assert result is not None
        family, already_member = result
        assert already_member is True

    async def test_deep_link_invalid_code(self, test_session, test_user, mock_settings):
        """Invalid invite code should return None."""
        from bot.handlers.start import _handle_deep_link_join

        result = await _handle_deep_link_join(
            test_session, test_user, "INVALID_CODE"
        )
        assert result is None
```

- [ ] **Step 36: Run tests to verify they fail**

Run: `pytest tests/test_deep_links.py -v`
Expected: FAIL — `_handle_deep_link_join` does not exist

- [ ] **Step 37: Commit**

```bash
git add tests/test_deep_links.py
git commit -m "test: add deep link join flow tests"
```

---

### Task 13: Implement deep link join in start.py

**Files:**
- Modify: `bot/handlers/start.py`
- Modify: `bot/utils/constants.py`

- [ ] **Step 38: Add deep link messages to constants.py**

Append to `bot/utils/constants.py`:

```python
# Deep link messages
MSG_DEEP_LINK_JOINED = (
    "🎉 Вы присоединились к семье <b>{family_name}</b>!\n\n"
    "Теперь вы можете вести совместный бюджет."
)
MSG_DEEP_LINK_ALREADY_MEMBER = "ℹ️ Вы уже состоите в семье <b>{family_name}</b>."
MSG_DEEP_LINK_INVALID = "❌ Ссылка приглашения недействительна или устарела."
```

- [ ] **Step 39: Add `_handle_deep_link_join` and update start_command in start.py**

Add new import at top of `start.py`:

```python
from bot.utils.constants import (
    # ... existing imports ...
    MSG_DEEP_LINK_JOINED,
    MSG_DEEP_LINK_ALREADY_MEMBER,
    MSG_DEEP_LINK_INVALID,
)
from bot.database.models import RoleEnum
```

Add function after `_get_or_create_user_with_family`:

```python
async def _handle_deep_link_join(session, user, invite_code: str):
    """Handle join_{invite_code} deep link.

    Returns:
        (family, already_member) tuple, or None if code is invalid.
    """
    family = await crud.get_family_by_invite_code(session, invite_code)
    if not family:
        return None

    is_member = await crud.is_user_in_family(session, user.id, family.id)
    if is_member:
        return family, True

    await crud.add_family_member(session, user_id=user.id, family_id=family.id, role=RoleEnum.MEMBER)
    await session.commit()
    return family, False
```

Update `_process_start_command` — in the `process_with_session` inner function, after getting/creating user and saving to context, add deep link handling. The `context.args` in PTB contains the text after `/start `:

```python
    async def process_with_session(session) -> None:
        user, is_new_user, _ = await _get_or_create_user_with_family(
            session, telegram_id, full_name, username
        )
        _save_user_to_context(context, user.id, telegram_id)

        # Handle deep link join
        deep_link_message = None
        if context.args and context.args[0].startswith("join_"):
            invite_code = context.args[0][5:]  # strip "join_" prefix
            result = await _handle_deep_link_join(session, user, invite_code)
            if result is None:
                deep_link_message = MSG_DEEP_LINK_INVALID
            else:
                family, already_member = result
                if already_member:
                    deep_link_message = MSG_DEEP_LINK_ALREADY_MEMBER.format(
                        family_name=family.name
                    )
                else:
                    deep_link_message = MSG_DEEP_LINK_JOINED.format(
                        family_name=family.name
                    )

        families = await crud.get_user_families(session, user.id)
        # ... rest of the existing logic (build welcome, balance, send) ...
```

Insert `deep_link_message` before the welcome message if present:

```python
        if deep_link_message:
            welcome_message = deep_link_message + "\n\n" + welcome_message
```

- [ ] **Step 40: Run tests**

Run: `pytest tests/test_deep_links.py tests/test_onboarding.py -v`
Expected: All PASS

- [ ] **Step 41: Run full test suite**

Run: `pytest -v`
Expected: All PASS

- [ ] **Step 42: Commit**

```bash
git add bot/handlers/start.py bot/utils/constants.py tests/test_deep_links.py
git commit -m "feat(deep-links): handle join_ deep links in /start command"
```

---

### Task 14: Share button in family settings

**Files:**
- Modify: `bot/handlers/family_settings.py`
- Modify: `bot/utils/keyboards.py`
- Modify: `bot/utils/constants.py`

- [ ] **Step 43: Add share invite message to constants.py**

Append to `bot/utils/constants.py`:

```python
MSG_SHARE_INVITE = (
    "👨‍👩‍👧‍👦 Присоединяйся к семейному бюджету «{family_name}»!\n"
    "Будем вести расходы вместе 📊\n\n"
    "👉 {deep_link}"
)
MSG_SHARE_INVITE_SENT = (
    "📤 <b>Ссылка для приглашения</b>\n\n"
    "Отправьте эту ссылку тому, кого хотите пригласить:\n\n"
    "<code>{deep_link}</code>\n\n"
    "Или перешлите сообщение выше."
)
```

- [ ] **Step 44: Add invite button to family settings keyboard**

In `bot/utils/keyboards.py`, update `get_family_settings_keyboard` — add an invite button for admins:

```python
def get_family_settings_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    buttons = []

    if is_admin:
        buttons.extend(
            [
                [("✏️ Изменить название", "family_rename")],
                [("🔄 Новый инвайт-код", "family_regenerate_code")],
                [("📤 Пригласить в семью", "family_share_invite")],
                [("👥 Управление участниками", "family_manage_members")],
                [("🗑️ Удалить семью", "family_delete")],
            ]
        )
    else:
        buttons.append([("📤 Пригласить в семью", "family_share_invite")])

    buttons.extend(
        [[("🚪 Покинуть семью", "family_leave")], [("◀️ Назад", "my_families")]]
    )

    return build_inline_keyboard(buttons)
```

- [ ] **Step 45: Add share invite handler in family_settings.py**

In `bot/handlers/family_settings.py`, add import for new constants and add handler:

```python
from bot.utils.constants import MSG_SHARE_INVITE, MSG_SHARE_INVITE_SENT
```

Add handler function:

```python
async def family_share_invite_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Generate and send share invite deep link."""
    if not update.callback_query or not update.callback_query.message:
        return

    settings_data = FamilySettingsData.from_context(context)
    if not settings_data.selected_family_id:
        await update.callback_query.answer(ErrorMessage.FAMILY_NOT_SELECTED)
        return

    await update.callback_query.answer()

    async def get_family(session):
        return await crud.get_family_by_id(session, settings_data.selected_family_id)

    family = await handle_db_operation(get_family, "Error getting family for share")
    if family is None:
        return

    bot_info = await context.bot.get_me()
    deep_link = f"https://t.me/{bot_info.username}?start=join_{family.invite_code}"

    share_text = MSG_SHARE_INVITE.format(
        family_name=family.name, deep_link=deep_link
    )
    await context.bot.send_message(
        chat_id=update.effective_user.id,
        text=share_text,
    )

    info_text = MSG_SHARE_INVITE_SENT.format(deep_link=deep_link)
    keyboard = get_back_button(CallbackPattern.FAMILY_SETTINGS)
    await update.callback_query.message.edit_text(
        info_text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard
    )
```

Add handler registration at the bottom of `family_settings.py`:

```python
family_share_invite_handler = CallbackQueryHandler(
    family_share_invite_callback, pattern="^family_share_invite$"
)
```

- [ ] **Step 46: Register share invite handler in bot/__init__.py**

In `bot/__init__.py`, import `family_share_invite_handler` from `bot.handlers.family_settings` and add it to the family settings callback handlers group:

```python
from bot.handlers.family_settings import (
    # ... existing imports ...
    family_share_invite_handler,
)
```

Add to the registration block alongside other family settings handlers:

```python
        register_handlers(
            family_settings_callback_handler,
            family_settings_select_handler,
            family_regenerate_code_handler,
            family_share_invite_handler,
            family_manage_members_handler,
            # ... rest ...
        )
```

- [ ] **Step 47: Run full test suite**

Run: `pytest -v`
Expected: All PASS

- [ ] **Step 48: Commit**

```bash
git add bot/handlers/family_settings.py bot/utils/keyboards.py bot/utils/constants.py bot/__init__.py
git commit -m "feat(deep-links): add share invite button with deep link in family settings"
```

---

## Feature 4: A3 — Daily Digest

### Task 15: Database migration for daily summary fields

**Files:**
- Modify: `bot/database/models.py`
- Create: Alembic migration

- [ ] **Step 49: Add daily_summary fields to User model**

In `bot/database/models.py`, add to the `User` class settings section (after `expense_notifications_enabled`):

```python
    # Daily summary
    daily_summary_enabled = Column(Boolean, default=True)
    daily_summary_time = Column(Integer, default=21)  # Hour (0-23), default 21:00
```

- [ ] **Step 50: Generate Alembic migration**

Run: `cd "/Users/kirillterskih/finance calculator" && alembic revision --autogenerate -m "add daily summary fields to users"`
Expected: New migration file created in `alembic/versions/`

- [ ] **Step 51: Run migration**

Run: `alembic upgrade head`
Expected: Migration applied successfully

- [ ] **Step 52: Commit**

```bash
git add bot/database/models.py alembic/versions/*daily_summary*
git commit -m "feat(daily-digest): add daily_summary_enabled and daily_summary_time to User model"
```

---

### Task 16: Daily digest CRUD and formatter — tests

**Files:**
- Create: `tests/test_daily_digest.py`

- [ ] **Step 53: Write tests for daily digest formatter and CRUD**

```python
"""Tests for daily digest formatting and data retrieval."""

from datetime import datetime
from decimal import Decimal
from unittest.mock import MagicMock

from bot.database import crud
from bot.database.models import Category, CategoryTypeEnum, Expense, Income


class TestFormatDailyDigest:
    """Test daily digest message formatting."""

    def test_format_with_expenses(self):
        from bot.utils.formatters import format_daily_digest

        expenses_by_category = [
            {"icon": "🛒", "name": "Продукты", "total": Decimal("1800")},
            {"icon": "🚗", "name": "Транспорт", "total": Decimal("850")},
            {"icon": "🎮", "name": "Развлечения", "total": Decimal("550")},
        ]
        result = format_daily_digest(
            date=datetime(2026, 5, 26),
            expenses_by_category=expenses_by_category,
            expense_total=Decimal("3200"),
            income_total=Decimal("0"),
            month_balance=Decimal("46800"),
            currency="₽",
        )

        assert "26 мая" in result
        assert "3 200" in result
        assert "Продукты" in result
        assert "Транспорт" in result

    def test_format_no_expenses_returns_none(self):
        from bot.utils.formatters import format_daily_digest

        result = format_daily_digest(
            date=datetime(2026, 5, 26),
            expenses_by_category=[],
            expense_total=Decimal("0"),
            income_total=Decimal("0"),
            month_balance=Decimal("0"),
            currency="₽",
        )
        assert result is None


class TestGetUserDailySummaryData:
    """Test CRUD function for daily summary data."""

    async def test_returns_expenses_grouped_by_category(
        self, test_session, test_user, test_family, test_family_member,
        test_category, mock_settings,
    ):
        expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=test_category.id,
            amount=Decimal("500.00"),
            description="test",
            date=datetime.utcnow(),
        )
        test_session.add(expense)
        await test_session.commit()

        result = await crud.get_user_daily_summary_data(
            test_session, test_user.id, datetime.utcnow().date()
        )

        assert result["expense_total"] == Decimal("500.00")
        assert len(result["expenses_by_category"]) == 1
```

- [ ] **Step 54: Run tests to verify they fail**

Run: `pytest tests/test_daily_digest.py -v`
Expected: FAIL — functions don't exist yet

- [ ] **Step 55: Commit**

```bash
git add tests/test_daily_digest.py
git commit -m "test: add daily digest formatter and CRUD tests"
```

---

### Task 17: Daily digest CRUD function

**Files:**
- Modify: `bot/database/crud.py`

- [ ] **Step 56: Add `get_user_daily_summary_data` to crud.py**

```python
async def get_user_daily_summary_data(
    session: AsyncSession, user_id: int, target_date
) -> dict:
    """Get daily summary data for a user across all families.

    Args:
        session: Database session.
        user_id: User ID.
        target_date: date object for the target day.

    Returns:
        Dict with expense_total, income_total, expenses_by_category list,
        and month_balance.
    """
    from datetime import datetime, timedelta

    day_start = datetime.combine(target_date, datetime.min.time())
    day_end = day_start + timedelta(days=1)

    # Get user's families
    families = await get_user_families(session, user_id)
    family_ids = [f.id for f in families]

    if not family_ids:
        return {
            "expense_total": Decimal("0"),
            "income_total": Decimal("0"),
            "expenses_by_category": [],
            "month_balance": Decimal("0"),
        }

    # Day expenses by category
    from sqlalchemy import func, and_

    stmt = (
        select(
            Category.icon,
            Category.name,
            func.sum(Expense.amount).label("total"),
        )
        .join(Category, Expense.category_id == Category.id)
        .where(
            and_(
                Expense.user_id == user_id,
                Expense.family_id.in_(family_ids),
                Expense.date >= day_start,
                Expense.date < day_end,
            )
        )
        .group_by(Category.id, Category.icon, Category.name)
        .order_by(func.sum(Expense.amount).desc())
    )
    result = await session.execute(stmt)
    rows = result.all()

    expenses_by_category = [
        {"icon": r.icon, "name": r.name, "total": r.total} for r in rows
    ]
    expense_total = sum(r["total"] for r in expenses_by_category)

    # Day incomes total
    stmt_income = (
        select(func.coalesce(func.sum(Income.amount), Decimal("0")))
        .where(
            and_(
                Income.user_id == user_id,
                Income.family_id.in_(family_ids),
                Income.date >= day_start,
                Income.date < day_end,
            )
        )
    )
    income_result = await session.execute(stmt_income)
    income_total = income_result.scalar() or Decimal("0")

    # Month balance
    month_start = day_start.replace(day=1)
    stmt_month_exp = (
        select(func.coalesce(func.sum(Expense.amount), Decimal("0")))
        .where(
            and_(
                Expense.user_id == user_id,
                Expense.family_id.in_(family_ids),
                Expense.date >= month_start,
                Expense.date < day_end,
            )
        )
    )
    stmt_month_inc = (
        select(func.coalesce(func.sum(Income.amount), Decimal("0")))
        .where(
            and_(
                Income.user_id == user_id,
                Income.family_id.in_(family_ids),
                Income.date >= month_start,
                Income.date < day_end,
            )
        )
    )
    month_exp = (await session.execute(stmt_month_exp)).scalar() or Decimal("0")
    month_inc = (await session.execute(stmt_month_inc)).scalar() or Decimal("0")

    return {
        "expense_total": expense_total,
        "income_total": income_total,
        "expenses_by_category": expenses_by_category,
        "month_balance": month_inc - month_exp,
    }
```

Add necessary imports at top of `crud.py` if not already present: `Decimal` from `decimal`, and make sure `Income`, `Expense`, `Category` models are imported.

- [ ] **Step 57: Run CRUD test**

Run: `pytest tests/test_daily_digest.py::TestGetUserDailySummaryData -v`
Expected: PASS

- [ ] **Step 58: Commit**

```bash
git add bot/database/crud.py
git commit -m "feat(daily-digest): add get_user_daily_summary_data CRUD function"
```

---

### Task 18: Daily digest formatter

**Files:**
- Modify: `bot/utils/formatters.py`

- [ ] **Step 59: Add `format_daily_digest` to formatters.py**

```python
DAY_MONTH_NAMES_RU = {
    1: "января", 2: "февраля", 3: "марта", 4: "апреля",
    5: "мая", 6: "июня", 7: "июля", 8: "августа",
    9: "сентября", 10: "октября", 11: "ноября", 12: "декабря",
}


def format_daily_digest(
    date,
    expenses_by_category: list,
    expense_total,
    income_total,
    month_balance,
    currency: str = "₽",
) -> Optional[str]:
    """Format daily digest message.

    Returns None if there were no operations that day.
    """
    if not expenses_by_category and income_total == 0:
        return None

    day = date.day
    month_name = DAY_MONTH_NAMES_RU.get(date.month, "")
    header = f"📊 <b>Итоги дня — {day} {month_name}</b>\n\n"

    lines = [header]

    if expenses_by_category:
        lines.append(f"Расходы: <b>{format_amount(expense_total)}</b>")
        for i, cat in enumerate(expenses_by_category):
            prefix = "└" if i == len(expenses_by_category) - 1 else "├"
            lines.append(f"{prefix} {cat['icon']} {cat['name']}: {format_amount(cat['total'])}")
        lines.append("")

    lines.append(f"Доходы: <b>{format_amount(income_total)}</b>")

    balance_sign = "+" if month_balance >= 0 else ""
    lines.append(f"Баланс за месяц: <b>{balance_sign}{format_amount(month_balance)}</b>")

    return "\n".join(lines)
```

Add `Optional` to imports if not present: `from typing import Optional`.

- [ ] **Step 60: Run formatter tests**

Run: `pytest tests/test_daily_digest.py::TestFormatDailyDigest -v`
Expected: PASS

- [ ] **Step 61: Commit**

```bash
git add bot/utils/formatters.py
git commit -m "feat(daily-digest): add format_daily_digest formatter"
```

---

### Task 19: Daily digest scheduler logic

**Files:**
- Modify: `bot/scheduler.py`

- [ ] **Step 62: Add `check_and_send_daily_digests` to scheduler.py**

Add at the end of `bot/scheduler.py`, before `run_scheduler`:

```python
async def check_and_send_daily_digests(bot: Bot) -> None:
    """Check and send daily digests to eligible users."""
    from datetime import date as date_type

    now = datetime.utcnow()
    current_hour = now.hour
    today = now.date()

    logger.debug(f"Checking daily digests, current hour={current_hour}")

    async for session in get_db():
        try:
            from sqlalchemy import select
            from bot.database.models import User

            result = await session.execute(
                select(User).where(User.daily_summary_enabled == True)
            )
            users = result.scalars().all()

            logger.info(f"Found {len(users)} users with daily digest enabled")

            sent_count = 0
            for user in users:
                target_hour = user.daily_summary_time or 21
                if current_hour != target_hour:
                    continue

                try:
                    summary = await crud.get_user_daily_summary_data(
                        session, user.id, today
                    )

                    from bot.utils.formatters import format_daily_digest

                    message = format_daily_digest(
                        date=now,
                        expenses_by_category=summary["expenses_by_category"],
                        expense_total=summary["expense_total"],
                        income_total=summary["income_total"],
                        month_balance=summary["month_balance"],
                        currency=user.currency,
                    )

                    if message is None:
                        continue

                    await bot.send_message(
                        chat_id=user.telegram_id,
                        text=message,
                        parse_mode=HTML_PARSE_MODE,
                    )
                    sent_count += 1

                    await asyncio.sleep(SUMMARY_SEND_DELAY_SECONDS)

                except TelegramError as e:
                    logger.error(f"Failed to send daily digest to user {user.id}: {e}")
                except Exception as e:
                    logger.error(f"Error processing daily digest for user {user.id}: {e}", exc_info=True)

            logger.info(f"Daily digest: sent {sent_count} messages")

        except Exception as e:
            logger.error(f"Error in check_and_send_daily_digests: {e}", exc_info=True)
```

- [ ] **Step 63: Update `run_scheduler` to call daily digests too**

In `run_scheduler`, add the daily digest check alongside the monthly one:

```python
async def run_scheduler(bot: Bot) -> None:
    """Run the scheduler loop."""
    logger.info("Scheduler started")

    while True:
        try:
            await check_and_send_monthly_summaries(bot)
            await check_and_send_daily_digests(bot)
            await asyncio.sleep(SCHEDULER_CHECK_INTERVAL_SECONDS)
        except Exception as e:
            logger.error(f"Error in scheduler loop: {e}", exc_info=True)
            await asyncio.sleep(SCHEDULER_RETRY_INTERVAL_SECONDS)
```

- [ ] **Step 64: Commit**

```bash
git add bot/scheduler.py
git commit -m "feat(daily-digest): add daily digest check to scheduler"
```

---

### Task 20: Daily digest settings toggle

**Files:**
- Modify: `bot/handlers/settings.py`
- Modify: `bot/utils/keyboards.py`
- Modify: `bot/utils/constants.py`

- [ ] **Step 65: Add daily digest time mapping to constants.py**

Append to `bot/utils/constants.py`:

```python
DAILY_SUMMARY_TIME_MAPPING: Dict[str, int] = {
    "daily_time_18": 18,
    "daily_time_20": 20,
    "daily_time_21": 21,
    "daily_time_22": 22,
}
```

- [ ] **Step 66: Add daily digest keyboard to keyboards.py**

Append to `bot/utils/keyboards.py`:

```python
def get_daily_summary_time_keyboard() -> InlineKeyboardMarkup:
    """Get keyboard for daily summary time selection."""
    buttons = [
        [("🌆 18:00", "daily_time_18"), ("🌇 20:00", "daily_time_20")],
        [("🌙 21:00 (по умолч.)", "daily_time_21"), ("🌑 22:00", "daily_time_22")],
        [("❌ Отключить", "daily_disable")],
        [("◀️ Назад", "settings")],
    ]
    return build_inline_keyboard(buttons)
```

- [ ] **Step 67: Update settings keyboard to include daily digest option**

In `get_settings_keyboard`, add a new row:

```python
def get_settings_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [("💱 Валюта", "settings_currency")],
        [("🌍 Часовой пояс", "settings_timezone")],
        [("📅 Формат даты", "settings_date_format")],
        [("📊 Месячная сводка", "settings_monthly_summary")],
        [("📋 Ежедневный отчёт", "settings_daily_summary")],
        [("🔔 Уведомления об операциях", "settings_expense_notifications")],
        [HOME_BUTTON],
    ]
    return build_inline_keyboard(buttons)
```

- [ ] **Step 68: Add daily digest handlers in settings.py**

Add imports in `settings.py`:

```python
from bot.utils.constants import DAILY_SUMMARY_TIME_MAPPING
from bot.utils.keyboards import get_daily_summary_time_keyboard
```

Add handlers:

```python
async def settings_daily_summary_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show daily summary settings menu."""
    if not update.callback_query or not update.callback_query.message:
        return

    text = (
        "📋 <b>Ежедневный отчёт</b>\n\n"
        "Каждый вечер вы будете получать краткую сводку "
        "расходов за текущий день.\n\n"
        "Выберите время отправки:"
    )
    await _show_selection_menu(update, text, get_daily_summary_time_keyboard())


async def daily_summary_time_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle daily summary time selection."""
    if not update.callback_query or not update.effective_user:
        return

    callback_data = update.callback_query.data
    telegram_id = update.effective_user.id

    if callback_data == "daily_disable":
        success = await _update_user_setting(
            telegram_id, daily_summary_enabled=False
        )
        if success:
            await update.callback_query.answer("✅ Ежедневный отчёт отключён")
            await settings_command(update, context)
        else:
            await update.callback_query.answer(ERROR_UNKNOWN_USER_MESSAGE)
        return

    hour = DAILY_SUMMARY_TIME_MAPPING.get(callback_data)
    if hour is None:
        await update.callback_query.answer("❌ Неизвестное время")
        return

    success = await _update_user_setting(
        telegram_id, daily_summary_enabled=True, daily_summary_time=hour
    )

    if success:
        await update.callback_query.answer(
            f"✅ Ежедневный отчёт включён! Будет приходить в {hour}:00"
        )
        await settings_command(update, context)
    else:
        await update.callback_query.answer(ERROR_UNKNOWN_USER_MESSAGE)
```

Update `_create_settings_text` to show daily digest status:

```python
    # Add after the monthly summary block:
    text += f"\n📋 <b>Ежедневный отчёт:</b> "
    if hasattr(user, 'daily_summary_enabled') and user.daily_summary_enabled:
        hour = getattr(user, 'daily_summary_time', 21) or 21
        text += f"✅ Включён (в {hour}:00)"
    else:
        text += "❌ Выключен"
```

Add handler registrations at the bottom of `settings.py`:

```python
settings_daily_summary_handler = CallbackQueryHandler(
    settings_daily_summary_callback, pattern="^settings_daily_summary$"
)

daily_summary_time_handler = CallbackQueryHandler(
    daily_summary_time_callback, pattern="^daily_(time_|disable)"
)
```

- [ ] **Step 69: Register daily digest settings handlers in bot/__init__.py**

In `bot/__init__.py`, import the new handlers:

```python
from bot.handlers.settings import (
    # ... existing imports ...
    settings_daily_summary_handler,
    daily_summary_time_handler,
)
```

Add to the settings callback handlers group:

```python
        register_handlers(
            # ... existing settings handlers ...
            settings_daily_summary_handler,
            daily_summary_time_handler,
            settings_expense_notifications_handler,
        )
```

- [ ] **Step 70: Run full test suite**

Run: `pytest -v`
Expected: All PASS

- [ ] **Step 71: Commit**

```bash
git add bot/handlers/settings.py bot/utils/keyboards.py bot/utils/constants.py bot/__init__.py bot/database/models.py
git commit -m "feat(daily-digest): add daily digest settings toggle"
```

---

### Task 21: Final integration verification

- [ ] **Step 72: Run full test suite with coverage**

Run: `make test-cov`
Expected: All tests PASS, coverage report generated

- [ ] **Step 73: Run linter and formatter**

Run: `make format && make lint`
Expected: No errors

- [ ] **Step 74: Manual smoke test (if possible)**

Run: `DEBUG=True LOG_LEVEL=DEBUG python main.py`

Verify:
1. `/start` creates auto-family for new user
2. Sending `500 кофе` creates an expense
3. Deep link join works via `/start join_TESTCODE`
4. Daily digest settings appear in ⚙️ Settings

- [ ] **Step 75: Final commit (if any fixes needed)**

```bash
git add -A
git commit -m "fix: address lint/test issues from Phase A integration"
```
