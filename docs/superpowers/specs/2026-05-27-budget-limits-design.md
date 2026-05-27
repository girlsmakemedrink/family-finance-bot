# Budget Limits Design

## Overview

Users can set monthly spending limits per category within a family. When cumulative spending crosses 80% or 100% of the limit, all family members receive a push notification.

## Data Model

### BudgetLimit

| Column | Type | Notes |
|--------|------|-------|
| id | Integer PK | Auto-increment |
| family_id | FK → families | CASCADE on delete |
| category_id | FK → categories | RESTRICT on delete |
| monthly_limit | Numeric(12,2) | Must be > 0 |
| created_by_user_id | FK → users | CASCADE on delete |
| is_active | Boolean | Default True |
| notify_at_80 | Boolean | Default True |
| notify_at_100 | Boolean | Default True |
| created_at | DateTime | Default utcnow |

**Unique constraint:** (family_id, category_id) — one limit per category per family.

### BudgetNotification

Prevents duplicate notifications for the same threshold in the same month.

| Column | Type | Notes |
|--------|------|-------|
| id | Integer PK | Auto-increment |
| budget_limit_id | FK → budget_limits | CASCADE on delete |
| user_id | FK → users | CASCADE on delete — the user who was notified |
| year_month | String(7) | Format "2026-05" |
| threshold_pct | Integer | 80 or 100 |
| spent_amount | Numeric(12,2) | Amount at time of notification |
| created_at | DateTime | Default utcnow |

**Unique constraint:** (budget_limit_id, user_id, year_month, threshold_pct) — one notification per user per threshold per month.

## Budget Check Flow

After every expense is saved:
1. Look up active budget limits for the expense's (family_id, category_id)
2. Sum all expenses this month for that (family_id, category_id)
3. For each active limit, check if 80% or 100% threshold is now crossed
4. For each crossed threshold, check if notification already sent for this month + threshold + user
5. If not sent, send notification to all family members and record it

### Hook Points

There are 4 places expenses are created:
1. `expenses.py` → `create_expense_and_load_related_data()` — button-based
2. `text_expense.py` → `_save_and_reply()` — text input
3. `screenshot.py` — receipt scanning
4. `inline_expense.py` — inline mode

A single utility function `check_budget_after_expense(bot, session, family_id, category_id)` is called from each handler after expense creation. The function handles all logic: lookup, sum, threshold check, dedup, notification send.

## User Interface

### Accessing Budget Limits

- "More..." menu → new "📊 Лимиты" button
- `/budgets` command
- Navigation state: `STATE_BUDGETS`

### List Screen

Shows all active budget limits for the family with progress bars:

```
📊 Лимиты расходов
Семья «Мои финансы»

🛒 Продукты: 8,000 / 10,000 ₽ (80%)
▓▓▓▓▓▓▓▓▓▓▓▓░░░

🚗 Транспорт: 2,500 / 5,000 ₽ (50%)
▓▓▓▓▓▓▓░░░░░░░░

[➕ Новый лимит]  [🏠 Главное меню]
```

### Create Flow (ConversationHandler)

1. Select family (if user has multiple)
2. Select expense category (show only categories without existing limits)
3. Enter monthly limit amount
4. Confirmation: "✅ Лимит 10,000 ₽ на «Продукты» установлен"

### Detail Screen

Tapping a limit shows:
- Category name and icon
- Current month spending vs limit with progress bar
- Who set the limit
- Edit / Delete buttons

### Notifications

- **80%:** "⚠️ <b>Лимит почти исчерпан</b>\n\n🛒 Продукты: 8,000 / 10,000 ₽ (80%)\nОсталось: 2,000 ₽"
- **100%:** "🚫 <b>Лимит превышен!</b>\n\n🛒 Продукты: 10,500 / 10,000 ₽ (105%)\nПревышение: 500 ₽"

Notifications are sent to all family members, not just the limit creator.

## Constants (in constants.py)

```python
MAX_BUDGET_LIMITS_PER_FAMILY = 20

MSG_BUDGETS_TITLE = "📊 <b>Лимиты расходов</b>"
MSG_BUDGETS_EMPTY = "Лимитов пока нет.\nУстанови лимит, чтобы контролировать расходы! 📊"
MSG_BUDGETS_NO_FAMILY = "Для лимитов нужна семья. Создай или присоединись к семье."
MSG_BUDGET_CREATED = "✅ Лимит {limit} на «{category}» установлен!"
MSG_BUDGET_DELETED = "🗑 Лимит на «{category}» удалён."
MSG_BUDGET_CONFIRM_DELETE = "Удалить лимит на «{category}»?"
MSG_BUDGET_SELECT_FAMILY = "Выбери семью для лимитов:"
MSG_BUDGET_SELECT_CATEGORY = "Выбери категорию расходов:"
MSG_BUDGET_ENTER_AMOUNT = "Введи месячный лимит для «{category}»:"
MSG_BUDGET_NO_CATEGORIES = "Нет доступных категорий для лимита."
MSG_BUDGET_LIMIT_REACHED = "Максимум {limit} лимитов на семью."
MSG_BUDGET_ALREADY_EXISTS = "Лимит на «{category}» уже существует. Можно изменить его."
MSG_BUDGET_80_NOTIFICATION = (
    "⚠️ <b>Лимит почти исчерпан</b>\n\n"
    "{icon} {category}: {spent} / {limit} ({pct}%)\n"
    "Осталось: {remaining}"
)
MSG_BUDGET_100_NOTIFICATION = (
    "🚫 <b>Лимит превышен!</b>\n\n"
    "{icon} {category}: {spent} / {limit} ({pct}%)\n"
    "Превышение: {overspent}"
)
```

## File Structure

- `bot/database/models.py` — BudgetLimit, BudgetNotification models
- `bot/database/crud.py` — CRUD functions for budget limits
- `bot/handlers/budgets.py` — handler module (list, create, detail, delete, edit)
- `bot/utils/budget_checker.py` — `check_budget_after_expense()` utility
- `bot/utils/navigation.py` — STATE_BUDGETS constant
- `bot/handlers/navigation.py` — route entry
- `bot/utils/keyboards.py` — add to More menu
- `bot/__init__.py` — register handlers
- `alembic/versions/` — migration for new tables
- `tests/test_budget_limits.py` — tests

## Analytics Events

- `EVENT_BUDGET_CREATED = "budget_created"`
- `EVENT_BUDGET_80_TRIGGERED = "budget_80_triggered"`
- `EVENT_BUDGET_100_TRIGGERED = "budget_100_triggered"`

## Testing Plan

1. CRUD: create/read/update/delete budget limits
2. Budget checker: threshold detection, notification dedup
3. Notification text formatting
4. Handler: create flow, list, detail, delete
5. Integration: expense creation triggers budget check
