# Session Continuation Prompt

Copy everything below the line and paste as the first message in a new Claude Code session.

---

## Context

You are working on **Family Finance Bot** — a Telegram bot (Russian UI) for family expense tracking.

- **Repo:** /Users/kirillterskih/finance calculator
- **GitHub:** https://github.com/girlsmakemedrink/family-finance-bot
- **Production:** ubuntu@92.39.61.98 (Ubuntu 24.04, key-based SSH, also `ssh vpn` alias), systemd services `family-finance-bot` + `family-finance-admin-bot` under user `ubuntu` in `/home/ubuntu/family_finance_bot`. Host also runs a VPN stack (no conflict). Migrated from old server `root@46.173.28.74` on 2026-06-03.
- **Bot:** @family_finance_calculator_bot
- **Landing:** https://girlsmakemedrink.github.io/family-finance-bot/

## What's been done (Sprint 1 + Month 1–2 backend, shipped & deployed through 2026-05-28)

- **Analytics:** AnalyticsEvent model + /analytics admin command. Activation-funnel events instrumented: start, first_expense (button + text), expense_added, income_added, inline_expense, text_expense, family_created (via=auto on /start auto-family, via=manual on explicit create), family_joined, referral_join. D7/activation now measurable as new users arrive.
- **UX:** Main menu 11→6 + "More...", error CTAs with Home button, amount confirmation ≥10K, text expense discovery tip, post-join notification to family members
- **Growth:** Referral deep links (t.me/bot?start=ref_{id}), BotFather API setup on startup, GitHub SEO + v2.6.1 release, SEO landing page on GitHub Pages. **Referral loop was inbound-only (K-factor structurally stuck at 0) — fixed (PR #56):** "🎁 Пригласить друга" button in More menu + `/invite` command, both-sides +20-txn bonus enforced, referrer notified on join. NOT yet smoke-tested via the live Telegram UI.
- **"ты" form:** All 22 files standardized to informal "ты" (admin_bot.py intentionally left formal)
- **History-based categorization:** When user types "500 кофе", system checks what category they used for "кофе" before (per user, per family), falls back to CATEGORY_KEYWORDS only when no history. Zero-config, adapts through usage. (crud.get_category_id_from_history + text_parser.resolve_category_id)
- **Month 1–2 backend (all shipped):** guided onboarding, savings goals (+ shareable progress), budget limits (80%/100% push notifications), recurring transactions (auto-log monthly bills), in-bot feedback (thumbs-up/down), shareable summary cards (PR #49)
- **Rate limiter:** 20 req/60s; button-tap callback queries are now EXEMPT (PR #54) — only messages/commands count toward the budget, since a real user was tripping the limit during normal menu navigation. See `should_rate_limit(update)` in bot/utils/rate_limiter.py.
- **Tests:** 375 passing
- **Deployed to production**, bot running (latest deploy 2026-05-28: family_created analytics, PR #58)

## Tracking

Master plan: docs/PROJECT_PLAN.md (checkboxes, KPI dashboard, session log)
Sprint plans: docs/superpowers/plans/2026-05-27-stream-{a,b,c}-*.md

## What to do next

**The constraint is acquisition/activation, NOT features.** Real prod KPIs measured 2026-05-28 (read-only): ~4 active users, 2 power users = 99% of all expenses, K-factor=0, just-shipped features at ~0 adoption. All Sprint 1 + Month 1–2 backend features are DONE and the activation funnel is now fully instrumented. So building more backend (i18n, AI categorization) is premature against ~4 active users — don't default to it just because it's codeable.

**Start here (highest leverage, mostly needs you):**
1. **Manual distribution** — submit to bot directories (StoreBot, tgstat, tlgrm.ru; package prepared), then Habr article / Product Hunt / Reddit launch. This directly attacks the constraint. Can't be done in-session — needs you.
2. **Smoke-test the referral loop on prod** (PR #56 fix is deployed but unverified): tap "🎁 Пригласить друга", open the link from a 2nd account, confirm `referred_by` is set + referrer gets notified. Needs you (can't drive the live Telegram client in-session).
3. **Re-read `/analytics` on prod ~2026-06-04** (7 days after family_created instrumentation, PR #58) for the first real D7/activation numbers. WAU, D7, K-factor stay *unmeasured* until then — don't invent numbers.

**Codeable backend (only once acquisition is moving — pick by KPI):**
- **[MEDIUM] English translation + i18n infrastructure** — 3x addressable market (KPI: growth)
- **[MEDIUM] AI-assisted categorization** — beyond keyword/history matching (KPI: UX). Note: 23/39 prod categories are custom/idiosyncratic, so the existing history-based matcher already fits them better than generic AI would.

**Low priority:**
- Instrument remaining low-signal analytics event types (premium_limit_hit, premium_buy, scan_receipt). The activation-funnel events (start, first_expense, family_created, family_joined, referral_join, expense/income_added) are all done.

## Technical notes

- Use `python3` not `python` (pyenv)
- pytest asyncio_mode=auto — do NOT add @pytest.mark.asyncio
- Deploy: `ssh vpn "cd ~/family_finance_bot && git pull && source venv/bin/activate && alembic upgrade head && sudo systemctl restart family-finance-bot family-finance-admin-bot"` (`vpn` = `ubuntu@92.39.61.98`, key-based — no password needed; `ubuntu` has passwordless sudo). Prod runs **SQLite**, not Postgres. Daily DB backup via cron at 03:00 → `~/backups/family_finance/`. `pip install -r requirements.txt` before restart only when deps changed.
- Money is Decimal, never float
- Russian UI, HTML parse mode, strings in bot/utils/constants.py
- Read CLAUDE.md for full conventions
- Update docs/PROJECT_PLAN.md after each completed task
