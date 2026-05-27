# Screenshot Scanning Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let premium users send photos of receipts/checks to the bot, which uses Claude API to extract transaction data (amount, description, category suggestion), then creates an expense via the existing flow with user confirmation.

**Architecture:** A new `bot/utils/ai_extractor.py` module handles Claude API calls for receipt image parsing. A new `bot/handlers/screenshot.py` ConversationHandler manages the user flow: receive photo → extract data → show confirmation → select family → select category → save expense. Premium gate via `@premium_required` decorator. `ANTHROPIC_API_KEY` env var (optional — bot works without it).

**Tech Stack:** `anthropic` Python SDK (async client), Claude `claude-sonnet-4-6` for structured extraction, python-telegram-bot photo download API, existing SQLAlchemy async CRUD.

---

## File Map

| Action | Path | Responsibility |
|--------|------|----------------|
| Create | `bot/utils/ai_extractor.py` | Claude API call, structured JSON extraction from receipt images |
| Create | `bot/handlers/screenshot.py` | ConversationHandler: photo → extraction → confirmation → family/category → save |
| Modify | `config/settings.py` | Add `ANTHROPIC_API_KEY` optional env var |
| Modify | `bot/utils/constants.py` | Add screenshot-related Russian strings |
| Modify | `bot/utils/navigation.py` | Add `STATE_SCAN_RECEIPT` constant |
| Modify | `bot/handlers/navigation.py` | Add scan_receipt route to `NAVIGATION_ROUTES` |
| Modify | `bot/__init__.py` | Register screenshot handler + photo filter |
| Modify | `bot/database/crud.py` | Add `receipt_photo_id` param to `create_expense` |
| Modify | `requirements.txt` | Add `anthropic>=0.45.0` |
| Modify | `bot/utils/constants.py` | Update `MSG_PREMIUM_UPGRADE` to remove "(скоро)" from screenshot line |
| Create | `tests/test_screenshot.py` | Tests for ai_extractor and screenshot handler helpers |

---

## Task 1: Add `anthropic` Dependency and `ANTHROPIC_API_KEY` Setting

**Files:**
- Modify: `requirements.txt`
- Modify: `config/settings.py:16-66`

- [ ] **Step 1: Add anthropic to requirements.txt**

Add after the `python-dotenv==1.0.0` line:

```
# AI (receipt scanning)
anthropic>=0.45.0
```

- [ ] **Step 2: Add ANTHROPIC_API_KEY to settings**

In `config/settings.py`, add after the `ADMIN_USER_IDS` block (after line 36):

```python
    # AI Configuration (optional — bot works without it)
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
```

- [ ] **Step 3: Install the new dependency**

Run: `pip install anthropic>=0.45.0`
Expected: Successfully installed anthropic

- [ ] **Step 4: Verify import works**

Run: `python3 -c "from config.settings import settings; print('API key set:', bool(settings.ANTHROPIC_API_KEY))"`
Expected: `API key set: False` (or True if `.env` has the key)

- [ ] **Step 5: Commit**

```bash
git add requirements.txt config/settings.py
git commit -m "feat: add anthropic SDK dependency and ANTHROPIC_API_KEY setting"
```

---

## Task 2: Add Screenshot-Related Constants

**Files:**
- Modify: `bot/utils/constants.py:117-165`

- [ ] **Step 1: Add screenshot constants**

Append to the end of `bot/utils/constants.py`:

```python
# ============================================================================
# Screenshot Scanning
# ============================================================================

SCAN_DAILY_LIMIT = 10

MSG_SCAN_SEND_PHOTO = (
    "📸 <b>Сканирование чека</b>\n\n"
    "Отправьте фото чека или скриншот банковского приложения.\n\n"
    "Я распознаю сумму, описание и предложу категорию."
)

MSG_SCAN_PROCESSING = "⏳ Анализирую изображение..."

MSG_SCAN_RESULT = (
    "📸 <b>Результат сканирования</b>\n\n"
    "💰 Сумма: <b>{amount}</b>\n"
    "{description_line}"
    "{category_line}"
    "\nВыберите действие:"
)

MSG_SCAN_DESCRIPTION_LINE = "📝 Описание: {description}\n"
MSG_SCAN_CATEGORY_LINE = "🏷️ Категория (предложение): {category}\n"

MSG_SCAN_ERROR = (
    "❌ Не удалось распознать данные из изображения.\n\n"
    "Попробуйте отправить более чёткое фото чека."
)

MSG_SCAN_NO_API_KEY = (
    "❌ Функция сканирования чеков временно недоступна.\n"
    "Обратитесь к администратору."
)

MSG_SCAN_DAILY_LIMIT = (
    "📸 Вы использовали <b>{count}/{limit}</b> сканирований сегодня.\n\n"
    "Лимит обновится завтра."
)

MSG_SCAN_SAVED = (
    "✅ <b>Расход сохранён!</b>\n\n"
    "💰 Сумма: <b>{amount}</b>\n"
    "🏷️ Категория: {category}\n"
    "{description_line}"
    "👨‍👩‍👧‍👦 Семья: {family}"
)
```

- [ ] **Step 2: Update MSG_PREMIUM_UPGRADE to remove "(скоро)" from screenshot line**

In `bot/utils/constants.py`, change the line:

```python
    "• 📸 Сканирование чеков (скоро)\n"
```

to:

```python
    "• 📸 Сканирование чеков\n"
```

- [ ] **Step 3: Commit**

```bash
git add bot/utils/constants.py
git commit -m "feat: add screenshot scanning constants and Russian strings"
```

---

## Task 3: AI Extractor Module

**Files:**
- Create: `bot/utils/ai_extractor.py`
- Create: `tests/test_screenshot.py`

- [ ] **Step 1: Write failing tests for the extractor**

Create `tests/test_screenshot.py`:

```python
"""Tests for screenshot scanning system."""

import json
from dataclasses import asdict
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from bot.utils.ai_extractor import ExtractedTransaction, parse_extraction_response


def test_extracted_transaction_defaults():
    """ExtractedTransaction should have sensible defaults."""
    tx = ExtractedTransaction()
    assert tx.amount is None
    assert tx.currency is None
    assert tx.description is None
    assert tx.category_suggestion is None
    assert tx.transaction_type == "expense"
    assert tx.confidence == 0.0


def test_parse_extraction_response_valid():
    """Should parse a well-formed JSON response from Claude."""
    raw = json.dumps({
        "amount": "1500.00",
        "currency": "RUB",
        "description": "Пятёрочка",
        "category_suggestion": "Продукты",
        "transaction_type": "expense",
        "confidence": 0.95,
    })
    result = parse_extraction_response(raw)
    assert result.amount == Decimal("1500.00")
    assert result.description == "Пятёрочка"
    assert result.category_suggestion == "Продукты"
    assert result.confidence == 0.95


def test_parse_extraction_response_partial():
    """Should handle partial data (only amount)."""
    raw = json.dumps({"amount": "250", "confidence": 0.6})
    result = parse_extraction_response(raw)
    assert result.amount == Decimal("250")
    assert result.description is None
    assert result.category_suggestion is None


def test_parse_extraction_response_invalid_json():
    """Should return None for invalid JSON."""
    result = parse_extraction_response("not json at all")
    assert result is None


def test_parse_extraction_response_no_amount():
    """Should return None when amount is missing."""
    raw = json.dumps({"description": "Something", "confidence": 0.5})
    result = parse_extraction_response(raw)
    assert result is None


def test_parse_extraction_response_invalid_amount():
    """Should return None when amount is not a valid number."""
    raw = json.dumps({"amount": "abc", "confidence": 0.5})
    result = parse_extraction_response(raw)
    assert result is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_screenshot.py -v`
Expected: FAIL — `bot.utils.ai_extractor` doesn't exist.

- [ ] **Step 3: Create `bot/utils/ai_extractor.py`**

```python
"""AI-powered receipt/screenshot extraction using Claude API."""

import json
import logging
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Optional

logger = logging.getLogger(__name__)

EXTRACTION_SYSTEM_PROMPT = """You are a financial receipt data extractor. You analyze images of receipts, bank app screenshots, and payment confirmations.

Extract the following data and return ONLY a JSON object (no markdown, no explanation):
{
    "amount": "numeric string, e.g. '1500.00'",
    "currency": "3-letter code or symbol, e.g. 'RUB' or '₽'",
    "description": "merchant name or payment description, in Russian if visible",
    "category_suggestion": "one of: Продукты, Транспорт, Развлечения, Здоровье, Одежда, Дом, Кафе и рестораны, Связь, Подписки, Образование, Подарки, Прочее",
    "transaction_type": "expense or income",
    "confidence": 0.0 to 1.0
}

Rules:
- amount MUST be a plain number string without currency symbols or spaces
- If you cannot determine a field, omit it from the JSON
- If you cannot determine the amount at all, return {"confidence": 0.0}
- For Russian receipts, extract the total (ИТОГО/ИТОГ/ВСЕГО) amount
- confidence reflects how certain you are about the extraction overall"""


@dataclass
class ExtractedTransaction:
    amount: Optional[Decimal] = None
    currency: Optional[str] = None
    description: Optional[str] = None
    category_suggestion: Optional[str] = None
    transaction_type: str = "expense"
    confidence: float = 0.0


def parse_extraction_response(raw_text: str) -> Optional[ExtractedTransaction]:
    try:
        data = json.loads(raw_text)
    except (json.JSONDecodeError, TypeError):
        logger.warning("Failed to parse extraction response as JSON")
        return None

    amount_str = data.get("amount")
    if not amount_str:
        return None

    try:
        amount = Decimal(str(amount_str).replace(",", ".").replace(" ", ""))
        if amount <= 0:
            return None
    except (InvalidOperation, ValueError):
        return None

    return ExtractedTransaction(
        amount=amount,
        currency=data.get("currency"),
        description=data.get("description"),
        category_suggestion=data.get("category_suggestion"),
        transaction_type=data.get("transaction_type", "expense"),
        confidence=float(data.get("confidence", 0.0)),
    )


async def extract_from_image(image_bytes: bytes, api_key: str) -> Optional[ExtractedTransaction]:
    import anthropic

    if not api_key:
        logger.error("ANTHROPIC_API_KEY is not set")
        return None

    try:
        client = anthropic.AsyncAnthropic(api_key=api_key)

        import base64

        image_b64 = base64.b64encode(image_bytes).decode("utf-8")

        message = await client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=500,
            system=EXTRACTION_SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": image_b64,
                            },
                        },
                        {
                            "type": "text",
                            "text": "Извлеки данные из этого чека/скриншота.",
                        },
                    ],
                }
            ],
        )

        raw_text = message.content[0].text
        logger.info(f"Claude extraction response: {raw_text[:200]}")
        return parse_extraction_response(raw_text)

    except Exception as e:
        logger.error(f"Claude API extraction failed: {e}")
        return None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_screenshot.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add bot/utils/ai_extractor.py tests/test_screenshot.py
git commit -m "feat: add AI receipt extractor module with Claude API integration"
```

---

## Task 4: Add `receipt_photo_id` Parameter to `create_expense` CRUD

**Files:**
- Modify: `bot/database/crud.py:1094-1133`
- Test: `tests/test_screenshot.py`

- [ ] **Step 1: Write failing test**

Append to `tests/test_screenshot.py`:

```python
from bot.database import crud
from bot.database.models import (
    Category,
    CategoryTypeEnum,
    Expense,
    Family,
    FamilyMember,
    RoleEnum,
    User,
)


async def test_create_expense_with_receipt_photo_id(test_session):
    """create_expense should accept and store receipt_photo_id."""
    user = User(telegram_id=888000101, name="Receipt Test")
    family = Family(name="Receipt Fam", invite_code="RCPTST01")
    category = Category(name="Receipt Cat", icon="🧪", is_default=True)
    test_session.add_all([user, family, category])
    await test_session.commit()
    await test_session.refresh(user)
    await test_session.refresh(family)
    await test_session.refresh(category)

    member = FamilyMember(user_id=user.id, family_id=family.id, role=RoleEnum.MEMBER)
    test_session.add(member)
    await test_session.commit()

    expense = await crud.create_expense(
        test_session,
        user_id=user.id,
        family_id=family.id,
        category_id=category.id,
        amount=Decimal("1500.00"),
        description="Пятёрочка",
        receipt_photo_id="AgACAgIAAxkBAAI_test_photo_id",
    )
    await test_session.refresh(expense)

    assert expense.receipt_photo_id == "AgACAgIAAxkBAAI_test_photo_id"
    assert expense.amount == Decimal("1500.00")
    assert expense.description == "Пятёрочка"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_screenshot.py::test_create_expense_with_receipt_photo_id -v`
Expected: FAIL — `create_expense() got an unexpected keyword argument 'receipt_photo_id'`

- [ ] **Step 3: Add `receipt_photo_id` parameter to `create_expense`**

In `bot/database/crud.py`, modify the `create_expense` function signature (line 1094) to add the parameter:

```python
async def create_expense(
    session: AsyncSession,
    user_id: int,
    family_id: int,
    category_id: int,
    amount: float,
    description: Optional[str] = None,
    receipt_photo_id: Optional[str] = None,
) -> Expense:
```

And in the `Expense(...)` constructor (line 1116), add the field:

```python
        expense = Expense(
            user_id=user_id,
            family_id=family_id,
            category_id=category_id,
            amount=Decimal(str(amount)),
            description=description,
            receipt_photo_id=receipt_photo_id,
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/test_screenshot.py::test_create_expense_with_receipt_photo_id -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add bot/database/crud.py tests/test_screenshot.py
git commit -m "feat: add receipt_photo_id parameter to create_expense CRUD"
```

---

## Task 5: Category Matching Helper

**Files:**
- Modify: `bot/utils/ai_extractor.py`
- Test: `tests/test_screenshot.py`

- [ ] **Step 1: Write failing tests for category matching**

Append to `tests/test_screenshot.py`:

```python
from bot.utils.ai_extractor import match_category


async def test_match_category_exact(test_session):
    """Exact name match should return the category."""
    family = Family(name="Match Fam", invite_code="MATCH001")
    test_session.add(family)
    await test_session.commit()
    await test_session.refresh(family)

    cat = Category(
        name="Продукты", icon="🛒", is_default=True,
        category_type=CategoryTypeEnum.EXPENSE,
    )
    test_session.add(cat)
    await test_session.commit()
    await test_session.refresh(cat)

    result = await match_category(test_session, family.id, "Продукты")
    assert result is not None
    assert result.name == "Продукты"


async def test_match_category_case_insensitive(test_session):
    """Match should be case-insensitive."""
    family = Family(name="Match Fam 2", invite_code="MATCH002")
    test_session.add(family)
    await test_session.commit()
    await test_session.refresh(family)

    cat = Category(
        name="Транспорт", icon="🚗", is_default=True,
        category_type=CategoryTypeEnum.EXPENSE,
    )
    test_session.add(cat)
    await test_session.commit()
    await test_session.refresh(cat)

    result = await match_category(test_session, family.id, "транспорт")
    assert result is not None
    assert result.name == "Транспорт"


async def test_match_category_no_match(test_session):
    """No match should return None."""
    family = Family(name="Match Fam 3", invite_code="MATCH003")
    test_session.add(family)
    await test_session.commit()
    await test_session.refresh(family)

    result = await match_category(test_session, family.id, "Несуществующая")
    assert result is None


async def test_match_category_none_suggestion(test_session):
    """None suggestion should return None."""
    family = Family(name="Match Fam 4", invite_code="MATCH004")
    test_session.add(family)
    await test_session.commit()
    await test_session.refresh(family)

    result = await match_category(test_session, family.id, None)
    assert result is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_screenshot.py -v -k "match_category"`
Expected: FAIL — `match_category` doesn't exist.

- [ ] **Step 3: Add `match_category` to `bot/utils/ai_extractor.py`**

Append to the end of `bot/utils/ai_extractor.py`:

```python
async def match_category(session, family_id: int, suggestion: Optional[str]):
    if not suggestion:
        return None

    from bot.database.crud import get_family_categories
    from bot.database.models import CategoryTypeEnum

    categories = await get_family_categories(
        session, family_id, category_type=CategoryTypeEnum.EXPENSE
    )

    suggestion_lower = suggestion.lower().strip()
    for cat in categories:
        if cat.name.lower().strip() == suggestion_lower:
            return cat

    return None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_screenshot.py -v -k "match_category"`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add bot/utils/ai_extractor.py tests/test_screenshot.py
git commit -m "feat: add category matching helper for receipt scanning"
```

---

## Task 6: Screenshot ConversationHandler

**Files:**
- Create: `bot/handlers/screenshot.py`
- Test: `tests/test_screenshot.py`

- [ ] **Step 1: Write failing test for scan data class**

Append to `tests/test_screenshot.py`:

```python
from bot.handlers.screenshot import ScanData


def test_scan_data_defaults():
    """ScanData should initialize with None fields."""
    data = ScanData()
    assert data.family_id is None
    assert data.photo_file_id is None
    assert data.amount is None
    assert data.category_id is None
    assert data.description is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_screenshot.py::test_scan_data_defaults -v`
Expected: FAIL — `bot.handlers.screenshot` doesn't exist.

- [ ] **Step 3: Create `bot/handlers/screenshot.py`**

```python
"""Screenshot scanning handler — premium-only receipt photo parsing."""

import logging
from dataclasses import dataclass
from decimal import Decimal
from enum import IntEnum
from typing import Optional

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from bot.database import CategoryTypeEnum, crud, get_db
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MSG_SCAN_DAILY_LIMIT,
    MSG_SCAN_ERROR,
    MSG_SCAN_NO_API_KEY,
    MSG_SCAN_PROCESSING,
    MSG_SCAN_RESULT,
    MSG_SCAN_SAVED,
    MSG_SCAN_SEND_PHOTO,
    MSG_SCAN_DESCRIPTION_LINE,
    MSG_SCAN_CATEGORY_LINE,
    SCAN_DAILY_LIMIT,
)
from bot.utils.formatters import format_amount
from bot.utils.helpers import (
    answer_query_safely,
    end_conversation_silently,
    extract_id_from_callback,
    get_user_id,
    handle_db_operation,
    notify_expense_to_family,
    safe_html,
)
from bot.utils.keyboards import add_navigation_buttons, get_home_button
from bot.utils.premium import build_upgrade_keyboard

logger = logging.getLogger(__name__)


class ConversationState(IntEnum):
    WAITING_PHOTO = 0
    CONFIRM_RESULT = 1
    SELECT_FAMILY = 2
    SELECT_CATEGORY = 3


class CallbackPattern:
    SCAN_START = "scan_receipt"
    CONFIRM_AMOUNT = "scan_confirm"
    EDIT_AMOUNT = "scan_edit_amount"
    CANCEL = "scan_cancel"
    SELECT_FAMILY_PREFIX = "scan_family_"
    SELECT_CATEGORY_PREFIX = "scan_cat_"


MAIN_NAV_PATTERN = "^(start|categories|settings|help|add_expense|add_income|my_expenses|family_expenses|my_families|create_family|join_family|family_settings|stats_start|quick_expense|search)$"


@dataclass
class ScanData:
    family_id: Optional[int] = None
    family_name: Optional[str] = None
    photo_file_id: Optional[str] = None
    amount: Optional[Decimal] = None
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    description: Optional[str] = None
    category_suggestion: Optional[str] = None

    @classmethod
    def from_context(cls, context: ContextTypes.DEFAULT_TYPE) -> "ScanData":
        return cls(
            family_id=context.user_data.get("scan_family_id"),
            family_name=context.user_data.get("scan_family_name"),
            photo_file_id=context.user_data.get("scan_photo_file_id"),
            amount=context.user_data.get("scan_amount"),
            category_id=context.user_data.get("scan_category_id"),
            category_name=context.user_data.get("scan_category_name"),
            description=context.user_data.get("scan_description"),
            category_suggestion=context.user_data.get("scan_category_suggestion"),
        )

    def save_to_context(self, context: ContextTypes.DEFAULT_TYPE) -> None:
        context.user_data["scan_family_id"] = self.family_id
        context.user_data["scan_family_name"] = self.family_name
        context.user_data["scan_photo_file_id"] = self.photo_file_id
        context.user_data["scan_amount"] = self.amount
        context.user_data["scan_category_id"] = self.category_id
        context.user_data["scan_category_name"] = self.category_name
        context.user_data["scan_description"] = self.description
        context.user_data["scan_category_suggestion"] = self.category_suggestion

    def clear_from_context(self, context: ContextTypes.DEFAULT_TYPE) -> None:
        for key in [
            "scan_family_id", "scan_family_name", "scan_photo_file_id",
            "scan_amount", "scan_category_id", "scan_category_name",
            "scan_description", "scan_category_suggestion",
        ]:
            context.user_data.pop(key, None)


def _get_scan_count_key() -> str:
    from datetime import datetime

    today = datetime.utcnow().strftime("%Y-%m-%d")
    return f"scan_count_{today}"


async def scan_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = await get_user_id(update, context)
    if not user_id:
        return ConversationHandler.END

    async def check_premium(session):
        user = await crud.get_user_by_telegram_id(session, user_id)
        if not user:
            return None
        return user

    user = await handle_db_operation(check_premium, "Error checking user")
    if not user:
        return ConversationHandler.END

    if not user.is_premium:
        from bot.utils.constants import MSG_PREMIUM_REQUIRED, MSG_PREMIUM_UPGRADE, PREMIUM_STARS_PRICE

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
        return ConversationHandler.END

    from config.settings import settings

    if not settings.ANTHROPIC_API_KEY:
        text = MSG_SCAN_NO_API_KEY
        if update.callback_query:
            await update.callback_query.answer()
            await update.callback_query.edit_message_text(text, reply_markup=get_home_button())
        elif update.message:
            await update.message.reply_text(text, reply_markup=get_home_button())
        return ConversationHandler.END

    count_key = _get_scan_count_key()
    scan_count = context.user_data.get(count_key, 0)
    if scan_count >= SCAN_DAILY_LIMIT:
        text = MSG_SCAN_DAILY_LIMIT.format(count=scan_count, limit=SCAN_DAILY_LIMIT)
        keyboard = get_home_button()
        if update.callback_query:
            await update.callback_query.answer()
            await update.callback_query.edit_message_text(
                text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard,
            )
        elif update.message:
            await update.message.reply_text(
                text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard,
            )
        return ConversationHandler.END

    ScanData().save_to_context(context)

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)],
    ])

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(
            MSG_SCAN_SEND_PHOTO, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard,
        )
    elif update.message:
        await update.message.reply_text(
            MSG_SCAN_SEND_PHOTO, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard,
        )

    return ConversationState.WAITING_PHOTO


async def scan_receive_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not update.message or not update.message.photo:
        await update.message.reply_text(
            "❌ Пожалуйста, отправьте фотографию.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)],
            ]),
        )
        return ConversationState.WAITING_PHOTO

    processing_msg = await update.message.reply_text(MSG_SCAN_PROCESSING)

    photo = update.message.photo[-1]
    photo_file = await context.bot.get_file(photo.file_id)
    image_bytes = await photo_file.download_as_bytearray()

    from config.settings import settings
    from bot.utils.ai_extractor import extract_from_image

    result = await extract_from_image(bytes(image_bytes), settings.ANTHROPIC_API_KEY)

    if not result or not result.amount:
        await processing_msg.edit_text(
            MSG_SCAN_ERROR, parse_mode=HTML_PARSE_MODE, reply_markup=get_home_button(),
        )
        return ConversationHandler.END

    count_key = _get_scan_count_key()
    context.user_data[count_key] = context.user_data.get(count_key, 0) + 1

    scan_data = ScanData.from_context(context)
    scan_data.photo_file_id = photo.file_id
    scan_data.amount = result.amount
    scan_data.description = result.description
    scan_data.category_suggestion = result.category_suggestion
    scan_data.save_to_context(context)

    description_line = ""
    if result.description:
        description_line = MSG_SCAN_DESCRIPTION_LINE.format(
            description=safe_html(result.description)
        )
    category_line = ""
    if result.category_suggestion:
        category_line = MSG_SCAN_CATEGORY_LINE.format(
            category=safe_html(result.category_suggestion)
        )

    text = MSG_SCAN_RESULT.format(
        amount=format_amount(result.amount),
        description_line=description_line,
        category_line=category_line,
    )

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Подтвердить", callback_data=CallbackPattern.CONFIRM_AMOUNT)],
        [InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)],
    ])

    await processing_msg.edit_text(
        text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard,
    )

    return ConversationState.CONFIRM_RESULT


async def scan_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    user_id = await get_user_id(update, context)
    if not user_id:
        return ConversationHandler.END

    async def get_families(session):
        user = await crud.get_user_by_telegram_id(session, user_id)
        if not user:
            return []
        return await crud.get_user_families(session, user.id)

    families = await handle_db_operation(get_families, "Error fetching families")
    if not families:
        await query.edit_message_text(
            "❌ Вы не состоите ни в одной семье.",
            reply_markup=get_home_button(),
        )
        ScanData.from_context(context).clear_from_context(context)
        return ConversationHandler.END

    if len(families) == 1:
        scan_data = ScanData.from_context(context)
        scan_data.family_id = families[0].id
        scan_data.family_name = families[0].name
        scan_data.save_to_context(context)
        return await _show_category_selection(query, context, families[0].id)

    buttons = [
        [InlineKeyboardButton(
            f"👨‍👩‍👧‍👦 {safe_html(fam.name)}",
            callback_data=f"{CallbackPattern.SELECT_FAMILY_PREFIX}{fam.id}",
        )]
        for fam in families
    ]
    buttons.append([InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)])

    await query.edit_message_text(
        "👨‍👩‍👧‍👦 Выберите семью для записи расхода:",
        parse_mode=HTML_PARSE_MODE,
        reply_markup=InlineKeyboardMarkup(buttons),
    )
    return ConversationState.SELECT_FAMILY


async def scan_select_family(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    family_id = extract_id_from_callback(query.data)
    if not family_id:
        return ConversationHandler.END

    async def get_family(session):
        return await crud.get_family_by_id(session, family_id)

    family = await handle_db_operation(get_family, "Error fetching family")
    if not family:
        await query.edit_message_text("❌ Семья не найдена.", reply_markup=get_home_button())
        ScanData.from_context(context).clear_from_context(context)
        return ConversationHandler.END

    scan_data = ScanData.from_context(context)
    scan_data.family_id = family.id
    scan_data.family_name = family.name
    scan_data.save_to_context(context)

    return await _show_category_selection(query, context, family.id)


async def _show_category_selection(query, context, family_id: int) -> int:
    scan_data = ScanData.from_context(context)

    async def get_categories(session):
        cats = await crud.get_family_categories(
            session, family_id, category_type=CategoryTypeEnum.EXPENSE,
        )
        matched = None
        if scan_data.category_suggestion:
            from bot.utils.ai_extractor import match_category
            matched = await match_category(session, family_id, scan_data.category_suggestion)
        return cats, matched

    result = await handle_db_operation(get_categories, "Error fetching categories")
    if not result:
        await query.edit_message_text("❌ Категории не найдены.", reply_markup=get_home_button())
        scan_data.clear_from_context(context)
        return ConversationHandler.END

    categories, matched_cat = result

    if matched_cat:
        scan_data.category_id = matched_cat.id
        scan_data.category_name = matched_cat.name
        scan_data.save_to_context(context)

    buttons = []
    for cat in categories:
        label = f"{cat.icon} {cat.name}"
        if matched_cat and cat.id == matched_cat.id:
            label = f"➡️ {cat.icon} {cat.name} (рекомендация)"
        buttons.append([InlineKeyboardButton(
            label,
            callback_data=f"{CallbackPattern.SELECT_CATEGORY_PREFIX}{cat.id}",
        )])
    buttons.append([InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)])

    await query.edit_message_text(
        "🏷️ Выберите категорию:",
        parse_mode=HTML_PARSE_MODE,
        reply_markup=InlineKeyboardMarkup(buttons),
    )
    return ConversationState.SELECT_CATEGORY


async def scan_select_category(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    category_id = extract_id_from_callback(query.data)
    if not category_id:
        return ConversationHandler.END

    user_id = await get_user_id(update, context)
    if not user_id:
        return ConversationHandler.END

    scan_data = ScanData.from_context(context)

    async def save_expense(session):
        user = await crud.get_user_by_telegram_id(session, user_id)
        if not user:
            return None, None, None

        category = await crud.get_category_by_id(session, category_id)
        if not category:
            return None, None, None

        expense = await crud.create_expense(
            session,
            user_id=user.id,
            family_id=scan_data.family_id,
            category_id=category_id,
            amount=scan_data.amount,
            description=scan_data.description,
            receipt_photo_id=scan_data.photo_file_id,
        )

        family_members = await crud.get_family_members(session, scan_data.family_id)
        return expense, category, family_members

    result = await handle_db_operation(save_expense, "Error saving expense")
    if not result or not result[0]:
        await query.edit_message_text(
            "❌ Ошибка при сохранении расхода.",
            reply_markup=get_home_button(),
        )
        scan_data.clear_from_context(context)
        return ConversationHandler.END

    expense, category, family_members = result

    await notify_expense_to_family(context.bot, expense, family_members)

    description_line = ""
    if scan_data.description:
        description_line = f"📝 Описание: {safe_html(scan_data.description)}\n"

    text = MSG_SCAN_SAVED.format(
        amount=format_amount(scan_data.amount),
        category=f"{category.icon} {safe_html(category.name)}",
        description_line=description_line,
        family=safe_html(scan_data.family_name or ""),
    )

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📸 Сканировать ещё", callback_data=CallbackPattern.SCAN_START)],
        [InlineKeyboardButton("🏠 Главное меню", callback_data="start")],
    ])

    await query.edit_message_text(
        text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard,
    )

    scan_data.clear_from_context(context)
    return ConversationHandler.END


async def scan_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        await query.edit_message_text(
            "❌ Сканирование отменено.", reply_markup=get_home_button(),
        )

    ScanData.from_context(context).clear_from_context(context)
    return ConversationHandler.END


# ============================================================================
# HANDLER REGISTRATION
# ============================================================================

scan_receipt_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(scan_start, pattern=f"^{CallbackPattern.SCAN_START}$"),
        CommandHandler("scan", scan_start),
    ],
    states={
        ConversationState.WAITING_PHOTO: [
            MessageHandler(filters.PHOTO, scan_receive_photo),
            CallbackQueryHandler(scan_cancel, pattern=f"^{CallbackPattern.CANCEL}$"),
        ],
        ConversationState.CONFIRM_RESULT: [
            CallbackQueryHandler(scan_confirm, pattern=f"^{CallbackPattern.CONFIRM_AMOUNT}$"),
            CallbackQueryHandler(scan_cancel, pattern=f"^{CallbackPattern.CANCEL}$"),
        ],
        ConversationState.SELECT_FAMILY: [
            CallbackQueryHandler(scan_select_family, pattern=f"^{CallbackPattern.SELECT_FAMILY_PREFIX}\\d+$"),
            CallbackQueryHandler(scan_cancel, pattern=f"^{CallbackPattern.CANCEL}$"),
        ],
        ConversationState.SELECT_CATEGORY: [
            CallbackQueryHandler(scan_select_category, pattern=f"^{CallbackPattern.SELECT_CATEGORY_PREFIX}\\d+$"),
            CallbackQueryHandler(scan_cancel, pattern=f"^{CallbackPattern.CANCEL}$"),
        ],
    },
    fallbacks=[
        CallbackQueryHandler(scan_cancel, pattern=f"^{CallbackPattern.CANCEL}$"),
        CallbackQueryHandler(end_conversation_silently, pattern="^nav_back$"),
        CallbackQueryHandler(end_conversation_silently, pattern=MAIN_NAV_PATTERN),
        CommandHandler("start", scan_cancel),
    ],
    per_message=False,
)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/test_screenshot.py::test_scan_data_defaults -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add bot/handlers/screenshot.py tests/test_screenshot.py
git commit -m "feat: add screenshot scanning ConversationHandler"
```

---

## Task 7: Add Navigation State and Route

**Files:**
- Modify: `bot/utils/navigation.py:123-134`
- Modify: `bot/handlers/navigation.py:20-32`

- [ ] **Step 1: Add STATE_SCAN_RECEIPT to navigation constants**

In `bot/utils/navigation.py`, append after `STATE_HELP = "help"` (line 134):

```python
STATE_SCAN_RECEIPT = "scan_receipt"
```

- [ ] **Step 2: Add scan_receipt route to NAVIGATION_ROUTES**

In `bot/handlers/navigation.py`, add to the `NAVIGATION_ROUTES` dict (after line 31):

```python
    "scan_receipt": ("bot.handlers.screenshot", "scan_start"),
```

- [ ] **Step 3: Verify imports work**

Run: `python3 -c "from bot.utils.navigation import STATE_SCAN_RECEIPT; print(STATE_SCAN_RECEIPT)"`
Expected: `scan_receipt`

- [ ] **Step 4: Commit**

```bash
git add bot/utils/navigation.py bot/handlers/navigation.py
git commit -m "feat: add scan_receipt navigation state and route"
```

---

## Task 8: Register Screenshot Handler in Bot

**Files:**
- Modify: `bot/__init__.py:142-188`

- [ ] **Step 1: Add screenshot handler import**

In `bot/__init__.py`, after the payment import block (after line 147), add:

```python
        from bot.handlers.screenshot import scan_receipt_handler
```

- [ ] **Step 2: Register the handler**

In the conversation handlers block (after line 188, after `family_rename_handler,`), add `scan_receipt_handler`:

```python
            scan_receipt_handler,
```

- [ ] **Step 3: Verify bot starts**

Run: `python3 -c "from bot import FamilyFinanceBot; print('import OK')"`
Expected: `import OK`

- [ ] **Step 4: Commit**

```bash
git add bot/__init__.py
git commit -m "feat: register screenshot scanning handler in bot"
```

---

## Task 9: Add Scan Button to Start Menu

**Files:**
- Modify: `bot/handlers/start.py`

- [ ] **Step 1: Find the start menu keyboard**

The start menu shows buttons for main actions. Look for the keyboard definition in `start.py` (the function that builds the main menu inline keyboard).

- [ ] **Step 2: Add scan receipt button**

Add a new button row to the main menu keyboard, after the existing expense/income buttons:

```python
InlineKeyboardButton("📸 Сканировать чек", callback_data="scan_receipt"),
```

Place it alongside or below the existing "add expense" / "add income" buttons. The exact location depends on the current layout — add it as a standalone row or pair it with another action.

- [ ] **Step 3: Verify the button appears**

Run: `python3 -c "from bot.handlers.start import start_callback; print('OK')"`
Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add bot/handlers/start.py
git commit -m "feat: add scan receipt button to start menu"
```

---

## Task 10: Run Full Test Suite

**Files:** None new

- [ ] **Step 1: Run all tests**

```bash
python3 -m pytest tests/ -v
```

Expected: All tests pass. Fix any failures.

- [ ] **Step 2: Run linter**

```bash
make lint
```

Fix any lint errors.

- [ ] **Step 3: Run formatter**

```bash
make format
```

- [ ] **Step 4: Final commit if any fixes were needed**

```bash
git add -A
git commit -m "style: run formatter after screenshot scanning integration"
```

---

## Task 11: Manual Smoke Test

- [ ] **Step 1: Ensure ANTHROPIC_API_KEY is in `.env`**

Add to `.env`:
```
ANTHROPIC_API_KEY=sk-ant-...your-key...
```

- [ ] **Step 2: Start the bot locally**

```bash
DEBUG=True LOG_LEVEL=DEBUG python3 main.py
```

- [ ] **Step 3: Test as non-premium user**

1. Open the bot in Telegram
2. Press "📸 Сканировать чек" on the main menu
3. Should see the premium upgrade prompt (blocked for free users)

- [ ] **Step 4: Grant premium via admin bot and test scanning**

1. Grant premium to test user via admin bot
2. Press "📸 Сканировать чек" again
3. Send a photo of a receipt
4. Verify the extracted data is shown (amount, description, category suggestion)
5. Press "✅ Подтвердить"
6. Select family (if multiple) and category
7. Verify the expense is saved

- [ ] **Step 5: Test daily limit**

1. Scan 10 receipts (or set `SCAN_DAILY_LIMIT = 2` temporarily for faster testing)
2. Verify the daily limit message appears after the limit is reached

- [ ] **Step 6: Final commit**

```bash
git add -A
git commit -m "feat: Phase 3 (Screenshot Scanning) complete"
```
