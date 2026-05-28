# Design: Shareable Summary Cards

- **Date:** 2026-05-28
- **Status:** Approved (brainstorming) — ready for implementation plan
- **Task:** `docs/PROJECT_PLAN.md` line 86 — `[MEDIUM] [Backend] [KPI: growth] Add shareable summary cards (monthly spending image for Telegram/Instagram stories)`
- **KPI:** Growth — organic social sharing / brand awareness

## Problem

The bot's existing "reports" are **HTML files** (`bot/utils/html_report_export.py`), opened in a browser. An HTML attachment cannot be posted to a Telegram or Instagram Story — Stories take **images**. So today there is no artifact a user can share that both looks good and advertises the bot. This feature produces a single shareable **PNG image** of a family's (or personal) monthly finances, sized for Stories (vertical 9:16), with the bot's name and a scannable QR code so viewers can find the bot.

## Goals

- Generate a vertical **1080×1920 PNG** summarizing one period's finances (style B — "donut": dark theme, category donut + legend, totals strip, footer with bot name + QR).
- Two entry points:
  1. **On-demand** — a "📤 Поделиться карточкой" button in the `/stats` view.
  2. **Automatic** — attached to the monthly summary the scheduler already sends on the 1st of the month.
- Free for all users (sharing is the growth lever — no premium gate).
- Show **exact ₽ amounts** (per the privacy decision).
- All user-facing strings Russian, in `bot/utils/constants.py`.

## Non-goals (v1)

- Per-share amount-hiding toggle.
- Referral attribution baked into the card (CTA is bot name + QR only).
- Income-category donut, animation/video, yearly cards.
- Theming options / light mode.

## Decisions (from brainstorming)

| Question | Decision |
|---|---|
| Render library | **Pillow** (already a dependency via OCR; no headless browser on the prod VPS) |
| Entry points | **Both** — stats button + scheduler auto-attach |
| Privacy | **Show exact ₽ amounts** |
| CTA | **Bot name + QR code** (a posted Story image isn't clickable, so a QR is the only scannable path back to the bot) |
| Visual style | **B — donut** (dark `#16181d`, category donut, legend, totals strip) |
| Gating | **Free for all** |

## Architecture

A single new procedural module, mirroring the structure of `html_report_export.py` (top-level entry point + private draw helpers). No class hierarchy — that would be over-engineering for one card layout.

### New files

- **`bot/utils/summary_card.py`** — the renderer.
- **`bot/assets/fonts/DejaVuSans.ttf`**, **`bot/assets/fonts/DejaVuSans-Bold.ttf`** — bundled Cyrillic fonts (freely redistributable; full Cyrillic coverage). Pillow must not rely on system fonts being present on the prod box.

### Modified files

- **`requirements.txt`** — add `qrcode>=7.4` (pure-Python QR generator; renders onto the Pillow we already have).
- **`bot/utils/constants.py`** — new Russian strings (button label, caption, error, scheduler caption).
- **`bot/handlers/statistics.py`** — new callback constant, keyboard button, handler, and registration in the `VIEW_STATS` state.
- **`bot/__init__.py`** — register the new `CallbackQueryHandler` inside the stats `ConversationHandler`'s `VIEW_STATS` state list (alongside `stats_export_html_handler`).
- **`bot/scheduler.py`** — render and `send_photo` a card after each family's monthly HTML report.

### Public interface of `summary_card.py`

```python
def generate_summary_card(
    title: str,            # family name, or user's display name for personal
    period_name: str,      # e.g. "Май 2026" (from format_month_year)
    stats: dict,           # crud.get_period_financial_statistics(...) result
    bot_username: str,     # for the QR target https://t.me/<username>
    *,
    is_personal: bool = False,
) -> io.BytesIO:
    """Render a 1080x1920 PNG story card. Returns a BytesIO positioned at 0.
    Synchronous / CPU-bound — async callers must wrap in asyncio.to_thread."""
```

Rationale for taking the **already-computed `stats` dict** (not a session): both entry points already have the stats in hand, the function stays pure/synchronous (no DB, no `await`), and it is trivial to unit-test without a database.

### `stats` dict shape (from `crud.get_period_financial_statistics`)

```
{
  "income_total":  Decimal,
  "income_count":  int,
  "income_by_category":  [ {category_name, amount: Decimal, percentage, count, ...}, ... ],
  "expense_total": Decimal,
  "expense_count": int,
  "expense_by_category": [ {category_name, amount: Decimal, percentage, count, ...}, ... ],
  "balance":       Decimal,   # income_total - expense_total
}
```

The card uses `expense_total`, `income_total`, `balance`, and `expense_by_category` (the donut is expense-structure only in v1).

## Card layout (style B, 1080×1920)

Coordinates below are the design intent; the implementer tunes exact pixels during the draw step. Margins ~80px.

```
┌───────────────────────────────────────┐  bg #16181d
│  МАЙ 2026 · СЕМЬЯ ТЕРСКИХ              │  muted #9e9e9e, uppercase, letter-spaced
│                                         │
│              ╭─────────╮                │  donut Ø ~620px, centered
│            ╱   87 450 ₽  ╲              │  center text: total expenses (bold) +
│           │    расходы    │             │  label "расходы" (muted)
│            ╲             ╱               │  drawn via pieslice() per category,
│              ╰─────────╯                │  then a bg-fill circle (Ø ~400px) makes
│                                         │  the hole
│  ■ Продукты            32 100 ₽ · 37%   │  legend: top 5 expense cats + "Прочее"
│  ■ Жильё               25 000 ₽ · 29%   │  color square + name (truncated) +
│  ■ Транспорт           12 300 ₽ · 14%   │  amount · percent (right-aligned)
│  ■ Развлечения          9 500 ₽ · 11%   │
│  ■ Здоровье             4 200 ₽ ·  5%   │
│  ■ Прочее               3 850 ₽ ·  4%   │
│                                         │
│  Доходы 145 000 ₽   Баланс +57 550 ₽    │  income green #81C784; balance
│                                         │  green if ≥0 else red #E57373
│  ─────────────────────────────────────  │
│  Family Finance Bot          ┌──────┐   │  wordmark + @username (muted),
│  @familyfinancebot           │ QR   │   │  QR (~200px) of https://t.me/<username>
│                              └──────┘   │
└───────────────────────────────────────┘
```

- **Colors:** define a module-level `EXPENSE_PALETTE` constant in `summary_card.py` holding the same 10 hex colors as `html_report_export`'s `expense_base` (soft red, orange, purple, … coral), so the card visually matches the HTML report. Convert hex→RGB tuples for Pillow at draw time. Decision: duplicate the literal rather than import `html_report_export._get_pie_palette` — importing another module's private `_`-prefixed helper is worse coupling than two short identical lists. If `n` exceeds the palette length (rare — only "Прочее" sits past the top 5, so max 6 slices), cycle the palette.
- **Category grouping:** sort `expense_by_category` by amount desc; take **top 5**; sum the remainder into a 6th slice **"Прочее"** (only if there is a remainder). The donut slices and legend rows use the same ordered list, so colors line up.
- **Long names** truncated to ~16 chars + `…`.
- **Percentages:** recompute from the slice amount / `expense_total` for display consistency (don't trust a pre-rounded `percentage` that may not sum to 100 after grouping).
- **Money formatting:** `format_amount` from `bot/utils/formatters.py` (`Decimal → "87 450 ₽"`).
- **Period text:** caller passes `period_name` built via `format_month_year` (already used by the stats handler's `format_period_name`).

### Fonts

Load once at module import (module-level `ImageFont.truetype` at a few sizes), pointing at the bundled `bot/assets/fonts/`. Resolve the path relative to the module file (`Path(__file__).parent.parent / "assets" / "fonts"`), not the CWD, so it works under systemd.

## Data flow

### Entry point 1 — stats button

In `bot/handlers/statistics.py`, mirror `stats_export_html_handler` (the proven template):

1. `answer_query_safely`; edit the message to a "⏳ Готовлю карточку…" loading state.
2. Resolve current period/entity from `context.user_data` (same as the HTML handler).
3. `stats = await crud.get_period_financial_statistics(session, entity_id, start, end, is_family=...)`.
4. Empty guard: if `expense_total == 0 and income_total == 0` → show the existing "Нет данных для экспорта"-style message and return to the stats view.
5. Get bot username: `context.bot_data["bot_username"]`, lazily populated from `(await context.bot.get_me()).username` and cached.
6. `card = await asyncio.to_thread(generate_summary_card, title, period_name, stats, bot_username, is_personal=not is_family)`.
7. `await context.bot.send_photo(chat_id=..., photo=card, filename="summary.png", caption=MSG_SHARE_CARD_CAPTION, parse_mode=HTML_PARSE_MODE, reply_markup=<back-to-stats keyboard>)`.
8. On any render exception: log via package logger, show a friendly Russian error, stay in `VIEW_STATS`.

The new button "📤 Поделиться карточкой" is added to `KeyboardBuilder.build_stats_view_keyboard` next to "📥 HTML отчет"; its callback constant (e.g. `STATS_SHARE_CARD`) is added to the callback-pattern set and to the `VIEW_STATS` state's handler list in the `ConversationHandler`.

> **send_photo vs send_document:** use `send_photo`. Telegram re-encodes to JPEG and shows an inline preview, which is exactly the "see it, then share to a Story" flow. The slight quality loss is irrelevant for a flat dark card. (`send_document` gives a crisp PNG but no preview and an extra tap — wrong for sharing.)

### Entry point 2 — scheduler

In `bot/scheduler.py`, inside the existing per-family monthly loop, **after** the HTML report is sent:

1. Reuse the `stats` already computed for that family/period.
2. If the family has **no expenses** that month (`expense_total == 0`), **skip** the card (the HTML report still goes out).
3. Get bot username (cache on the application's `bot_data`, same key as the handler).
4. `card = await asyncio.to_thread(generate_summary_card, family_name, period_name, stats, bot_username)`.
5. `await context.bot.send_photo(chat_id=user.telegram_id, photo=card, caption=MSG_MONTHLY_CARD_CAPTION, parse_mode=HTML_PARSE_MODE)`.
6. Wrap in try/except: on failure, **log and continue** — a card error must never block or break the monthly report delivery.

## Error handling

- **Generation** (`generate_summary_card`): defensive against empty category lists and zero totals (still renders a valid card, e.g. an empty/placeholder donut). Truncates long strings. A missing font file raises at import/first-call and is caught by tests + CI (fail loudly — it's a packaging bug, not a runtime condition).
- **Button path:** exception → friendly Russian message, remain in stats view.
- **Scheduler path:** exception → log + skip card, report unaffected.
- All money handled as `Decimal`; no `float`.

## Testing strategy (pytest, `asyncio_mode=auto`, no `@pytest.mark.asyncio`)

New file `tests/test_summary_card.py`:

**Pure renderer (no mocks, no DB):**
- Output bytes start with the PNG signature `\x89PNG\r\n\x1a\n`; `Image.open(buf).size == (1080, 1920)`.
- `> 5` expense categories collapse: legend has exactly 6 rows and the last is "Прочее"; "Прочее" amount equals the sum of the dropped categories.
- `<= 5` categories → no "Прочее" row.
- Long category name is truncated (assert via a render that doesn't raise + a unit test on the truncation helper directly).
- Personal vs family title both render.
- `income_total == 0` and/or empty `expense_by_category` → still produces a valid 1080×1920 PNG (no exception).
- Negative balance renders (color-branch covered; assert no exception + helper returns red).
- Fonts load: bundled font files exist and `ImageFont.truetype` succeeds.

**Handler wiring (mock `crud` + `context.bot.send_photo`):**
- Happy path: `send_photo` called once with a `BytesIO` photo and `caption == MSG_SHARE_CARD_CAPTION`.
- Empty-data path: `send_photo` NOT called; the "нет данных" message is shown.

**Scheduler wiring:**
- Family with expenses → `send_photo` called after the report.
- Family with zero expenses → card skipped, report still sent.
- `generate_summary_card` raising → report still sent, no exception propagates.

## Dependencies & deployment

- Add `qrcode>=7.4` to `requirements.txt`. On the prod VPS: `pip install -r requirements.txt` during deploy.
- No DB migration (no schema change).
- Bundled fonts are committed to the repo under `bot/assets/fonts/` and ship with `git pull`.
- Deploy per `CLAUDE.md` (ssh → git pull → `pip install -r requirements.txt` → `alembic upgrade head` (no-op here) → `systemctl restart family-finance-bot`) — only once implementation is merged and the user authorizes deploy.

## Open implementation notes (for the plan, not blockers)

- Exact donut/legend pixel geometry tuned during the draw task with a visual sanity check on a sample render.
- Confirm `qrcode` produces an acceptable contrast QR on the dark footer (render QR on a small white rounded plate if needed for scannability).
