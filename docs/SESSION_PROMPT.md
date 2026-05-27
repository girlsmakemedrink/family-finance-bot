# Session Continuation Prompt

Copy everything below the line and paste as the first message in a new Claude Code session.

---

## Context

You are working on **Family Finance Bot** — a Telegram bot (Russian UI) for family expense tracking.

- **Repo:** /Users/kirillterskih/finance calculator
- **GitHub:** https://github.com/girlsmakemedrink/family-finance-bot
- **Production:** root@46.173.28.74, systemd service `family-finance-bot`
- **Bot:** @family_finance_calculator_bot
- **Landing:** https://girlsmakemedrink.github.io/family-finance-bot/

## What's been done (Sprint 1, fully shipped & deployed 2026-05-27)

- **Analytics:** AnalyticsEvent model, 12 event types, 7/12 instrumented (start, text_expense, inline_expense, expense_added, income_added, family_joined, referral_join), /analytics admin command
- **UX:** Main menu 11→6 + "More...", error CTAs with Home button, amount confirmation ≥10K, text expense discovery tip, post-join notification to family members
- **Growth:** Referral deep links (t.me/bot?start=ref_{id}), BotFather API setup on startup, GitHub SEO + v2.6.1 release, SEO landing page on GitHub Pages
- **"ты" form:** All 22 files standardized to informal "ты" (admin_bot.py intentionally left formal)
- **History-based categorization:** When user types "500 кофе", system checks what category they used for "кофе" before (per user, per family), falls back to CATEGORY_KEYWORDS only when no history. Zero-config, adapts through usage. (crud.get_category_id_from_history + text_parser.resolve_category_id)
- **Tests:** 227 passing, edge cases for text parsing covered
- **Deployed to production**, bot running, 10 users with daily digest

## Tracking

Master plan: docs/PROJECT_PLAN.md (checkboxes, KPI dashboard, session log)
Sprint plans: docs/superpowers/plans/2026-05-27-stream-{a,b,c}-*.md

## What to do next (Month 1–2 roadmap)

Pick up the next task in priority order:

1. **[HIGH] Guided onboarding** — rebuild first-launch flow with guided first-expense and "wow moment". Target: time-to-first-value < 30 sec, activation rate > 80%
2. **[HIGH] Savings goals** — implement savings goals with progress tracking and shareable progress cards. Target: retention loop + shareable content
3. **[MEDIUM] Budget limits** — per-category budget limits with push notifications at 80%/100%. Target: behavior change tool, retention driver
4. **[MEDIUM] Recurring transactions** — auto-log monthly bills (rent, subscriptions). Target: −30% manual entry
5. **[MEDIUM] In-bot feedback** — thumbs-up/down after key actions, monthly NPS micro-survey

Also remaining from Sprint 1 (low priority):
- Instrument remaining 5/12 analytics event types (first_expense, premium_hit, premium_buy, scan_receipt, family_created)
- Bot directory submissions (StoreBot, tgstat, tlgrm.ru) — package prepared, needs manual submission

## Technical notes

- Use `python3` not `python` (pyenv)
- pytest asyncio_mode=auto — do NOT add @pytest.mark.asyncio
- Deploy: `ssh root@46.173.28.74 "cd ~/family_finance_bot && git pull && source venv/bin/activate && alembic upgrade head && sudo systemctl restart family-finance-bot"` (password in .env: SSH_PASSWORD)
- Money is Decimal, never float
- Russian UI, HTML parse mode, strings in bot/utils/constants.py
- Read CLAUDE.md for full conventions
- Update docs/PROJECT_PLAN.md after each completed task
