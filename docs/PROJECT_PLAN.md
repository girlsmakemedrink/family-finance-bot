# Project Plan — Family Finance Bot

## Resume here
- **Roadmap position:** Session 1 complete — audit done, plans written, Sprint 1 actions defined
- **User growth:** Unknown (no analytics). GitHub: 1 star, 0 forks. Zero external distribution.
- **UX health:** Onboarding is strong (auto-family, text expense tip). Main menu overloaded (11 buttons). Error UX is generic. No recovery flows.
- **Next action:** Execute Sprint 1 — start with analytics instrumentation (Task 1) and main menu UX simplification (Task 2) in parallel
- **Open questions:** (1) Is there a staging bot for testing UX changes? (2) Current active user count from production DB? (3) Budget for Telegram Stars promotion?

---

## Metadata
- Last updated: 2026-05-27
- Status: Audit complete, Sprint 1 ready to execute
- Active agents: Designer (UX owner), Market Researcher (Growth owner), Product Manager, Backend Developer, QA Engineer, DevOps

## KPI Dashboard

### USER GROWTH
- Total users: Unknown (no telemetry)
- WAU: Unknown
- D7 retention: Unknown
- Top acquisition channel: None active (bot not listed anywhere)
- K-factor: Unknown (no referral tracking)
- GitHub stars: 1
- Bot directory listings: 0

### UX HEALTH
- Onboarding completion: Estimated high (auto-family removes friction)
- Time-to-first-value: ~10 seconds (type "500 кофе" after /start)
- Top drop-off point: Unknown (no analytics), suspected: main menu overwhelm
- Main menu buttons: 11 (target: 6)
- Error recovery flows: 0 (target: all errors have a recovery CTA)
- Open UX experiments: 0

---

## Master Task List

### Sprint 1 (Weeks 1–2)

- [ ] [CRITICAL] [DevOps+Backend] [KPI: both] Add basic analytics: track /start, first expense, D1/D7 return, inline usage, referral joins
      Status: not started
      Target impact: Enable all KPI measurement
      Notes: Without this, every other metric is unmeasurable

- [ ] [CRITICAL] [Designer] [KPI: UX] Simplify main menu — 2-tier layout (daily actions top, rare actions in "More...")
      Status: not started
      Target impact: −40% cognitive load, reduce 11→6 visible buttons

- [ ] [CRITICAL] [Market Researcher] [KPI: growth] Set bot description + commands programmatically via BotFather API on startup
      Status: not started
      Target impact: Every new visitor sees feature list; prerequisite for directory listings

- [ ] [HIGH] [Designer] [KPI: UX] Rewrite all error messages to be context-specific with recovery CTAs
      Status: not started
      Target impact: −50% error-state drop-off

- [ ] [HIGH] [Backend] [KPI: UX] Add large amount confirmation (>10,000) before saving
      Status: not started
      Target impact: Prevent typo-driven trust loss

- [ ] [HIGH] [Market Researcher] [KPI: growth] Submit to Telegram bot directories (StoreBot, BotList, tlgrm.ru, tgstat)
      Status: not started
      Target impact: +100 first organic users

- [ ] [HIGH] [Market Researcher] [KPI: growth] Create SEO landing page (GitHub Pages or simple HTML)
      Status: not started
      Target impact: Capture search traffic for "семейный бюджет телеграм бот"

- [ ] [HIGH] [Backend+Designer] [KPI: growth] Implement referral deep links (t.me/BOT?start=ref_{user_id}) with +20 transaction bonus
      Status: not started
      Target impact: K-factor >0.3, viral loop activated

- [ ] [MEDIUM] [Designer] [KPI: UX] Add post-join confirmation message when user joins family via deep link
      Status: not started
      Target impact: Trust + confirmation, reduce "did it work?" confusion

- [ ] [MEDIUM] [Designer] [KPI: UX] Surface text expense feature more prominently (persistent hint after first button-based expense)
      Status: not started
      Target impact: 2x text expense adoption, faster daily usage

- [ ] [MEDIUM] [Backend] [KPI: growth] Add shareable summary cards (monthly spending image for Telegram/Instagram stories)
      Status: not started
      Target impact: Organic social sharing, brand awareness

- [ ] [MEDIUM] [Market Researcher] [KPI: growth] GitHub SEO: description, topics, social preview, embed demo GIF, v0.3.0 Release
      Status: not started
      Target impact: Appear in GitHub search, 50+ stars

- [ ] [LOW] [Designer] [KPI: UX] Fix formality inconsistency — standardize on informal "ты" form throughout
      Status: not started
      Target impact: Consistent brand voice

- [ ] [LOW] [QA] [KPI: UX] Add tests for text expense parsing edge cases (fuzzy matching, multi-word descriptions)
      Status: not started
      Target impact: Reduce incorrect categorization

### Month 1–2

- [ ] [HIGH] [Designer+Backend] [KPI: UX] Rebuild onboarding with guided first-expense flow and "wow moment"
      Status: not started
      Target impact: Time-to-first-value <30 sec, activation rate >80%

- [ ] [HIGH] [Backend] [KPI: growth] Implement savings goals with progress sharing
      Status: not started
      Target impact: Retention loop + shareable content

- [ ] [HIGH] [Market Researcher] [KPI: growth] Habr article: "Как мы сделали семейный бот для бюджета в Telegram"
      Status: not started
      Target impact: 200+ GitHub stars, 500+ bot users

- [ ] [HIGH] [Market Researcher] [KPI: growth] Product Hunt / Reddit launch
      Status: not started
      Target impact: 1000+ visitors, 200+ users

- [ ] [MEDIUM] [Backend] [KPI: UX] Add budget limits with 80%/100% push notifications
      Status: not started
      Target impact: Behavior change tool, retention driver

- [ ] [MEDIUM] [Backend] [KPI: UX] Add recurring transactions (auto-log monthly bills)
      Status: not started
      Target impact: −30% manual entry, reduced churn

- [ ] [MEDIUM] [Designer] [KPI: UX] In-bot feedback: thumbs-up/down after key actions, monthly NPS micro-survey
      Status: not started
      Target impact: Continuous UX signal

### Quarter

- [ ] [HIGH] [Market Researcher] [KPI: growth] Activate Telegram finance channel partnerships
      Status: not started
      Target impact: 1000+ users from channel mentions

- [ ] [MEDIUM] [Backend] [KPI: growth] English translation + i18n infrastructure
      Status: not started
      Target impact: 3x addressable market

- [ ] [MEDIUM] [Market Researcher] [KPI: growth] Community Telegram channel + public roadmap voting
      Status: not started
      Target impact: Retention + word of mouth

### 6+ Months

- [ ] [MEDIUM] [Backend] [KPI: UX] AI-assisted categorization (beyond keyword matching)
      Status: not started
      Target impact: 80% auto-categorization rate

- [ ] [MEDIUM] [Market Researcher] [KPI: growth] Ambassador program for finance bloggers
      Status: not started
      Target impact: Sustained organic growth channel

---

## Session Log

### Session 2026-05-27
- **Worked on:** Full audit of codebase from UX and growth perspectives. Bootstrapped ai_team framework. Created PROJECT_PLAN.md. Saved reusable prompt template to ai_team.
- **Completed:** Step 0 (bootstrap), Step 1 (locate), Step 2 (engage), Step 3 (audit), Steps 4-5 (plans), Step 6 (roadmap), Step 7 (this file)
- **KPIs moved:** Baseline established (both KPIs were unmeasured → now have concrete audit findings and targets)
- **Decisions:**
  - Engaged 6 of 10 ai_team agents (dropped Architect, Frontend Developer, SRE — not KPI-relevant)
  - Designer is UX KPI owner; Market Researcher is Growth KPI owner
  - Proposed no new agents — existing roles cover both KPIs
  - Analytics instrumentation is the #1 priority (can't improve what you can't measure)
- **Blockers:** No production user count available. No staging bot for UX testing.
- **Next concrete step:** Execute Sprint 1 Task 1 (analytics) and Task 2 (main menu simplification) in parallel
