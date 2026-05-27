# Guided Onboarding Design

**Date:** 2026-05-27
**Goal:** Rebuild the first-launch experience so new users reach their first tracked expense in under 30 seconds, targeting >80% activation rate.
**Approach:** Contextual nudge — suppress empty data, add prominent CTAs, celebrate the first expense, nudge toward income.

## Problem

New users hitting /start see:
- A welcome message with text-expense examples
- An empty balance block (all zeros) — useless noise
- A full 6-button main menu — decision paralysis

There is no guided path from "just opened the bot" to "I tracked something and saw value."

## Design

### State Machine

The onboarding has three states, determined by the user's transaction count (expenses + incomes):

| State | Condition | Behavior |
|-------|-----------|----------|
| **New user** | 0 transactions | No balance block. Prominent green CTA "✨ Записать первый расход". Full menu below CTA. |
| **First expense just saved** | Expense saved and user had 0 expenses before this one | Celebration header. Income nudge with text example. Green CTA "➕ Добавить доход". Simplified buttons (home + another expense). |
| **Returning user** | ≥1 transaction | Standard experience — unchanged from today. |

### Screen 1: New User Welcome (/start with 0 transactions)

Message content:
```
👋 Привет, {name}! Я помогу вести бюджет.

Просто напиши расход — например:
500 кофе
такси 350

Или нажми кнопку ниже 👇
```

No balance block. No quick-actions footer.

Keyboard:
```
[ ✨ Записать первый расход ]      ← full-width green CTA, routes to add_expense
[ ➕ Добавить расход | ➕ Добавить доход ]
[ 📊 Статистика     | 🕘 Последние     ]
[ 📸 Сканировать чек | 📋 Ещё...       ]
```

The CTA button uses callback data `add_expense` (same as the existing "➕ Добавить расход" button) so it enters the existing expense conversation handler with no new routing needed. It exists purely as a visual anchor — the flow it enters is identical.

### Screen 2: First Expense Celebration

Triggers when an expense is saved and the user had 0 expenses before this one. Applies to both paths:
- Button-based expense flow (`expenses.py`)
- Text-based expense flow (`text_expense.py`)

Message content:
```
🎉 Отлично! Первый расход записан!

📝 {description}
💰 {amount} {currency}
🏷 {category}
👨‍👩‍👧 {family}

💡 Совет: Добавь доход, чтобы увидеть баланс!
Напиши: +50000 зарплата
```

Keyboard:
```
[ ➕ Добавить доход ]               ← full-width green CTA
[ 🏠 Главное меню | ➕ Ещё расход ]
```

### Screen 3: Returning User (≥1 transaction)

Unchanged from current behavior. Balance block shown, full menu, standard welcome message.

## Detection Mechanism

A single new CRUD function determines onboarding state:

```python
async def get_user_transaction_counts(session, user_id: int) -> tuple[int, int]:
    """Return (expense_count, income_count) for the user."""
```

This is called:
1. In `start.py` — to decide whether to show balance block + CTA keyboard
2. In `expenses.py` — after saving, to decide whether to show celebration (check: was expense_count == 0 before this save, i.e., count is now 1)
3. In `text_expense.py` — same as above

No new database columns. No migration. Detection is query-based.

To avoid an extra query on every expense save, the check in expense handlers queries the count *after* the save and celebrates if `expense_count == 1`.

## Files Changed

| File | Change |
|------|--------|
| `bot/database/crud.py` | Add `get_user_transaction_counts()` |
| `bot/handlers/start.py` | Conditional: suppress balance block + show CTA keyboard when 0 transactions |
| `bot/handlers/expenses.py` | After save: if first expense, show celebration message instead of standard confirmation |
| `bot/handlers/text_expense.py` | After save: if first expense, show celebration message instead of standard confirmation |
| `bot/utils/constants.py` | New strings: `MSG_FIRST_EXPENSE_CTA`, `MSG_FIRST_EXPENSE_CELEBRATION`, `MSG_FIRST_EXPENSE_INCOME_NUDGE` |
| `bot/utils/keyboards.py` | New function: `get_first_launch_keyboard()` returning keyboard with CTA row + standard menu. New function: `get_first_expense_keyboard()` returning income CTA + home/more buttons. |
| `tests/` | Tests for new CRUD function, onboarding state detection, celebration trigger logic |

## Analytics

Track a new event `EVENT_FIRST_EXPENSE` when the celebration triggers. Metadata: `{"via": "button"|"text"}` to measure which path new users prefer.

## Edge Cases

- **User joins via deep link (family invite or referral):** Deep link message prepended as today, then the new-user welcome (no balance, with CTA). The CTA still shows because the user has 0 transactions regardless of how they arrived.
- **User adds income first (not expense):** The CTA says "первый расход" but the user might type `+50000 зарплата` directly. That's fine — next time they hit /start they'll have ≥1 transaction and see the standard view. No celebration for first income specifically (keep it simple).
- **User starts expense via CTA then abandons:** No special handling. Next /start still shows the CTA since they still have 0 transactions.
- **Race condition on count:** The count query runs after commit, so `expense_count == 1` is reliable.

## Success Metrics

- **Time to first value:** < 30 seconds from /start to first recorded expense
- **Activation rate:** > 80% of new users record at least one expense within first session
- **Measurable via:** `EVENT_FIRST_EXPENSE` timestamp minus `EVENT_START` timestamp (both already tracked or will be)

## Out of Scope

- Multi-step onboarding wizard
- Currency/timezone selection during onboarding (handled in settings)
- Slimming the main menu for first-timers beyond the CTA addition
- Onboarding for family-join flow (user who joins via invite link)
