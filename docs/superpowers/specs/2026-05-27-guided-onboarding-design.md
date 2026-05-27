# Guided Onboarding — Design Spec

**Date:** 2026-05-27
**Goal:** Rebuild first-launch flow with contextual nudges so new users reach their first tracked expense in < 30 seconds. Target activation rate > 80%.

## Approach

Contextual nudge — keep the existing /start flow but make it smarter for first-time users:
- Suppress the empty balance block (all zeros) until the user has ≥1 transaction
- Add a prominent CTA button guiding toward the first expense
- Celebrate the first expense with a one-time message and nudge toward adding income

No new conversation handlers, no wizard, no forced flow. The full menu remains accessible at all times.

## Onboarding State Machine

Three states, derived entirely from existing data (no new DB columns):

### State 1: NEW USER (0 transactions)

**Trigger:** `/start` when user has zero expenses AND zero incomes across all families.

**Welcome screen changes:**
- Welcome text stays the same (greeting + text expense examples)
- **Balance block suppressed** — `_build_family_balance_block` returns empty string when user has no transactions
- **CTA button added** — "✨ Записать первый расход" as a prominent single-width button above the standard menu grid
- Full 6-button menu remains below the CTA

**CTA behavior:** Uses callback data `add_expense` — identical to the existing "➕ Добавить расход" button. No new handler needed, just a new button with a different label pointing to the same callback.

### State 2: FIRST EXPENSE (one-time celebration)

**Trigger:** User successfully logs an expense AND their previous expense count was 0.

**Confirmation screen changes (one-time only):**
- Header: "🎉 Отлично! Первый расход записан!" instead of "✅ Расход записан!"
- Same expense details displayed (description, amount, category, family)
- **Income nudge block** appended:
  ```
  💡 Совет: Добавь доход, чтобы увидеть баланс!
  Напиши: +50000 зарплата
  ```
- **Simplified buttons:**
  - Row 1: "➕ Добавить доход" (prominent, full-width) — callback data `add_income`, routes to existing income flow
  - Row 2: "🏠 Главное меню" (callback `start_callback`) | "➕ Ещё расход" (callback `add_expense`)

**Detection logic:** Before saving the new expense, query expense count for the user. If count == 0, this is their first expense — set a flag in the handler to trigger celebration formatting. Check is done in-handler, not persisted to DB.

### State 3: ACTIVATED (≥1 transaction)

**Trigger:** User returns to main menu after having ≥1 transaction (expense or income).

**Behavior:** Standard experience, no changes:
- Balance block shown with real data
- Full 6-button menu
- Standard expense/income confirmations

## Implementation Details

### New CRUD function

```python
async def user_has_transactions(session, user_id: int) -> bool:
```

Returns `True` if user has at least one expense OR one income across any family. Used by `_process_start_command` to decide whether to show the balance block and CTA.

### New constants (bot/utils/constants.py)

```python
MSG_FIRST_EXPENSE_CTA = "✨ Записать первый расход"

MSG_FIRST_EXPENSE_CELEBRATION = (
    "🎉 <b>Отлично! Первый расход записан!</b>\n\n"
    "{expense_details}\n\n"
    "💡 <b>Совет:</b> Добавь доход, чтобы увидеть баланс!\n"
    "Напиши: <code>+50000 зарплата</code>"
)
```

### Modified files

1. **`bot/database/crud.py`** — Add `user_has_transactions()`.

2. **`bot/handlers/start.py`** — In `_process_start_command`:
   - After getting families, call `user_has_transactions()`.
   - If `False`: skip `_build_family_balance_block()`, pass `has_transactions=False` to keyboard builder.
   - If `True`: existing behavior unchanged.

3. **`bot/utils/keyboards.py`** — Modify `get_main_menu_keyboard`:
   - Accept `has_transactions: bool = True` parameter.
   - When `False`: prepend a full-width "✨ Записать первый расход" button row (callback data: `add_expense`) before the standard grid.

4. **`bot/handlers/expenses.py`** — In the expense confirmation step:
   - Before saving, check if user's expense count is 0.
   - If so, use `MSG_FIRST_EXPENSE_CELEBRATION` template and simplified keyboard (income CTA + home + another expense).
   - Otherwise, standard confirmation.

5. **`bot/handlers/text_expense.py`** — Same first-expense check in text expense confirmation path.

6. **`bot/utils/constants.py`** — Add new message constants.

### Analytics

Track `first_expense` event type (already in the planned-but-not-yet-instrumented analytics list) when the celebration screen is shown. Metadata: `{"method": "button" | "text"}` to see which path users take.

### What this does NOT change

- No new DB columns or migrations
- No new conversation handlers
- No changes to returning user experience
- No changes to the expense/income flows themselves
- No changes to family join, referral, or settings flows
- The full menu is always accessible — nothing is gated or hidden

## Success Metrics

- **Time to first value:** Measure time between first `/start` event and first `expense_added` event per user. Target: < 30 seconds median.
- **Activation rate:** % of new users who log ≥1 expense within first session. Target: > 80%.
- **Income follow-through:** % of users who add income after seeing the nudge (first session). Informational, no target.

## Edge Cases

- **User types text expense directly** (e.g., "500 кофе" without pressing CTA): Works fine — text expense handler runs the same first-expense check. CTA just disappears on next main menu visit.
- **User joins via family invite deep link**: They get the family join message prepended, then the same new-user welcome with CTA (since they still have 0 transactions).
- **User joins via referral link**: Same — referral bonus message prepended, then new-user welcome with CTA.
- **User has income but no expenses**: `user_has_transactions` returns `True` (income counts), so they see the balance block and no CTA. The first-expense celebration only triggers on the first *expense* specifically — it checks expense count, not transaction count. Adding income alone does not trigger celebration.
- **User returns to /start after first expense but before adding income**: Normal returning-user flow — balance block shows (with real data now), full menu, no CTA.
