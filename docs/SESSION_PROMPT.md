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

## What's been done (Sprint 1 + Month 1–2 backend, shipped & deployed through 2026-05-28)

- **Analytics:** AnalyticsEvent model + /analytics admin command. Activation-funnel events instrumented: start, first_expense (button + text), expense_added, income_added, inline_expense, text_expense, family_created (via=auto on /start auto-family, via=manual on explicit create), family_joined, referral_join. D7/activation now measurable as new users arrive.
- **UX:** Main menu 11→6 + "More...", error CTAs with Home button, amount confirmation ≥10K, text expense discovery tip, post-join notification to family members
- **Growth:** Referral deep links (t.me/bot?start=ref_{id}), BotFather API setup on startup, GitHub SEO + v2.6.1 release, SEO landing page on GitHub Pages
- **"ты" form:** All 22 files standardized to informal "ты" (admin_bot.py intentionally left formal)
- **History-based categorization:** When user types "500 кофе", system checks what category they used for "кофе" before (per user, per family), falls back to CATEGORY_KEYWORDS only when no history. Zero-config, adapts through usage. (crud.get_category_id_from_history + text_parser.resolve_category_id)
- **Month 1–2 backend (all shipped):** guided onboarding, savings goals (+ shareable progress), budget limits (80%/100% push notifications), recurring transactions (auto-log monthly bills), in-bot feedback (thumbs-up/down), shareable summary cards (PR #49)
- **Rate limiter:** 20 req/60s; button-tap callback queries are now EXEMPT (PR #54) — only messages/commands count toward the budget, since a real user was tripping the limit during normal menu navigation. See `should_rate_limit(update)` in bot/utils/rate_limiter.py.
- **Tests:** 364 passing
- **Deployed to production**, bot running, 10 users with daily digest

## Tracking

Master plan: docs/PROJECT_PLAN.md (checkboxes, KPI dashboard, session log)
Sprint plans: docs/superpowers/plans/2026-05-27-stream-{a,b,c}-*.md

## What to do next

All Sprint 1 + Month 1–2 backend features are DONE. Remaining work:

**Codeable backend (optional, pick by KPI):**
1. **[MEDIUM] English translation + i18n infrastructure** — 3x addressable market (KPI: growth)
2. **[MEDIUM] AI-assisted categorization** — beyond keyword/history matching (KPI: UX)

**Manual (needs you — can't be done in-session):**
- Bot directory submissions (StoreBot, tgstat, tlgrm.ru) — package prepared
- SEO landing page polish; Habr article; Product Hunt / Reddit launch
- Read live KPIs via the `/analytics` admin command on prod — WAU, D7, and K-factor stay *unmeasured* until then (don't invent numbers)

**Low priority:**
- Instrument remaining low-signal analytics event types (premium_limit_hit, premium_buy, scan_receipt). The activation-funnel events (first_expense, family_created, etc.) are all done.

## Technical notes

- Use `python3` not `python` (pyenv)
- pytest asyncio_mode=auto — do NOT add @pytest.mark.asyncio
- Deploy: `ssh root@46.173.28.74 "cd ~/family_finance_bot && git pull && source venv/bin/activate && alembic upgrade head && sudo systemctl restart family-finance-bot"` (password in .env: SSH_PASSWORD)
- Money is Decimal, never float
- Russian UI, HTML parse mode, strings in bot/utils/constants.py
- Read CLAUDE.md for full conventions
- Update docs/PROJECT_PLAN.md after each completed task
