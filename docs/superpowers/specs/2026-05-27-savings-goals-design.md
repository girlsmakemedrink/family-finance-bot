# Savings Goals — Design Spec

**Date:** 2026-05-27
**Status:** Approved
**Goal:** Let family members create savings goals with target amounts, track progress via manual deposits, and celebrate completion. Per-family, shared, visible to all members.

---

## Data Model

### SavingsGoal

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| id | Integer | PK, autoincrement | |
| family_id | Integer | FK → families, NOT NULL | Goal belongs to a family |
| created_by_user_id | Integer | FK → users, NOT NULL | Who created the goal |
| name | String(100) | NOT NULL | e.g. "Отпуск в Турцию" |
| target_amount | Numeric(12,2) | NOT NULL | Target in family currency |
| current_amount | Numeric(12,2) | NOT NULL, default 0 | Running total of deposits |
| deadline | DateTime | nullable | Optional target date |
| is_active | Boolean | NOT NULL, default True | Soft-archive when completed/cancelled |
| created_at | DateTime | NOT NULL, default utcnow | |
| completed_at | DateTime | nullable | Set when current_amount >= target_amount |

Indexes: `(family_id)`, `(family_id, is_active)`.

### SavingsDeposit

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| id | Integer | PK, autoincrement | |
| goal_id | Integer | FK → savings_goals, CASCADE | |
| user_id | Integer | FK → users, NOT NULL | Who deposited |
| amount | Numeric(12,2) | NOT NULL | Positive = deposit, negative = withdrawal |
| created_at | DateTime | NOT NULL, default utcnow | |

Indexes: `(goal_id)`, `(goal_id, created_at)`.

---

## Entry Points

1. **`/goals` command** — shows goals list for user's family
2. **"🎯 Цели" button** in the "More..." menu (`get_more_menu_keyboard`)
3. **Callback `goals_list`** — for navigation routing

If user has multiple families: show family selection first, then goals for that family.

---

## UX Flows

### Goals List

Triggered by `/goals`, "🎯 Цели" button, or `goals_list` callback.

```
🎯 <b>Цели накоплений</b>

📌 <b>Отпуск в Турцию</b>
   45 000 / 100 000 ₽ (45%)
   ████████░░░░░░░░░░░░
   📅 до 01.08.2026

📌 <b>Новый телефон</b>
   12 000 / 30 000 ₽ (40%)
   ████████░░░░░░░░░░░░

[🎯 Отпуск в Турцию] [🎯 Новый телефон]
[➕ Новая цель]
[◀️ Назад] [🏠 Главное меню]
```

If no goals: "У тебя пока нет целей. Создай первую!" with [➕ Новая цель] button.

If no families: show message explaining families are required.

### Goal Detail

Tap a goal button → show detail view.

```
🎯 <b>Отпуск в Турцию</b>

💰 45 000 / 100 000 ₽ (45%)
████████████░░░░░░░░░░░░░░

📅 Дедлайн: 01.08.2026 (осталось 66 дн.)
👤 Создал: Кирилл
📆 Создана: 27.05.2026

<b>Последние взносы:</b>
  +10 000 ₽ — Кирилл (25.05)
  +15 000 ₽ — Аня (20.05)
  +20 000 ₽ — Кирилл (15.05)

[💰 Внести] [📤 Поделиться]
[✏️ Изменить] [🗑 Удалить]
[◀️ Назад] [🏠 Главное меню]
```

Show last 5 deposits. If more: "(ещё N взносов)".

### Create Goal (ConversationHandler)

1. **Entry**: "➕ Новая цель" button → `create_goal` callback
2. **State NAME**: "Введи название цели (например, «Отпуск»):" → user types name
3. **State AMOUNT**: "Какая сумма нужна?" → user types amount (validated via `ValidationHelper.validate_amount`)
4. **State DEADLINE**: "Установить дедлайн? Введи дату (ДД.ММ.ГГГГ) или нажми «Пропустить»" → date or skip button
5. **Confirm**: Show goal summary → [✅ Создать] [❌ Отмена]
6. **Result**: Goal created, show goal detail view

Family selection: if user has multiple families, ask which family before step 2.

Limits:
- Max 10 active goals per family
- Name: 1–100 characters
- Amount: same validation as expenses (up to MAX_AMOUNT)

### Add Deposit (ConversationHandler)

1. **Entry**: "💰 Внести" button → `goal_deposit_{goal_id}` callback
2. **State AMOUNT**: "Сколько внести на цель «{name}»?" → user types amount
3. **Result**: Deposit saved, current_amount updated, show refreshed goal detail

If deposit brings goal to 100%+: show celebration, set `completed_at`, set `is_active = False`.

### Edit Goal (ConversationHandler)

1. **Entry**: "✏️ Изменить" → `goal_edit_{goal_id}` callback
2. **Show options**: [📝 Название] [💰 Сумма] [📅 Дедлайн] [❌ Отмена]
3. **Edit field**: Type new value → validate → save → show refreshed detail

### Delete Goal

1. **Entry**: "🗑 Удалить" → `goal_del_{goal_id}` callback
2. **Confirm**: "Удалить цель «{name}»? Все взносы тоже будут удалены." → [✅ Да, удалить] [❌ Отмена]
3. **Result**: Goal and deposits deleted (CASCADE), return to goals list

### Share Goal

"📤 Поделиться" → generate text progress card as a reply message:

```
🎯 Цель: Отпуск в Турцию
💰 45 000 / 100 000 ₽ (45%)
████████████░░░░░░░░░░░░░░
📅 до 01.08.2026

— Семейный бюджет 🏠
```

### Goal Completion Celebration

When a deposit causes current_amount >= target_amount:

```
🎉 <b>Цель достигнута!</b>

🎯 Отпуск в Турцию — 100 000 ₽
████████████████████████████████

Поздравляем! 🥳 Цель «{name}» выполнена!
```

Track `EVENT_GOAL_COMPLETED`.

---

## Progress Bar

Unicode block characters: `█` (full) and `░` (empty), 20 characters wide.

```python
def format_progress_bar(current: Decimal, target: Decimal, width: int = 20) -> str:
    pct = min(float(current / target), 1.0) if target > 0 else 0.0
    filled = round(pct * width)
    return "█" * filled + "░" * (width - filled)
```

---

## Handler Registration (in bot/__init__.py)

```python
from bot.handlers.goals import (
    create_goal_handler,    # ConversationHandler
    deposit_handler,        # ConversationHandler
    edit_goal_handler,      # ConversationHandler
    goals_command_handler,  # CommandHandler for /goals
    goal_detail_handler,    # CallbackQueryHandler
    goal_delete_handler,    # CallbackQueryHandler
    goal_confirm_delete_handler,  # CallbackQueryHandler
    goal_share_handler,     # CallbackQueryHandler
    goals_list_handler,     # CallbackQueryHandler for goals_list callback
    goals_family_select_handler,  # CallbackQueryHandler for family selection
)
```

Register `/goals` with command handlers. Register ConversationHandlers before standalone callbacks (same pattern as existing handlers).

---

## Navigation

- Add `STATE_GOALS = "goals"` to `bot/utils/navigation.py`
- Add `"goals": ("bot.handlers.goals", "goals_list_callback")` to `NAVIGATION_ROUTES`
- Add "🎯 Цели" to `get_more_menu_keyboard()` in `bot/utils/keyboards.py`

---

## Constants (bot/utils/constants.py)

```python
MSG_GOALS_TITLE = "🎯 <b>Цели накоплений</b>"
MSG_GOALS_EMPTY = "У тебя пока нет целей накоплений.\nСоздай первую! 🎯"
MSG_GOALS_NO_FAMILY = "Для целей нужна семья. Создай или присоединись к семье."
MSG_GOAL_CREATED = "✅ Цель «{name}» создана!\n🎯 {target} — вперёд к мечте!"
MSG_GOAL_DEPOSIT_SAVED = "✅ Внесено {amount} на цель «{name}»"
MSG_GOAL_COMPLETED = "🎉 <b>Цель достигнута!</b>\n\n🎯 {name} — {amount}\n{bar}\n\nПоздравляем! 🥳"
MSG_GOAL_DELETED = "🗑 Цель «{name}» удалена."
MSG_GOAL_CONFIRM_DELETE = "Удалить цель «{name}»? Все взносы тоже будут удалены."
MSG_GOAL_ENTER_NAME = "Введи название цели (например, «Отпуск»):"
MSG_GOAL_ENTER_AMOUNT = "Какая сумма нужна?"
MSG_GOAL_ENTER_DEADLINE = "Установить дедлайн? Введи дату (ДД.ММ.ГГГГ) или нажми «Пропустить»."
MSG_GOAL_ENTER_DEPOSIT = "Сколько внести на цель «{name}»?"
MSG_GOAL_LIMIT_REACHED = "Максимум 10 активных целей на семью."
MSG_GOAL_SELECT_FAMILY = "Выбери семью для цели:"
MSG_GOAL_EDIT_CHOOSE = "Что изменить?"

MAX_GOALS_PER_FAMILY = 10
MAX_GOAL_NAME_LENGTH = 100
```

---

## Analytics Events

| Event | When | Metadata |
|-------|------|----------|
| `goal_created` | Goal created | `{"family_id": int}` |
| `goal_deposit` | Deposit added | `{"goal_id": int, "amount": str}` |
| `goal_completed` | 100% reached | `{"goal_id": int, "days_taken": int}` |

---

## CRUD Functions (bot/database/crud.py)

- `create_savings_goal(session, family_id, created_by_user_id, name, target_amount, deadline=None) → SavingsGoal`
- `get_family_goals(session, family_id, active_only=True) → list[SavingsGoal]`
- `get_goal_by_id(session, goal_id) → SavingsGoal | None`
- `add_goal_deposit(session, goal_id, user_id, amount) → SavingsDeposit`
- `get_goal_deposits(session, goal_id, limit=5) → list[SavingsDeposit]`
- `update_goal(session, goal_id, **kwargs) → SavingsGoal`
- `delete_goal(session, goal_id) → bool`
- `count_active_goals(session, family_id) → int`

---

## Tests

### CRUD tests (tests/test_goals.py)
- Create goal, verify fields
- Add deposits, verify current_amount updates
- Get family goals (active only vs all)
- Delete goal cascades deposits
- Count active goals
- Completion detection (current >= target sets completed_at)

### Handler tests (tests/test_goals.py)
- Goals list rendering (with goals, empty, no family)
- Create goal flow
- Deposit flow
- Goal completion celebration
- Delete confirmation flow
- Share text card format
- Progress bar formatting

### Edge cases
- Deposit exceeding target (allowed, shows >100%)
- Negative deposit / withdrawal
- Goal with zero target (rejected by validation)
- Multiple families selection
- Max goals limit enforcement
