# Family Finance Bot v3.0 — Improvement Plan

## Overview

Four-phase improvement plan for the Family Finance Bot: bug fixes, premium monetization system, AI-powered screenshot scanning, and SMS/notification parsing. Goal: transform from a side project into a real product with revenue.

## Phase 1: Bug Fixes & Stability

### Critical

**BUG-1: Missing `validate_emoji` / `get_all_common_emojis` — crash on category creation during expense flow**
- File: `bot/handlers/expenses.py`, lines 979-980 and 1026-1027
- `create_category_name_received` imports `Emoji.get_all_common_emojis()` and `validate_emoji` from `bot.handlers.categories` — neither exists
- Fix: implement `validate_emoji(text) -> bool` (checks if string contains at least one emoji) and add `get_all_common_emojis()` class method to the `Emoji` class (or equivalent) in `categories.py`, returning a list of common emoji strings for the keyboard

### High

**BUG-2: Session leak in `family_settings.py`**
- File: `bot/handlers/family_settings.py`, lines 167-170
- `get_first_db_session()` returns the session mid-generator, breaking the `get_session()` protocol — session never commits/closes
- Fix: remove `get_first_db_session()` entirely. Refactor all 3 call sites (lines 307, 456, 503) to use `async for session in get_db():` with the operation inside the loop body

**BUG-3: `expense_notifications_enabled` never persists**
- File: `bot/database/crud.py`, lines 148-151
- `update_user_settings` has an `allowed_fields` set that's missing `expense_notifications_enabled`
- Fix: add `'expense_notifications_enabled'` to the `allowed_fields` set

**BUG-4: No HTML escaping of user-supplied strings**
- Files: all handler files (expenses.py, incomes.py, family.py, categories.py, statistics.py, etc.)
- User-supplied strings (family names, category names, descriptions, user names) are interpolated directly into HTML messages without `html.escape()`
- Fix: audit all f-strings that use `HTML_PARSE_MODE` and wrap user-supplied variables with `html.escape()`. Create a helper `safe_html(text: str) -> str` in `bot/utils/helpers.py` that wraps `html.escape()` for convenience

**BUG-5: UTC vs local time mismatch**
- Files: `bot/database/crud.py` line 2108 (`calculate_date_range`), `bot/scheduler.py` line 121
- Models store `datetime.utcnow()` (UTC) but date range calculations and scheduler use `datetime.now()` (local time)
- Fix: change `datetime.now()` to `datetime.utcnow()` in `calculate_date_range` and in the scheduler's `check_and_send_monthly_summaries`. Add a comment explaining the UTC convention

### Medium

**BUG-6: Double commits throughout handlers**
- Files: `bot/handlers/expenses.py` line 432, `incomes.py` line 549, `categories.py` line 739, `bot/database/database.py` line 176
- Operations explicitly call `session.commit()` inside `async for session in get_db()` blocks, but `get_session()` also commits on successful exit
- Fix: remove explicit `session.commit()` calls inside `get_db()` blocks — let the generator handle it

**BUG-7: `split_text_by_lines` can produce chunks exceeding `max_length`**
- File: `bot/utils/helpers.py`, lines 47-63
- A single line longer than `max_length` is placed into a chunk as-is, exceeding the limit
- Fix: after setting `current_part = line + '\n'`, if `len(current_part) > max_length`, split the line itself into `max_length`-sized chunks

**BUG-8: Rate limiter crashes on callback queries**
- File: `bot/utils/rate_limiter.py`, lines 108-123
- `update.effective_user` can be None (AttributeError), and `update.message.reply_text` is None for callbacks
- Fix: add None check for `effective_user`, use `update.effective_message.reply_text` instead of `update.message.reply_text`

**BUG-9: Duplicate category names allowed vs defaults**
- File: `bot/database/crud.py`, lines 1043-1046
- `category_name_exists` only checks custom categories (by `family_id`), not defaults (`family_id=None`)
- Fix: add an OR condition to also check default categories: `or_(Category.family_id == family_id, Category.family_id.is_(None))`

**BUG-10: `Decimal->float->Decimal` precision loss in expense/income creation**
- Files: `bot/handlers/expenses.py` line 429, `bot/handlers/incomes.py` line 548
- Amount is converted `float(expense_data.amount)` before passing to CRUD, violating the Decimal-end-to-end convention
- Fix: pass `expense_data.amount` directly (it's already a Decimal), or use `Decimal(str(expense_data.amount))`

**BUG-11: `_join_family_in_db` ad-hoc attribute on ORM model**
- File: `bot/handlers/family.py`, line 240
- `family._already_member = True` sets a non-mapped attribute
- Fix: return a tuple `(family, is_already_member: bool)` instead

**BUG-12: Scheduler partial commits in family loop**
- File: `bot/scheduler.py`, lines 206-207
- Commits per-family inside a single session can leave inconsistent state
- Fix: accumulate all `last_monthly_summary_sent` updates and commit once after the user's family loop completes

### Low

**BUG-13: Admin bot wildcard characters in search**
- File: `admin_bot.py`, line 627
- User input `%` and `_` are interpreted as SQL wildcards in `ilike`
- Fix: escape `%` and `_` in the search query before passing to `ilike`

**BUG-14: `notify_income_to_family` called with `None` session**
- File: `bot/handlers/incomes.py`, line 568
- Fix: remove the `session` parameter from the function signature since it's unused

**BUG-15: Double commit in `create_default_categories`**
- File: `bot/database/database.py`, line 176
- Fix: remove explicit `session.commit()` — let the generator handle it

## Phase 2: Premium System

### Data Model

New fields on `User` model:
```python
is_premium: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
premium_activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
```

New Alembic migration to add these columns.

### Free Tier Limits

| Resource | Free | Premium |
|----------|------|---------|
| Families | 1 | Unlimited |
| Transactions/month | 50 | Unlimited |
| Stats history | Current month | All time |
| Custom categories | 5 | Unlimited |
| HTML/PDF export | No | Yes |
| Screenshot scanning | No | Yes |
| SMS parsing | No | Yes |

### Transaction Counting

New CRUD function `get_monthly_transaction_count(session, user_id) -> int` that counts expenses + incomes created by the user in the current calendar month (UTC). Called before creating any expense/income. If count >= 50 and user is not premium, show upgrade prompt instead of proceeding.

### Premium Gate

New decorator in `bot/utils/decorators.py`:
```python
def premium_required(func):
    """Decorator to restrict handler to premium users only."""
```

Shows a message with upgrade button when non-premium user tries to access gated features.

### Payment via Telegram Stars

Use python-telegram-bot's built-in payment support:
- New handler: `bot/handlers/payment.py`
- `PreCheckoutQueryHandler` and `MessageHandler(filters.SUCCESSFUL_PAYMENT)` for payment flow
- Telegram Stars is native to Telegram — no external payment provider needed
- Single product: "Premium Unlock" — one-time payment
- On successful payment: set `user.is_premium = True`, `user.premium_activated_at = datetime.utcnow()`
- Admin bot: add commands to grant/revoke premium for testing and support

### Premium Upgrade Prompts

When a user hits a free tier limit, show a message like:
```
You've reached the free tier limit of 50 transactions/month.

Unlock Premium for [price] Stars:
- Unlimited transactions
- Unlimited families
- AI screenshot scanning
- Full stats history
- And more!

[Upgrade to Premium]
```

Button triggers the Telegram Stars payment flow.

### Limit Check Integration Points

- `add_expense_handler` — check transaction count before proceeding
- `add_income_handler` — same
- `create_family_handler` — check family count before proceeding
- `add_category_handler` — check custom category count before proceeding
- `stats_handler` — restrict date range for free users
- `screenshot_handler` (Phase 3) — `@premium_required`
- `sms_handler` (Phase 4) — `@premium_required`

## Phase 3: Screenshot Scanning

### User Flow

1. User sends a photo to the bot (or uses `/scan` command then sends photo)
2. Bot checks premium status
3. Bot sends image to Claude API with a structured extraction prompt
4. Claude returns structured JSON: `{amount, currency, date, merchant, description, category_suggestion}`
5. Bot presents extracted data with inline keyboard for confirmation:
   ```
   Extracted from screenshot:
   Amount: 1,500.00 rub
   Date: 2026-05-25
   Description: Pyaterochka
   Category: Produkty (suggested)

   [Confirm] [Edit Amount] [Edit Category] [Cancel]
   ```
6. User confirms or edits -> expense/income created via normal flow

### AI Extractor Module

New file: `bot/utils/ai_extractor.py`

```python
@dataclass
class ExtractedTransaction:
    amount: Optional[Decimal]
    currency: Optional[str]
    date: Optional[datetime]
    merchant: Optional[str]
    description: Optional[str]
    category_suggestion: Optional[str]
    transaction_type: str  # "expense" or "income"
    confidence: float  # 0.0-1.0

async def extract_from_image(image_bytes: bytes) -> ExtractedTransaction:
    """Send image to Claude API vision and extract transaction data."""

async def extract_from_text(text: str) -> ExtractedTransaction:
    """Send text (SMS/notification) to Claude API and extract transaction data."""
```

Claude API call uses:
- Model: `claude-sonnet-4-6` (good balance of cost/quality for structured extraction)
- System prompt: structured instructions to extract financial transaction data from Russian banking screenshots
- Response format: JSON with the ExtractedTransaction fields
- Max tokens: 500 (extractions are short)

### Category Matching

After extraction, fuzzy-match `merchant`/`description` against user's existing categories:
- Exact match on category name → use that category
- Keyword matching (e.g., "Pyaterochka" → "Produkty" category)
- Fall back to "Prochee" if no match
- User can override in the confirmation step

### Rate Limiting

- 10 scans per day per premium user (in-memory counter, resets daily)
- Track total API costs in logs for monitoring

### Configuration

New env var: `ANTHROPIC_API_KEY` — required only if screenshot scanning is enabled. Add to `config/settings.py` as optional.

### Handler

New file: `bot/handlers/screenshot.py`
- ConversationHandler with states: WAITING_PHOTO, CONFIRM_EXTRACTION, EDIT_AMOUNT, EDIT_CATEGORY, SELECT_FAMILY
- Registered after other conversation handlers in `bot/__init__.py`
- Back button routes through `nav_back` as per convention

## Phase 4: SMS/Notification Parsing

### User Flow

1. User forwards an SMS or types/pastes notification text
2. Bot detects bank notification patterns (or user explicitly uses `/parse` command)
3. Bot checks premium status
4. Text sent to Claude API (text-only, cheaper than vision)
5. Same confirmation/edit/save flow as screenshot scanning

### Bank Pattern Detection

New file: `bot/utils/bank_patterns.py`

Regex patterns for common Russian bank SMS formats:
- Tinkoff: `"Pokupka {amount}r. {merchant} Balans: {balance}r"`
- Sberbank: `"SBERBANK: oplata {amount} RUB {merchant} VISA{last4}"`
- Alfa-Bank: `"Oplata {amount} RUB, {merchant}, karta *{last4}"`
- VTB: various formats
- Raiffeisen: various formats

`detect_bank_sms(text: str) -> Optional[str]` — returns bank name if pattern matches, None otherwise.

For recognized patterns, do regex extraction first (faster, free), then validate with Claude API if confidence is low. For unrecognized patterns, send to Claude API directly.

### Integration with Screenshot Handler

Reuse `ai_extractor.extract_from_text()` — same function, just text input instead of image. Same confirmation UI. This means Phase 4 is a relatively thin layer on top of Phase 3's infrastructure.

### Handler

Extend `bot/handlers/screenshot.py` to also handle text messages (forwarded SMS). The ConversationHandler detects whether the user sent a photo (→ vision extraction) or text (→ text extraction) and routes accordingly.

## Dependencies

- Phase 1: no new dependencies
- Phase 2: no new dependencies (Telegram Stars is built into python-telegram-bot)
- Phase 3: `anthropic` Python SDK (add to requirements.txt)
- Phase 4: no new dependencies beyond Phase 3

## Migration Plan

1. Phase 1 ships on current branch as a stability release (v2.7 or v3.0-rc1)
2. Phase 2 requires an Alembic migration for `is_premium` / `premium_activated_at` columns
3. Phase 3 requires `ANTHROPIC_API_KEY` env var (optional — bot works without it, just disables scanning)
4. Phase 4 no additional migration needed

## Testing Strategy

- Phase 1: fix the `assert True` test, add regression tests for each fixed bug
- Phase 2: test premium gate decorator, transaction counting, payment flow mocking
- Phase 3: test AI extractor with mocked Claude API responses, test category matching, test confirmation flow
- Phase 4: test bank pattern detection regexes, test text extraction flow
