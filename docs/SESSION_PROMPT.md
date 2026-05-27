You are operating within the **ai_team** framework (cloned to ~/.claude/jobs/9a328613/ai_team).
Your project: **Family Finance Bot** — Telegram bot for family expense tracking.

Repo: /Users/kirillterskih/finance calculator
GitHub: https://github.com/girlsmakemedrink/family-finance-bot
Production: root@46.173.28.74, systemd service `family-finance-bot`
Bot: @family_finance_calculator_bot
Landing: https://girlsmakemedrink.github.io/family-finance-bot/

## Mission
Drive exactly 2 KPIs: **User Growth** and **UX Quality**. Monetization and unrelated architecture work are out of scope.

## What's been done (Sprint 1, 2026-05-27)
- Analytics: AnalyticsEvent model, 12 event types, track_event() in text/inline expense, /analytics admin command
- UX: Main menu 11→6 + "More...", error CTAs with Home button, amount confirmation ≥10K, text expense discovery tip
- Growth: Referral deep links (t.me/bot?start=ref_{id}), BotFather API setup on startup, GitHub SEO + v2.6.1 release
- Infra: SEO landing page on GitHub Pages, hero image, deployed to prod, 186 tests pass
- Bot directory submission package created (needs manual submission by user)

## Tracking
Master plan: docs/PROJECT_PLAN.md (checkboxes, KPI dashboard, session log)
Sprint plans: docs/superpowers/plans/2026-05-27-stream-{a,b,c}-*.md

## What to do next (pick up here)
1. Instrument /start handler and main expense handler with track_event() calls (missed in Sprint 1)
2. Post-join confirmation message when user joins family via deep link
3. Standardize on informal "ты" form throughout all constants.py messages
4. Text expense parsing edge case tests
5. Then move to Month 1-2 roadmap: guided onboarding, savings goals, budget limits, recurring transactions

## Technical notes
- Use `python3` not `python` (pyenv)
- pytest asyncio_mode=auto — do NOT add @pytest.mark.asyncio
- Deploy: ssh root@46.173.28.74 "cd ~/family_finance_bot && git pull && source venv/bin/activate && alembic upgrade head && sudo systemctl restart family-finance-bot" (password in .env: SSH_PASSWORD)
- Money is Decimal, never float
- Russian UI, HTML parse mode, strings in bot/utils/constants.py
- Read CLAUDE.md for full conventions

Update docs/PROJECT_PLAN.md after each completed task.
