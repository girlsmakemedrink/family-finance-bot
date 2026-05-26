# B1 Inline Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Allow users to type `@botname 500 кофе` in any Telegram chat to add an expense or income, with an inline preview and one-tap confirmation.

**Architecture:** A new `InlineQueryHandler` parses the query text using the existing `text_parser.py`, looks up the user's family and categories, and returns `InlineQueryResultArticle` items. When the user taps a result, `ChosenInlineResultHandler` saves the transaction to the DB. For users with multiple families or unrecognized categories, the result message includes a note to open the bot for selection. The inline handler is a new file `bot/handlers/inline_expense.py`.

**Tech Stack:** python-telegram-bot >=21.1 (`InlineQueryHandler`, `ChosenInlineResultHandler`, `InlineQueryResultArticle`, `InputTextMessageContent`), existing `text_parser.py`, existing `crud.py`.

---

## File Structure

| File | Action | Responsibility |
|------|--------|---------------|
| `bot/handlers/inline_expense.py` | **Create** | Inline query handler + chosen inline result handler |
| `bot/utils/constants.py` | **Modify** | Add inline-mode message templates |
| `bot/__init__.py` | **Modify** | Register `InlineQueryHandler` + `ChosenInlineResultHandler`, add `"inline_query"` and `"chosen_inline_result"` to `allowed_updates` |
| `tests/test_inline_expense.py` | **Create** | Tests for inline handler logic |

---

## Context for the implementer

### How Telegram Inline Mode works

1. User types `@botname 500 кофе` in **any** chat.
2. Telegram sends an `InlineQuery` update to the bot with `query = "500 кофе"`.
3. Bot calls `update.inline_query.answer(results=[...])` with a list of `InlineQueryResultArticle` items. These appear as a popup list above the keyboard.
4. User taps one of the results.
5. Telegram sends the result's `InputTextMessageContent` into the chat as a regular message (visible to everyone in that chat).
6. If `ChosenInlineResultHandler` is registered **and** the bot has `@BotFather` → `/setinlinefeedback` enabled, the bot also gets a `ChosenInlineResult` update with the `result_id` that was tapped. This is where we save the transaction.

### Key constraint: `ChosenInlineResult` reliability

`ChosenInlineResult` updates are only delivered if inline feedback is enabled in BotFather (probability can be set 1-100%). If it's not enabled, we won't get the callback. To handle both cases robustly:

- We save the transaction **in the `InlineQueryHandler`** itself (when the user gets the results), not in `ChosenInlineResultHandler`.
- But we can't save in `InlineQueryHandler` either — the user might scroll results without tapping any.
- **Solution:** We use a two-step approach. The inline result message contains a confirmation text. We encode the transaction data in the `result_id`. We register a `ChosenInlineResultHandler` that saves the transaction when tapped. As a fallback, the result message includes a deep link button "Не сохранилось? Нажми сюда" that opens the bot's DM.

**Actually, the simplest reliable approach:** Save the transaction in the `InlineQueryHandler` when query is valid and user has exactly 1 family + auto-detected category. The inline result's `InputTextMessageContent` shows the confirmation. The user sees "✅ Еда: 500 ₽ — кофе" posted into the chat. If we can't auto-resolve (multiple families, unknown category), show a result that says "Откройте бота для выбора" with a URL button to the bot DM.

**Even simpler (and what we'll implement):** We answer the inline query with preview articles. When the user taps one, the message gets posted into the chat. We use `ChosenInlineResultHandler` to actually save the transaction. We encode all needed data in `result_id`. If BotFather feedback isn't enabled, the message still appears in chat but won't be saved — the message text will include a hint. We'll document the BotFather setup requirement.

**Final decision:** We'll save in the `ChosenInlineResultHandler` and encode transaction data in `result_id`. The inline query answer shows a preview. The chosen result handler saves to DB. This is the cleanest approach. The CLAUDE.md deployment section will note that `/setinlinefeedback` must be enabled at 100%.

### Existing code to reuse

- `bot/utils/text_parser.py:parse_transaction_text(text)` → `ParsedTransaction(amount, description, is_income)` or `None`
- `bot/utils/text_parser.py:match_category_by_keywords(description, keywords_map)` → category name or `None`
- `bot/utils/constants.py:CATEGORY_KEYWORDS` / `INCOME_CATEGORY_KEYWORDS` — keyword→category maps
- `bot/database/crud.py:get_user_by_telegram_id(session, telegram_id)` → `User` or `None`
- `bot/database/crud.py:get_user_families(session, user_id)` → `List[Family]`
- `bot/database/crud.py:get_family_categories(session, family_id)` → `List[Category]`
- `bot/database/crud.py:create_expense(session, user_id, family_id, category_id, amount, description)` → `Expense`
- `bot/database/crud.py:create_income(session, user_id, family_id, category_id, amount, description)` → `Income`
- `bot/utils/formatters.py:format_amount(amount)` → formatted string like "500,00"
- `bot/database.models.CategoryTypeEnum.EXPENSE` / `.INCOME`

### Handler registration

The `InlineQueryHandler` has no ordering conflicts — it only matches `inline_query` updates, not `message` or `callback_query`. Register it alongside other handlers in `bot/__init__.py`. The `ChosenInlineResultHandler` similarly only matches `chosen_inline_result` updates.

### `allowed_updates`

Currently `bot/__init__.py:317` passes `allowed_updates=["message", "callback_query", "pre_checkout_query"]`. We must add `"inline_query"` and `"chosen_inline_result"` to this list.

---

### Task 1: Add inline-mode message constants

**Files:**
- Modify: `bot/utils/constants.py`

- [ ] **Step 1: Add inline mode constants to `bot/utils/constants.py`**

After the existing `MSG_TEXT_EXPENSE_SELECT_FAMILY` block (around line 286), add:

```python
# Inline mode messages
MSG_INLINE_EXPENSE_TITLE = "💸 Расход: {amount} — {description}"
MSG_INLINE_EXPENSE_TITLE_NO_DESC = "💸 Расход: {amount}"
MSG_INLINE_INCOME_TITLE = "💰 Доход: {amount} — {description}"
MSG_INLINE_INCOME_TITLE_NO_DESC = "💰 Доход: {amount}"
MSG_INLINE_EXPENSE_BODY = "✅ {icon} {category}: {amount} — {description}"
MSG_INLINE_EXPENSE_BODY_NO_DESC = "✅ {icon} {category}: {amount}"
MSG_INLINE_INCOME_BODY = "✅ Доход: {amount} — {description}"
MSG_INLINE_INCOME_BODY_NO_DESC = "✅ Доход: {amount}"
MSG_INLINE_DESCRIPTION = "Нажмите, чтобы сохранить"
MSG_INLINE_NO_PARSE = "Введите сумму, например: 500 кофе"
MSG_INLINE_NOT_REGISTERED = (
    "Вы не зарегистрированы. Откройте бота и нажмите /start"
)
MSG_INLINE_NO_FAMILY = (
    "У вас нет семьи. Откройте бота и создайте семью."
)
MSG_INLINE_MULTI_FAMILY = (
    "📝 {amount} — {description}\n\n"
    "У вас несколько семей. Откройте бота, чтобы выбрать семью."
)
MSG_INLINE_NO_CATEGORY = (
    "📝 {amount} — {description}\n\n"
    "Категория не определена. Откройте бота, чтобы выбрать категорию."
)
```

- [ ] **Step 2: Run lint to verify**

Run: `python3 -m flake8 bot/utils/constants.py --max-line-length=100`
Expected: No new errors (pre-existing ones on lines 31, 35 are OK)

- [ ] **Step 3: Commit**

```bash
git add bot/utils/constants.py
git commit -m "feat(inline): add message constants for inline mode"
```

---

### Task 2: Create inline expense handler

**Files:**
- Create: `bot/handlers/inline_expense.py`
- Test: `tests/test_inline_expense.py`

- [ ] **Step 1: Write tests for inline handler**

Create `tests/test_inline_expense.py`:

```python
"""Tests for inline expense handler."""
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

from bot.handlers.inline_expense import (
    build_inline_results,
    _encode_result_id,
    _decode_result_id,
)


class TestResultIdEncoding:
    def test_encode_decode_expense(self):
        result_id = _encode_result_id(
            family_id=7, category_id=3, amount=Decimal("500"),
            description="кофе", is_income=False,
        )
        decoded = _decode_result_id(result_id)
        assert decoded is not None
        assert decoded["family_id"] == 7
        assert decoded["category_id"] == 3
        assert decoded["amount"] == Decimal("500")
        assert decoded["description"] == "кофе"
        assert decoded["is_income"] is False

    def test_encode_decode_income(self):
        result_id = _encode_result_id(
            family_id=1, category_id=5, amount=Decimal("50000"),
            description="зарплата", is_income=True,
        )
        decoded = _decode_result_id(result_id)
        assert decoded is not None
        assert decoded["is_income"] is True
        assert decoded["amount"] == Decimal("50000")

    def test_encode_decode_no_description(self):
        result_id = _encode_result_id(
            family_id=7, category_id=3, amount=Decimal("1500"),
            description="", is_income=False,
        )
        decoded = _decode_result_id(result_id)
        assert decoded is not None
        assert decoded["description"] == ""

    def test_decode_invalid_string(self):
        assert _decode_result_id("garbage") is None

    def test_decode_empty_string(self):
        assert _decode_result_id("") is None


class TestBuildInlineResults:
    def test_valid_expense_with_category(self):
        from bot.utils.text_parser import ParsedTransaction

        parsed = ParsedTransaction(
            amount=Decimal("500"), description="кофе", is_income=False
        )
        cat = MagicMock()
        cat.id = 3
        cat.name = "Продукты"
        cat.icon = "🍽"

        family = MagicMock()
        family.id = 7
        family.name = "Мои финансы"

        results = build_inline_results(
            parsed=parsed,
            families=[family],
            categories=[cat],
            category_id=3,
        )
        assert len(results) == 1
        assert "500" in results[0].title
        assert "кофе" in results[0].title

    def test_valid_expense_no_category(self):
        from bot.utils.text_parser import ParsedTransaction

        parsed = ParsedTransaction(
            amount=Decimal("350"), description="рандом", is_income=False
        )
        cat1 = MagicMock()
        cat1.id = 1
        cat1.name = "Продукты"
        cat1.icon = "🍽"
        cat2 = MagicMock()
        cat2.id = 2
        cat2.name = "Транспорт"
        cat2.icon = "🚕"

        family = MagicMock()
        family.id = 7
        family.name = "Мои финансы"

        results = build_inline_results(
            parsed=parsed,
            families=[family],
            categories=[cat1, cat2],
            category_id=None,
        )
        assert len(results) == 2
        assert any("Продукты" in r.title for r in results)
        assert any("Транспорт" in r.title for r in results)

    def test_multiple_families_returns_empty(self):
        from bot.utils.text_parser import ParsedTransaction

        parsed = ParsedTransaction(
            amount=Decimal("500"), description="кофе", is_income=False
        )
        f1 = MagicMock()
        f1.id = 1
        f2 = MagicMock()
        f2.id = 2

        results = build_inline_results(
            parsed=parsed,
            families=[f1, f2],
            categories=[],
            category_id=None,
        )
        assert len(results) == 0

    def test_income_result(self):
        from bot.utils.text_parser import ParsedTransaction

        parsed = ParsedTransaction(
            amount=Decimal("50000"), description="зарплата",
            is_income=True,
        )
        cat = MagicMock()
        cat.id = 5
        cat.name = "Зарплата"
        cat.icon = "💰"

        family = MagicMock()
        family.id = 7

        results = build_inline_results(
            parsed=parsed,
            families=[family],
            categories=[cat],
            category_id=5,
        )
        assert len(results) == 1
        assert "50" in results[0].title
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_inline_expense.py -v`
Expected: FAIL — `ImportError: cannot import name 'build_inline_results' from 'bot.handlers.inline_expense'`

- [ ] **Step 3: Implement inline expense handler**

Create `bot/handlers/inline_expense.py`:

```python
"""Inline mode handler — type @botname 500 кофе in any chat."""

import json
import logging
from decimal import Decimal
from typing import Optional

from telegram import (
    InlineQueryResultArticle,
    InlineQueryResultsButton,
    InputTextMessageContent,
    Update,
)
from telegram.ext import (
    ChosenInlineResultHandler,
    ContextTypes,
    InlineQueryHandler,
)

from bot.database import crud, get_db
from bot.database.models import CategoryTypeEnum
from bot.utils.constants import (
    CATEGORY_KEYWORDS,
    INCOME_CATEGORY_KEYWORDS,
    MSG_INLINE_DESCRIPTION,
    MSG_INLINE_EXPENSE_BODY,
    MSG_INLINE_EXPENSE_BODY_NO_DESC,
    MSG_INLINE_EXPENSE_TITLE,
    MSG_INLINE_EXPENSE_TITLE_NO_DESC,
    MSG_INLINE_INCOME_BODY,
    MSG_INLINE_INCOME_BODY_NO_DESC,
    MSG_INLINE_INCOME_TITLE,
    MSG_INLINE_INCOME_TITLE_NO_DESC,
    MSG_INLINE_NO_PARSE,
    MSG_INLINE_NOT_REGISTERED,
)
from bot.utils.formatters import format_amount
from bot.utils.text_parser import (
    ParsedTransaction,
    match_category_by_keywords,
    parse_transaction_text,
)

logger = logging.getLogger(__name__)

_MAX_RESULT_ID_LEN = 64


def _encode_result_id(
    family_id: int,
    category_id: int,
    amount: Decimal,
    description: str,
    is_income: bool,
) -> str:
    payload = json.dumps(
        {
            "f": family_id,
            "c": category_id,
            "a": str(amount),
            "d": description,
            "i": is_income,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    if len(payload) > _MAX_RESULT_ID_LEN:
        payload = json.dumps(
            {
                "f": family_id,
                "c": category_id,
                "a": str(amount),
                "d": description[:20],
                "i": is_income,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
    return payload


def _decode_result_id(result_id: str) -> Optional[dict]:
    try:
        data = json.loads(result_id)
        return {
            "family_id": data["f"],
            "category_id": data["c"],
            "amount": Decimal(data["a"]),
            "description": data["d"],
            "is_income": data["i"],
        }
    except (json.JSONDecodeError, KeyError, Exception):
        return None


def _find_category_id(
    parsed: ParsedTransaction, categories: list
) -> Optional[int]:
    keywords_map = (
        INCOME_CATEGORY_KEYWORDS if parsed.is_income else CATEGORY_KEYWORDS
    )
    matched_name = match_category_by_keywords(
        parsed.description, keywords_map
    )
    if matched_name is None:
        return None
    for cat in categories:
        if cat.name == matched_name:
            return cat.id
    return None


def build_inline_results(
    parsed: ParsedTransaction,
    families: list,
    categories: list,
    category_id: Optional[int],
) -> list[InlineQueryResultArticle]:
    if len(families) != 1:
        return []

    family = families[0]
    formatted_amount = format_amount(parsed.amount)
    results = []

    if category_id is not None:
        cat = next((c for c in categories if c.id == category_id), None)
        icon = cat.icon if cat else "📦"
        cat_name = cat.name if cat else "Прочее"

        if parsed.is_income:
            if parsed.description:
                title = MSG_INLINE_INCOME_TITLE.format(
                    amount=formatted_amount,
                    description=parsed.description,
                )
                body = MSG_INLINE_INCOME_BODY.format(
                    amount=formatted_amount,
                    description=parsed.description,
                )
            else:
                title = MSG_INLINE_INCOME_TITLE_NO_DESC.format(
                    amount=formatted_amount
                )
                body = MSG_INLINE_INCOME_BODY_NO_DESC.format(
                    amount=formatted_amount
                )
        else:
            if parsed.description:
                title = MSG_INLINE_EXPENSE_TITLE.format(
                    amount=formatted_amount,
                    description=parsed.description,
                )
                body = MSG_INLINE_EXPENSE_BODY.format(
                    icon=icon,
                    category=cat_name,
                    amount=formatted_amount,
                    description=parsed.description,
                )
            else:
                title = MSG_INLINE_EXPENSE_TITLE_NO_DESC.format(
                    amount=formatted_amount
                )
                body = MSG_INLINE_EXPENSE_BODY_NO_DESC.format(
                    icon=icon,
                    category=cat_name,
                    amount=formatted_amount,
                )

        rid = _encode_result_id(
            family_id=family.id,
            category_id=category_id,
            amount=parsed.amount,
            description=parsed.description,
            is_income=parsed.is_income,
        )
        results.append(
            InlineQueryResultArticle(
                id=rid,
                title=title,
                description=MSG_INLINE_DESCRIPTION,
                input_message_content=InputTextMessageContent(body),
            )
        )
    else:
        for cat in categories:
            icon = cat.icon
            cat_name = cat.name
            if parsed.is_income:
                if parsed.description:
                    title = (
                        f"{icon} {cat_name}: "
                        f"{formatted_amount} — {parsed.description}"
                    )
                    body = MSG_INLINE_INCOME_BODY.format(
                        amount=formatted_amount,
                        description=parsed.description,
                    )
                else:
                    title = f"{icon} {cat_name}: {formatted_amount}"
                    body = MSG_INLINE_INCOME_BODY_NO_DESC.format(
                        amount=formatted_amount
                    )
            else:
                if parsed.description:
                    title = (
                        f"{icon} {cat_name}: "
                        f"{formatted_amount} — {parsed.description}"
                    )
                    body = MSG_INLINE_EXPENSE_BODY.format(
                        icon=icon,
                        category=cat_name,
                        amount=formatted_amount,
                        description=parsed.description,
                    )
                else:
                    title = f"{icon} {cat_name}: {formatted_amount}"
                    body = MSG_INLINE_EXPENSE_BODY_NO_DESC.format(
                        icon=icon,
                        category=cat_name,
                        amount=formatted_amount,
                    )

            rid = _encode_result_id(
                family_id=family.id,
                category_id=cat.id,
                amount=parsed.amount,
                description=parsed.description,
                is_income=parsed.is_income,
            )
            results.append(
                InlineQueryResultArticle(
                    id=rid,
                    title=title,
                    description=MSG_INLINE_DESCRIPTION,
                    input_message_content=InputTextMessageContent(body),
                )
            )

    return results


async def handle_inline_query(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.inline_query or not update.effective_user:
        return

    query = update.inline_query.query.strip()
    if not query:
        await update.inline_query.answer(
            results=[],
            cache_time=5,
            button=InlineQueryResultsButton(
                text=MSG_INLINE_NO_PARSE,
                start_parameter="start",
            ),
        )
        return

    parsed = parse_transaction_text(query)
    if parsed is None:
        await update.inline_query.answer(
            results=[],
            cache_time=5,
            button=InlineQueryResultsButton(
                text=MSG_INLINE_NO_PARSE,
                start_parameter="start",
            ),
        )
        return

    telegram_id = update.effective_user.id

    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, telegram_id)
        if not user:
            await update.inline_query.answer(
                results=[],
                cache_time=5,
                button=InlineQueryResultsButton(
                    text=MSG_INLINE_NOT_REGISTERED,
                    start_parameter="start",
                ),
            )
            return

        families = await crud.get_user_families(session, user.id)
        if not families or len(families) != 1:
            await update.inline_query.answer(
                results=[],
                cache_time=5,
                button=InlineQueryResultsButton(
                    text=MSG_INLINE_NO_PARSE,
                    start_parameter="start",
                ),
            )
            return

        family = families[0]
        cat_type = (
            CategoryTypeEnum.INCOME
            if parsed.is_income
            else CategoryTypeEnum.EXPENSE
        )
        categories = await crud.get_family_categories(session, family.id)
        categories = [
            c for c in categories if c.category_type == cat_type
        ]

        category_id = _find_category_id(parsed, categories)

        results = build_inline_results(
            parsed=parsed,
            families=families,
            categories=categories,
            category_id=category_id,
        )

        await update.inline_query.answer(
            results=results,
            cache_time=5,
            is_personal=True,
        )


async def handle_chosen_inline_result(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.chosen_inline_result or not update.effective_user:
        return

    result_id = update.chosen_inline_result.result_id
    data = _decode_result_id(result_id)
    if data is None:
        logger.warning(f"Invalid inline result_id: {result_id}")
        return

    telegram_id = update.effective_user.id

    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, telegram_id)
        if not user:
            return

        if data["is_income"]:
            await crud.create_income(
                session,
                user_id=user.id,
                family_id=data["family_id"],
                category_id=data["category_id"],
                amount=data["amount"],
                description=data["description"] or None,
            )
        else:
            await crud.create_expense(
                session,
                user_id=user.id,
                family_id=data["family_id"],
                category_id=data["category_id"],
                amount=data["amount"],
                description=data["description"] or None,
            )

    kind = "income" if data["is_income"] else "expense"
    logger.info(
        f"Inline {kind}: user={telegram_id}, "
        f"amount={data['amount']}, desc='{data['description']}'"
    )


inline_query_handler = InlineQueryHandler(handle_inline_query)
chosen_inline_result_handler = ChosenInlineResultHandler(
    handle_chosen_inline_result
)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_inline_expense.py -v`
Expected: All 9 tests PASS

- [ ] **Step 5: Run full test suite**

Run: `python3 -m pytest tests/ -v`
Expected: All 129+ tests PASS

- [ ] **Step 6: Run lint on new file**

Run: `python3 -m flake8 bot/handlers/inline_expense.py --max-line-length=100`
Expected: No errors

- [ ] **Step 7: Commit**

```bash
git add bot/handlers/inline_expense.py tests/test_inline_expense.py
git commit -m "feat(inline): add inline query handler with chosen result saving"
```

---

### Task 3: Register inline handlers and update allowed_updates

**Files:**
- Modify: `bot/__init__.py`

- [ ] **Step 1: Add imports in `bot/__init__.py`**

After the existing `text_expense` import block (around line 155-159), add:

```python
from bot.handlers.inline_expense import (
    chosen_inline_result_handler,
    inline_query_handler,
)
```

- [ ] **Step 2: Register inline handlers**

After the text expense handlers block (around line 291, after `app.add_handler(text_expense_handler)`), add:

```python
# Register inline mode handlers
app.add_handler(inline_query_handler)
app.add_handler(chosen_inline_result_handler)
```

- [ ] **Step 3: Update `allowed_updates`**

In the `start()` method, change line 318 from:

```python
allowed_updates=["message", "callback_query", "pre_checkout_query"]
```

to:

```python
allowed_updates=[
    "message",
    "callback_query",
    "pre_checkout_query",
    "inline_query",
    "chosen_inline_result",
]
```

- [ ] **Step 4: Run full test suite**

Run: `python3 -m pytest tests/ -v`
Expected: All tests PASS (including `test_bot_setup` which exercises `FamilyFinanceBot.setup()`)

- [ ] **Step 5: Run lint**

Run: `python3 -m flake8 bot/__init__.py --max-line-length=100`
Expected: No new errors

- [ ] **Step 6: Commit**

```bash
git add bot/__init__.py
git commit -m "feat(inline): register inline handlers, add inline_query to allowed_updates"
```

---

### Task 4: Enable inline mode in BotFather

This is a manual/deployment step, not code. Document it.

**Files:**
- None (deployment instruction only)

- [ ] **Step 1: Document BotFather setup**

The bot owner must run these commands in a chat with `@BotFather`:

1. `/setinline` → select the bot → set placeholder text: `500 кофе`
2. `/setinlinefeedback` → select the bot → set to `100%` (required for `ChosenInlineResult` to be delivered)

Without step 1, inline mode won't be available to users at all.
Without step 2, transactions won't be saved to DB when users tap results.

- [ ] **Step 2: Commit all remaining changes and run final verification**

Run: `python3 -m pytest tests/ -v`
Expected: All tests PASS

Run: `python3 -m flake8 bot/handlers/inline_expense.py bot/utils/constants.py bot/__init__.py --max-line-length=100`
Expected: No new errors
