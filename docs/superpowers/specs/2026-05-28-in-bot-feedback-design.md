# In-Bot Feedback System — Design Spec

## Overview

Add thumbs-up/down feedback buttons after key milestone actions in the bot. Negative feedback prompts for a complaint category and optional free-text comment. An admin `/feedback` command provides aggregated analytics.

## Goals

- Continuous UX signal from real users without being intrusive
- Actionable complaint categories to prioritize improvements
- Optional free-text comments for deeper insight
- Admin visibility into feedback trends

## Non-Goals

- NPS micro-survey (deferred to later when user base grows)
- Per-action feedback on every transaction (too noisy)
- In-app feedback dashboard (admin bot command is sufficient)

---

## Data Model

### `Feedback` table

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | Integer PK | no | autoincrement |
| `user_id` | FK → users.id (CASCADE) | no | who gave feedback |
| `trigger_type` | String(50) | no | milestone identifier |
| `trigger_entity_id` | Integer | yes | ID of related entity (expense, goal, etc.) |
| `is_positive` | Boolean | no | true = 👍, false = 👎 |
| `complaint_category` | String(50) | yes | set when 👎 + category selected |
| `comment` | Text | yes | free-text from user |
| `created_at` | DateTime | no | default utcnow |

**Indexes:**
- `(user_id, trigger_type)` — admin queries
- `(created_at)` — recency queries

**Unique constraint:** `(user_id, trigger_type, trigger_entity_id)` — prevents double-voting on the same milestone event. For milestones without a specific entity (e.g. `10th_expense`, `first_scan`, `budget_alert`), `trigger_entity_id` is set to `0` (not NULL) so the unique constraint works correctly across both SQLite and PostgreSQL.

---

## Milestone Triggers

| Trigger type | When | Injection point |
|--------------|------|-----------------|
| `10th_expense` | User records their 10th expense | `text_expense.py`, `expenses.py` — check expense count after save |
| `goal_completed` | Savings goal reaches 100% | `goals.py` — goal completion celebration message |
| `budget_alert` | First budget 80%/100% alert for user | `budget_checker.py` — after sending notification |
| `first_scan` | First successful receipt scan (at scan summary) | `screenshot.py` — after scan completion summary |

**Milestone detection helper:** `should_show_feedback(session, user_id, trigger_type, entity_id=None) -> bool`
- Checks if user already submitted feedback for this (trigger_type, entity_id) combination
- For `10th_expense`: queries expense count for user, returns True only at exactly 10
- For `first_scan`: queries if user has exactly 1 scan event in analytics
- For `budget_alert`: queries if no prior `budget_alert` feedback exists for this user
- For `goal_completed`: always shows (unique per goal via entity_id)

---

## User Flow

### 👍 Flow (positive)
1. Milestone action completes → confirmation message includes extra row of buttons: `👍` | `👎`
2. User taps 👍
3. `Feedback(is_positive=True)` saved, analytics event tracked
4. Message edits to: "Спасибо! 😊 Что мы могли бы улучшить, добавить или изменить?"
   - Buttons: `✏️ Написать` | `Нет, спасибо`
5a. If "Нет, спасибо" → message edits to "Спасибо! 😊"
5b. If "Написать" → bot sends new message: "Напиши, что можно улучшить, добавить или изменить:"
6. User types free-text comment → saved to `Feedback.comment`
7. Bot replies: "Спасибо! Мы обязательно это рассмотрим. 🙏"

### 👎 Flow (negative)
1. User taps 👎
2. Message edits to show complaint category buttons:
   - 🐌 Медленно
   - 😕 Непонятно
   - ❌ Ошибка
   - 💬 Другое
3. User picks a category
4. Message edits to: "Спасибо за отзыв! Хочешь написать подробнее?"
   - Buttons: `✏️ Написать` | `Нет, спасибо`
5a. If "Нет, спасибо" → message edits to "Спасибо за отзыв! Мы учтём это."
5b. If "Написать" → bot sends new message: "Напиши, что можно улучшить, добавить или изменить:"
6. User types free-text comment → saved to `Feedback.comment`
7. Bot replies: "Спасибо! Мы обязательно это рассмотрим. 🙏"

### Comment collection

The "Написать" flow uses a lightweight approach:
- Set `context.user_data['awaiting_feedback_comment'] = feedback_id` after user taps "Написать"
- A `MessageHandler` (registered before `text_expense_handler`) checks for this flag
- When the user's next text message arrives and the flag is set, save it as the comment, clear the flag
- If the user doesn't type anything and does something else, the flag is cleared on next action

---

## Callback Data Patterns

- `feedback_pos_{trigger_type}_{entity_id}` — positive feedback (entity_id=0 if none)
- `feedback_neg_{trigger_type}_{entity_id}` — negative feedback
- `feedback_cat_{category}_{feedback_id}` — complaint category selection
- `feedback_comment_{feedback_id}` — user wants to write a comment
- `feedback_done_{feedback_id}` — user declines to comment

---

## Complaint Categories

| Key | Russian label | Meaning |
|-----|--------------|---------|
| `slow` | 🐌 Медленно | Bot is slow or unresponsive |
| `confusing` | 😕 Непонятно | UI/flow is confusing |
| `wrong` | ❌ Ошибка | Wrong result/categorization |
| `other` | 💬 Другое | Other issue |

---

## Keyboard Builder

`build_feedback_keyboard(trigger_type: str, entity_id: int = 0) -> InlineKeyboardMarkup`

Returns a single row with two buttons:
```
[👍] [👎]
```

This keyboard is appended as an additional row to whatever keyboard the confirmation message already has (if any), or added standalone.

---

## Constants (bot/utils/constants.py)

```python
# Feedback
MSG_FEEDBACK_THANKS_POSITIVE = "Спасибо! 😊"
MSG_FEEDBACK_SELECT_COMPLAINT = "Что именно не понравилось?"
MSG_FEEDBACK_WANT_COMMENT = "Спасибо за отзыв! Хочешь написать подробнее?"
MSG_FEEDBACK_ASK_COMMENT = "Напиши, что можно улучшить, добавить или изменить:"
MSG_FEEDBACK_THANKS_NEGATIVE = "Спасибо за отзыв! Мы учтём это."
MSG_FEEDBACK_COMMENT_SAVED = "Спасибо! Мы обязательно это рассмотрим. 🙏"
MSG_FEEDBACK_WRITE_BUTTON = "✏️ Написать"
MSG_FEEDBACK_NO_THANKS = "Нет, спасибо"
```

---

## Analytics Events

| Constant | Value | Metadata |
|----------|-------|----------|
| `EVENT_FEEDBACK_POSITIVE` | `"feedback_positive"` | `{"trigger": trigger_type}` |
| `EVENT_FEEDBACK_NEGATIVE` | `"feedback_negative"` | `{"trigger": trigger_type, "category": complaint_category}` |

---

## File Structure

| File | Purpose |
|------|---------|
| `bot/database/models.py` | Add `Feedback` model |
| `bot/database/crud.py` | Add `create_feedback`, `get_feedback_by_user_trigger`, `get_feedback_stats`, `update_feedback_comment` |
| `bot/utils/feedback.py` | `should_show_feedback()`, `build_feedback_keyboard()` |
| `bot/utils/constants.py` | Feedback messages and complaint categories |
| `bot/utils/analytics.py` | Two new event constants |
| `bot/handlers/feedback.py` | Callback handlers for feedback buttons + comment `MessageHandler` |
| `bot/__init__.py` | Register feedback handlers |
| `bot/handlers/text_expense.py` | Inject feedback at 10th expense |
| `bot/handlers/expenses.py` | Inject feedback at 10th expense (button flow) |
| `bot/handlers/goals.py` | Inject feedback at goal completion |
| `bot/utils/budget_checker.py` | Inject feedback at first budget alert |
| `bot/handlers/screenshot.py` | Inject feedback at first scan completion |
| `admin_bot.py` | Add `/feedback` command |
| `alembic/versions/` | Migration for `feedback` table |

---

## Admin Bot `/feedback` Command

Output format:
```
📊 Feedback Report

📅 Last 7 days:
  👍 12 | 👎 4 (75% positive)

📅 Last 30 days:
  👍 45 | 👎 15 (75% positive)

😕 Top complaints (30d):
  🐌 Медленно: 5
  😕 Непонятно: 4
  ❌ Ошибка: 3
  💬 Другое: 3

💬 Recent comments:
  • [2026-05-28] User 123: "Категория не та подставляется"
  • [2026-05-27] User 456: "Хотелось бы экспорт в Excel"
  ...
```

---

## Handler Registration Order

In `bot/__init__.py`, feedback handlers are registered:
1. Feedback callback handlers — after existing callback handlers, before `text_expense_handler`
2. Feedback comment `MessageHandler` — immediately before `text_expense_handler` (so it catches text when `awaiting_feedback_comment` is set, otherwise falls through)

---

## Testing Plan

- Unit tests for `should_show_feedback()` logic
- Unit tests for `build_feedback_keyboard()` 
- Unit tests for CRUD: create, get, update comment, stats
- Integration tests for callback handlers: positive flow, negative flow, complaint selection, comment flow
- Test double-voting prevention (unique constraint)
- Test that feedback buttons only appear at correct milestones
- Admin `/feedback` command output test
