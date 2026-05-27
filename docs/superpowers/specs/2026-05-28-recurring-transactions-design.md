# Recurring Transactions Design Spec

## Goal

Add recurring transactions that automatically log monthly expenses and incomes (subscriptions, rent, salary, etc.) on a configurable day each month. Reduces manual entry for predictable, repeating payments.

## Target impact

- −30% manual entry for users with recurring bills
- Retention driver: users return to see auto-logged transactions
- Bridges the gap between "set and forget" and active budgeting

## Data Model

### `RecurringTransaction` table

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | Auto-increment |
| `family_id` | FK → families | CASCADE delete |
| `created_by_user_id` | FK → users | CASCADE delete |
| `category_id` | FK → categories | RESTRICT delete |
| `transaction_type` | String (native_enum=False) | `CategoryTypeEnum`: "expense" or "income" |
| `amount` | Numeric(12,2) | Decimal, validated |
| `description` | Text, nullable | Optional description |
| `day_of_month` | Integer | 1–28 (avoids 29/30/31 edge cases) |
| `is_active` | Boolean, default True | Pause/resume without deleting |
| `next_run_date` | Date | Next scheduled execution date |
| `last_run_date` | Date, nullable | When last executed |
| `created_at` | DateTime | Auto-set |

**Indexes:** `(family_id)`, `(family_id, is_active)`, `(next_run_date, is_active)` for scheduler queries.

**Constraint:** Max 20 recurring transactions per family (`MAX_RECURRING_PER_FAMILY = 20`).

### Why `next_run_date` instead of computing from `day_of_month`

Pre-computing the next run date makes the scheduler query simple and fast: `SELECT * FROM recurring_transactions WHERE is_active = True AND next_run_date <= today`. After execution, advance `next_run_date` by one month. This avoids timezone math and handles pause/resume cleanly.

## Scheduler Integration

The existing `run_scheduler` loop (hourly check) gains one new function:

```
async def check_and_execute_recurring_transactions(bot: Bot) -> None
```

Logic:
1. Query all active recurring transactions where `next_run_date <= today (UTC date)`.
2. For each:
   a. Create the corresponding `Expense` or `Income` record (same fields as manual entry).
   b. Update `last_run_date = today`, advance `next_run_date` to same day next month.
   c. Send a notification to the creator: "🔄 Автоматически записано: {icon} {category} {amount} — {description}".
   d. Check budget limits (for expenses) via existing `check_budget_after_expense`.
3. De-duplicate: if `last_run_date == today`, skip (handles multiple scheduler runs per day).

## CRUD Functions (in `bot/database/crud.py`)

- `create_recurring_transaction(session, family_id, user_id, category_id, type, amount, description, day_of_month) → RecurringTransaction`
- `get_recurring_transactions(session, family_id) → list[RecurringTransaction]`
- `get_recurring_transaction(session, recurring_id) → RecurringTransaction | None`
- `update_recurring_transaction(session, recurring_id, **kwargs) → RecurringTransaction`
- `delete_recurring_transaction(session, recurring_id) → bool`
- `toggle_recurring_transaction(session, recurring_id) → RecurringTransaction` (flip `is_active`)
- `get_due_recurring_transactions(session, today: date) → list[RecurringTransaction]`

## Handler (`bot/handlers/recurring.py`)

### User flows

**List recurring transactions** (`/recurring` command or "Ещё..." menu):
- Shows all recurring transactions for the user's family
- Each item: `{icon} {category}: {amount} — {description} (каждый {day}-й)`
- Buttons: each item is clickable → detail view

**Detail view** (callback `recurring_detail_{id}`):
- Full info: type, amount, category, description, day, status, next run, last run
- Buttons: ✏️ Изменить, ⏸ Приостановить / ▶️ Возобновить, 🗑 Удалить

**Create** (callback `recurring_create`):
- ConversationHandler: select type (expense/income) → select category → enter amount → enter description (optional) → select day of month → confirm
- On confirm: creates the record with `next_run_date` computed

**Edit** (callback `recurring_edit_{id}`):
- ConversationHandler: choose what to edit (amount, description, category, day) → enter new value → confirm

**Delete** (callback `recurring_delete_{id}` → `recurring_confirm_delete_{id}`):
- Confirmation prompt → delete

**Pause/Resume** (callback `recurring_toggle_{id}`):
- Toggle `is_active`, show updated status

### Family selection

If user is in multiple families, show family selection first (same pattern as goals/budgets).

## Navigation

- Add `STATE_RECURRING = "recurring"` to `bot/utils/navigation.py`
- Add route to `NAVIGATION_ROUTES` in `bot/handlers/navigation.py`
- Add "🔄 Автоплатежи" button to the "Ещё..." menu in `get_more_menu_keyboard()`
- Register `/recurring` command in `bot/__init__.py`

## Constants (`bot/utils/constants.py`)

```python
MAX_RECURRING_PER_FAMILY = 20
MAX_DAY_OF_MONTH = 28

MSG_RECURRING_TITLE = "🔄 <b>Автоплатежи</b>"
MSG_RECURRING_EMPTY = "Автоплатежей пока нет.\nДобавь подписки и регулярные платежи! 🔄"
MSG_RECURRING_NO_FAMILY = "Для автоплатежей нужна семья. Создай или присоединись к семье."
MSG_RECURRING_CREATED = "✅ Автоплатёж создан: {amount} → {category} (каждый {day}-й)"
MSG_RECURRING_DELETED = "🗑 Автоплатёж «{description}» удалён."
MSG_RECURRING_PAUSED = "⏸ Автоплатёж «{description}» приостановлен."
MSG_RECURRING_RESUMED = "▶️ Автоплатёж «{description}» возобновлён."
MSG_RECURRING_EXECUTED = "🔄 Автоматически записано: {icon} {category}: {amount}"
MSG_RECURRING_SELECT_TYPE = "Что записывать автоматически?"
MSG_RECURRING_SELECT_CATEGORY = "Выбери категорию:"
MSG_RECURRING_ENTER_AMOUNT = "Введи сумму:"
MSG_RECURRING_ENTER_DESCRIPTION = "Введи описание (или нажми «Пропустить»):"
MSG_RECURRING_SELECT_DAY = "В какой день месяца записывать? (1–28)"
MSG_RECURRING_CONFIRM_DELETE = "Удалить автоплатёж «{description}»?"
MSG_RECURRING_LIMIT_REACHED = "Максимум {limit} автоплатежей на семью."
MSG_RECURRING_SELECT_FAMILY = "Выбери семью для автоплатежей:"
MSG_RECURRING_EDIT_CHOOSE = "Что изменить?"
```

## Analytics Events

- `recurring_created` — when a recurring transaction is created
- `recurring_executed` — when the scheduler auto-logs a transaction

## Testing

1. **Model tests:** Create, read, update, delete recurring transactions
2. **CRUD tests:** All CRUD functions with edge cases (max limit, toggle, due date queries)
3. **Scheduler tests:** Mock today's date, verify transactions are created correctly, de-duplication works, notifications sent
4. **Handler tests:** Conversation flow for create, list rendering, detail view

## Files to modify/create

| Action | File | What |
|---|---|---|
| Create | `bot/handlers/recurring.py` | New handler module |
| Create | `alembic/versions/xxx_add_recurring_transactions.py` | Migration |
| Modify | `bot/database/models.py` | Add `RecurringTransaction` model |
| Modify | `bot/database/crud.py` | Add CRUD functions |
| Modify | `bot/scheduler.py` | Add `check_and_execute_recurring_transactions` |
| Modify | `bot/utils/constants.py` | Add messages and limits |
| Modify | `bot/utils/navigation.py` | Add `STATE_RECURRING` |
| Modify | `bot/handlers/navigation.py` | Add route |
| Modify | `bot/utils/keyboards.py` | Add to "Ещё..." menu |
| Modify | `bot/__init__.py` | Register handlers and command |
| Create | `tests/test_recurring.py` | Tests |
