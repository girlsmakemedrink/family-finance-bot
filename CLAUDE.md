# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Family Finance Bot — Telegram bot (Russian-language UI) for tracking family expenses and incomes, plus a separate admin bot. Async Python stack: `python-telegram-bot >=21.1`, SQLAlchemy 2.0 async, Alembic, SQLite (dev) / PostgreSQL (prod).

Two entry points share the same DB and same `bot/` package:
- `main.py` → user-facing `FamilyFinanceBot` (defined in `bot/__init__.py`).
- `admin_bot.py` → admin panel, gated by `settings.ADMIN_USER_IDS`. Requires `ADMIN_BOT_TOKEN` env var.

## Common commands

```bash
# install / run
make install                     # pip install -r requirements.txt
make run                         # python main.py
python admin_bot.py              # admin panel (separate bot, same DB)

# tests
make test                        # pytest -v
make test-cov                    # html+term coverage on bot/ and config/
pytest tests/test_database.py::TestCRUD::test_create_user   # single test

# lint / format / types
make format                      # black bot/ tests/ config/ main.py
make lint                        # flake8 (line=100) + mypy --ignore-missing-imports

# migrations (alembic config in alembic.ini; env reads DATABASE_URL from settings)
make migrate MSG="message"       # alembic revision --autogenerate -m "..."
make upgrade                     # alembic upgrade head
```

`pytest.ini` sets `asyncio_mode = auto` — do not add `@pytest.mark.asyncio` to async tests.

Local debugging: `DEBUG=True LOG_LEVEL=DEBUG python main.py`. With `DEBUG=True`, SQLAlchemy engine echoes SQL.

## Configuration

`config/settings.py` loads `.env` from the project root and exposes a global `settings` singleton that validates required env vars on import. Required: `BOT_TOKEN`, `DATABASE_URL`. Optional: `ADMIN_BOT_TOKEN`, `ADMIN_USER_IDS` (comma-separated), `DEBUG`, `LOG_LEVEL`.

`DATABASE_URL` is auto-rewritten to async drivers at runtime (`sqlite://` → `sqlite+aiosqlite://`, `postgresql://` → `postgresql+asyncpg://`) by both `bot/database/database.py:init_engine` and `alembic/env.py`.

## Architecture

### Bot lifecycle (`bot/__init__.py`)

`FamilyFinanceBot.setup()` does three things in order: (1) `init_database()` creates tables and seeds default categories, (2) builds the PTB `Application` with an explicit `HTTPXRequest` using 30s timeouts (this is intentional — see commit `6930587` "fix timeout errors"), (3) registers all handlers. `start()` then begins polling and launches `bot/scheduler.py` as a background asyncio task for monthly summaries. Graceful shutdown is driven by `main.py:BotRunner` via SIGINT/SIGTERM signal handlers.

### Handler registration order matters

In `bot/__init__.py` handlers are registered in a deliberate order:

1. **`navigation_back_callback_handler` is registered first in `group=-1`** so it intercepts `nav_back` callbacks *before* any `ConversationHandler` sees them. This is how the global "◀️ Назад" button can end an active conversation and route to the previous screen. ConversationHandlers themselves use `end_conversation_silently` as a fallback for `nav_back`.
2. Command handlers (`/start`, `/help`, `/settings`, etc.).
3. `ConversationHandler`s for multi-step flows (add expense/income, create/join family, stats, quick expense, category CRUD, family rename).
4. Standalone `CallbackQueryHandler`s for pagination, grouping, settings selections, family settings actions.
5. Error handlers: `enhanced_error_handler` (logs + user-friendly Russian message; silently swallows `TimedOut` and `NetworkError`) then `error_handler`.

When adding a new conversation, register it before the standalone callback handlers, and if it has a back button, route the back callback through `nav_back` rather than custom patterns.

### Navigation system (`bot/utils/navigation.py` + `bot/handlers/navigation.py`)

A per-user navigation stack is kept in `context.user_data['nav_history']` (cap 10). Each screen handler calls `NavigationManager.push_state(context, STATE_X)` when rendering. The single `nav_back` handler pops the stack and dispatches to the previous screen via the `NAVIGATION_ROUTES` map in `bot/handlers/navigation.py`, which lazy-imports target handlers to avoid circular imports. When adding a new top-level screen, add its `STATE_*` constant to `bot/utils/navigation.py` and an entry to `NAVIGATION_ROUTES`.

### Database (`bot/database/`)

- `models.py` — SQLAlchemy 2.0 `DeclarativeBase` models: `User`, `Family`, `FamilyMember` (join table with `RoleEnum`), `Category` (with `CategoryTypeEnum` EXPENSE/INCOME, optional `family_id` for custom per-family categories), `Expense`, `Income`, `ExpenseTemplate` (quick-expense shortcuts). Money is `Numeric(12,2)` → use `Decimal`, never `float`.
- `database.py` — `db_manager` singleton owns the async engine and `async_sessionmaker`. Get sessions via `async for session in get_db(): ...` (the generator auto-commits on success and rolls back on exception). `init_database()` is idempotent: creates tables and seeds default categories (`create_default_categories`).
- `crud.py` — all DB access lives here. Handlers must not build queries inline; add a function to `crud` and call it. Re-exported via `bot.database.crud`.
- Alembic migrations in `alembic/versions/`. `alembic/env.py` reuses `Base.metadata` and the rewritten async URL.

### Shared utilities (`bot/utils/`)

- `constants.py` — single source of truth for user-visible Russian messages, validation limits (`MAX_AMOUNT`, family name length, etc.), and callback-pattern mappings (`CURRENCY_MAPPING`, `TIMEZONE_MAPPING`, `DATE_FORMAT_MAPPING`, `TIME_MAPPING`). Add new user-facing strings here, not inline in handlers.
- `message_utils.py` — `MessageHandler.send_or_edit` is the standard way to reply: it handles both message and callback updates, swallowing render errors. `ValidationHelper.validate_amount` / `validate_text_input` for input validation.
- `helpers.py` — `answer_query_safely`, `safe_edit_message` (handles "Message is not modified" `BadRequest`), `split_text_by_lines`, `end_conversation_silently`, `notify_expense_to_family`.
- `keyboards.py` — inline-keyboard builders; uses `add_navigation_buttons` to attach back/home buttons.
- `formatters.py` — `format_amount`, `format_date`, `format_expense`, `format_month_year` (locale-aware Russian month names).
- `rate_limiter.py` — in-memory per-`user_id` limiter (10 req / 60s default).
- `logging_config.py` — `setup_logging()` writes `logs/bot.log` (rotating 10MB×5) and `logs/errors.log` (ERROR+). Called once from `main.py` before anything else.
- `html_report_export.py` — generates the styled HTML reports used for monthly summaries and `/stats` exports.

### Scheduler (`bot/scheduler.py`)

Runs as a background asyncio task started from `FamilyFinanceBot.start()`. Wakes hourly (`SCHEDULER_CHECK_INTERVAL_SECONDS = 3600`); on the 1st of the month it iterates users with `monthly_summary_enabled = True`, respects per-user `monthly_summary_time` (hour match) and `last_monthly_summary_sent` (de-dupe), and for each of the user's families sends an HTML monthly report via `html_report_export.export_monthly_report`. Long messages are split with `send_long_message` to stay under `TELEGRAM_MAX_MESSAGE_LENGTH = 4096`.

## Deployment

Production server: `ubuntu@92.39.61.98` (Ubuntu 24.04, key-based SSH — also configured as the `vpn` host alias in `~/.ssh/config`). Bot runs as systemd services `family-finance-bot` and `family-finance-admin-bot` under user `ubuntu`, from `/home/ubuntu/family_finance_bot`. The same host also runs a VPN stack (Docker + Caddy on ports 80/443/2222/8443) — this does not conflict with the bot, which uses long polling (outbound connections only, no inbound ports). Prod DB is **SQLite** (`family_finance.db` in the bot dir); a daily backup runs at 03:00 → `~/backups/family_finance/` (kept 30 days, floor of 30 newest files), driven by the **systemd timer** `family-finance-backup.timer`, with `family-finance-backup-watchdog.timer` alerting the admin if no fresh backup appears within 36h. Sources and install steps: `deploy/backup/`.

> ⚠️ **Do not move the backup job into the `ubuntu` crontab.** That crontab belongs to the `/opt/mex` research project and is reinstalled wholesale from `crontab_vps.txt`; a rebuild silently deleted the backup line on 2026-06-27 and it went unnoticed for six weeks. See `deploy/backup/README.md`.

> Previous server `root@46.173.28.74` was decommissioned on 2026-06-03 — its services are stopped and disabled; code/DB are kept there for rollback.

**After every push to GitHub**, deploy to the server:

```bash
ssh vpn   # = ubuntu@92.39.61.98, key-based (no password)
cd ~/family_finance_bot
git pull
source venv/bin/activate
alembic upgrade head
sudo systemctl restart family-finance-bot family-finance-admin-bot
```

If the systemd service file (`setup_systemd.sh`) was modified, run `sudo systemctl setup_systemd.sh` before restarting.

Check bot status: `sudo systemctl status family-finance-bot family-finance-admin-bot`. Logs: `journalctl -u family-finance-bot -f`.

**System dependency — Tesseract OCR**: receipt/screenshot scanning (`bot/utils/ai_extractor.py`) shells out to the `tesseract` binary via `pytesseract`. `pytesseract`/`Pillow` are in `requirements.txt`, but the binary and language packs are NOT installed by pip — they must be present on the OS:

```bash
sudo apt-get install -y tesseract-ocr tesseract-ocr-rus tesseract-ocr-eng
```

If `tesseract` is missing, scanning silently returns no results and the bot replies "❌ Не удалось найти суммы на изображении." (`extract_all_from_image` swallows `TesseractNotFoundError`). Verify with `tesseract --list-langs` (must include `rus` and `eng`).

## Conventions

- **Russian UI**: all user-facing strings are Russian. Keep them in `bot/utils/constants.py` so they can be edited in one place.
- **HTML parse mode** (not Markdown) — defined as `HTML_PARSE_MODE` constant. Escape user-supplied strings (`html.escape`) when interpolating into messages.
- **Money is `Decimal`** end-to-end (DB column is `Numeric(12,2)`); validate with `ValidationHelper.validate_amount` which also accepts comma decimal separator.
- **`enum.Enum` with `values_callable`**: see `CategoryTypeEnum` column — uses `native_enum=False` so SQLite stores the string values; preserve this pattern when adding enums.
- **Telegram quirks**: `BadRequest("Message is not modified")` is expected when re-rendering identical content — use `safe_edit_message`. Transient `TimedOut` / `NetworkError` are intentionally swallowed in `enhanced_error_handler`.
- **No `@pytest.mark.asyncio`** — pytest is in auto mode.
- **`from bot import logger`** — `bot/__init__.py` exposes a package-level logger; reuse it or `logging.getLogger(__name__)`.
