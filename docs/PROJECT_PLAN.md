# Project Plan — Family Finance Bot

## Resume here
- **Roadmap position:** Sprint 1 + all Month 1–2 backend features complete & deployed. Shareable summary cards also shipped (PR #49). Remaining roadmap work is growth/marketing (manual) plus optional backend features (i18n, AI categorization).
- **User growth:** Analytics: 7/12 event types instrumented. GitHub SEO + v2.6.1 release live. Referral deep links active. 10 users with daily digest. Needs: bot directory submissions (package ready).
- **UX health:** Menu 11→6. Error CTAs. Amount confirmation. Text expense discovery tip. Post-join notification. "ты" form everywhere. History-based category matching (zero-config, adapts per user). Savings goals, budget limits, recurring transactions, in-bot feedback, shareable summary cards all shipped. Rate limiter at 20 req/60s + now test-covered (PR #52 merged & deployed 2026-05-28) — but a real prod user (425739206) still trips it during normal button navigation, so 20 was confirmed insufficient — fixed in PR #54 by exempting button-tap callbacks from the limiter (only messages/commands now count).
- **Tests:** 362 passing.
- **Next action:** Measured real prod KPIs 2026-05-28 (read-only): ~4 active users / 2 power users, K-factor=0, new features ~0 adoption → **features are not the constraint, acquisition is.** Verified the referral loop and found it was inbound-only (no share-link UI). **Fixed + shipped** (share button + `/invite`, both-sides bonus enforced, referrer notification; +8 tests) — PR #56 merged (`204cd2e`) + deployed to prod 2026-05-28 18:33 UTC. Then **closed the activation-analytics gaps**: `first_expense` was already wired (plan was stale); newly instrumented `family_created` in both creation paths (`via=auto` on /start auto-family, `via=manual` on explicit create) so D7/activation become measurable as new users arrive (+3 tests, 375 passing). Next: drive manual distribution (bot directories — package ready, launches); re-read `/analytics` in ~7 days for first D7 read.
- **Open questions:** Bot directory submissions, landing page, Habr/Product Hunt launches need manual action by user.

---

## Metadata
- Last updated: 2026-05-28
- Status: Sprint 1 + Month 1–2 backend features shipped & deployed. Remaining: growth/distribution (manual) + optional backend features.
- Active agents: Designer (UX owner), Market Researcher (Growth owner), Product Manager, Backend Developer, QA Engineer, DevOps

## KPI Dashboard

### USER GROWTH (measured from prod 2026-05-28, read-only)
- Total users: 11 registered — but ~7 effectively inactive (≤7 expenses lifetime)
- WAU: ~4 (60 expenses in last 7d) | MAU: ~4 (89 in 30d). Computed from `expenses.created_at` (analytics table only ~1 day old, so its WAU=3 is not yet meaningful)
- Active base reality: 2 power users (user 3: 841 expenses, user 4: 265) = 99% of 1117 lifetime expenses
- D7 retention: not yet computable (AnalyticsEvent instrumented 2026-05-27; need 7+ days)
- Top acquisition channel: GitHub (description + topics + release set)
- K-factor: **0** — ROOT CAUSE: the referral loop was inbound-only (no share-link UI, no referrer notification, bonus unenforced). FIX shipped: share-link button + `/invite`, both-sides bonus enforced against the 50-txn limit, referrer notification (PR #56 merged `204cd2e` + deployed to prod 2026-05-28 18:33 UTC, service healthy, no migration). K-factor now re-measurable as real users get + share links.
- New-feature adoption: savings_goals=0, recurring=0, budget_limits≈1 (discovery problem)
- GitHub stars: 1 (SEO optimized — description, 8 topics, v2.6.1 release)
- Bot directory listings: 0 (TODO: submit to StoreBot, tgstat, tlgrm.ru)

### UX HEALTH
- Onboarding completion: Estimated high (auto-family removes friction)
- Time-to-first-value: ~10 seconds (type "500 кофе" after /start)
- Top drop-off point: Unknown (analytics pending deploy)
- Main menu buttons: 6 + "More..." submenu ✅ (was 11)
- Error recovery flows: All errors now have Home button CTA ✅ (was 0)
- Amount confirmation: Active for amounts ≥10,000 ✅
- Text expense discovery: Tip shown after first button expense ✅
- Open UX experiments: 0

---

## Master Task List

### Sprint 1 (Weeks 1–2)

- [x] [CRITICAL] [DevOps+Backend] [KPI: both] Add basic analytics: track /start, first expense, D1/D7 return, inline usage, referral joins
      Status: done | Completed: 2026-05-27
      Target impact: Enable all KPI measurement
      Actual impact: AnalyticsEvent model + 12 event types + /analytics admin command. 5 tests.

- [x] [CRITICAL] [Designer] [KPI: UX] Simplify main menu — 2-tier layout (daily actions top, rare actions in "More...")
      Status: done | Completed: 2026-05-27
      Target impact: −40% cognitive load, reduce 11→6 visible buttons

- [x] [CRITICAL] [Market Researcher] [KPI: growth] Set bot description + commands programmatically via BotFather API on startup
      Status: done | Completed: 2026-05-27
      Target impact: Every new visitor sees feature list; prerequisite for directory listings

- [x] [HIGH] [Designer] [KPI: UX] Rewrite all error messages to be context-specific with recovery CTAs
      Status: done | Completed: 2026-05-27
      Target impact: −50% error-state drop-off

- [x] [HIGH] [Backend] [KPI: UX] Add large amount confirmation (>10,000) before saving
      Status: done | Completed: 2026-05-27
      Target impact: Prevent typo-driven trust loss

- [ ] [HIGH] [Market Researcher] [KPI: growth] Submit to Telegram bot directories (StoreBot, BotList, tlgrm.ru, tgstat)
      Status: not started
      Target impact: +100 first organic users

- [ ] [HIGH] [Market Researcher] [KPI: growth] Create SEO landing page (GitHub Pages or simple HTML)
      Status: not started
      Target impact: Capture search traffic for "семейный бюджет телеграм бот"

- [x] [HIGH] [Backend+Designer] [KPI: growth] Implement referral deep links (t.me/BOT?start=ref_{user_id}) with +20 transaction bonus
      Status: done | Completed: 2026-05-27
      Target impact: K-factor >0.3, viral loop activated

- [x] [MEDIUM] [Designer] [KPI: UX] Add post-join confirmation message when user joins family via deep link
      Status: done | Completed: 2026-05-27
      Target impact: Trust + confirmation, reduce "did it work?" confusion

- [x] [MEDIUM] [Designer] [KPI: UX] Surface text expense feature more prominently (persistent hint after first button-based expense)
      Status: done | Completed: 2026-05-27
      Target impact: 2x text expense adoption, faster daily usage

- [x] [MEDIUM] [Backend] [KPI: growth] Add shareable summary cards (monthly spending image for Telegram/Instagram stories)
      Status: done | Completed: 2026-05-28
      Target impact: Organic social sharing, brand awareness
      Actual impact: summary_card.py + share-card button in /stats + attached to monthly summary (PR #49)

- [x] [MEDIUM] [Market Researcher] [KPI: growth] GitHub SEO: description, topics, social preview, embed demo GIF, v2.6.1 Release
      Status: done | Completed: 2026-05-27
      Target impact: Appear in GitHub search, 50+ stars

- [x] [LOW] [Designer] [KPI: UX] Fix formality inconsistency — standardize on informal "ты" form throughout
      Status: done | Completed: 2026-05-27
      Target impact: Consistent brand voice

- [x] [LOW] [QA] [KPI: UX] Add tests for text expense parsing edge cases (fuzzy matching, multi-word descriptions)
      Status: done | Completed: 2026-05-27
      Target impact: Reduce incorrect categorization

### Month 1–2

- [x] [HIGH] [Designer+Backend] [KPI: UX] Rebuild onboarding with guided first-expense flow and "wow moment"
      Status: DONE (2026-05-27)
      Target impact: Time-to-first-value <30 sec, activation rate >80%

- [x] [HIGH] [Backend] [KPI: growth] Implement savings goals with progress sharing
      Status: DONE (2026-05-27)
      Target impact: Retention loop + shareable content

- [ ] [HIGH] [Market Researcher] [KPI: growth] Habr article: "Как мы сделали семейный бот для бюджета в Telegram"
      Status: not started
      Target impact: 200+ GitHub stars, 500+ bot users

- [ ] [HIGH] [Market Researcher] [KPI: growth] Product Hunt / Reddit launch
      Status: not started
      Target impact: 1000+ visitors, 200+ users

- [x] [MEDIUM] [Backend] [KPI: UX] Add budget limits with 80%/100% push notifications
      Status: DONE (2026-05-27)
      Target impact: Behavior change tool, retention driver

- [x] [MEDIUM] [Backend] [KPI: UX] Add recurring transactions (auto-log monthly bills)
      Status: DONE (2026-05-28)
      Target impact: −30% manual entry, reduced churn

- [x] [MEDIUM] [Designer] [KPI: UX] In-bot feedback: thumbs-up/down after key milestones
      Status: DONE (2026-05-28)
      Target impact: Continuous UX signal

- [x] [HIGH] [Backend+QA] [KPI: UX] Raise rate-limit budget 10→20 req/60s + add regression tests
      Status: done | Completed: 2026-05-28
      Target impact: Remove rate-limit dead-ends for active users (real prod user hit the cap during normal button navigation)
      Actual impact: tests/test_rate_limiter.py (7 tests; limiter had zero coverage) + plan reconciliation. PR #52 merged & deployed 2026-05-28. NOTE: the 10→20 value was already on main via ab45d81 — this PR delivered test coverage, not the value bump.
      Notes: 20/60s confirmed INSUFFICIENT — user 425739206 tripped the limiter twice on 2026-05-28 (16:08 reset 41s, 16:18 reset 33s) at limit 20. See follow-up task below.

- [x] [HIGH] [Backend+Designer] [KPI: UX] Reduce rate-limit friction for active users (real user trips it at 20/60s)
      Status: done | Completed: 2026-05-28
      Target impact: Zero rate-limit dead-ends during normal navigation
      Actual impact: should_rate_limit(update) exempts callback-query (button-tap) updates from the limiter in bot/__init__.py `_rate_limit_check`; only messages + commands (the real spam vector) count. +2 tests. PR #54.
      Notes: Evidence that drove the fix — user 425739206 tripped at 20 twice on 2026-05-28 (16:08, 16:18).

- [x] [HIGH] [Backend] [KPI: growth] Fix referral loop — it was inbound-only (K-factor structurally stuck at 0)
      Status: done (PR #56 merged `204cd2e` + deployed to prod 2026-05-28 18:33 UTC) | Completed: 2026-05-28
      Target impact: Activate the viral loop — users can finally obtain + share a referral link
      Actual impact: Root cause verified — only the inbound `?start=ref_{id}` parser existed; `MSG_SHARE_REFERRAL`/`MSG_REFERRAL_BONUS_GRANTED` were dead code and the +20 bonus was never enforced. Added: "🎁 Пригласить друга" button in More menu + `/invite` command (bot/handlers/referral.py), both-sides bonus now enforced in premium.check_transaction_limit, referrer notification on join. +8 tests (372 passing). KNOWN LIMITATION: bonus is a boolean flag → does not stack across multiple referrals.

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

### Session 2026-05-27 (Part 1 — Audit & Planning)
- **Worked on:** Full audit of codebase from UX and growth perspectives. Bootstrapped ai_team framework. Created PROJECT_PLAN.md. Saved reusable prompt template to ai_team.
- **Completed:** Step 0 (bootstrap), Step 1 (locate), Step 2 (engage), Step 3 (audit), Steps 4-5 (plans), Step 6 (roadmap), Step 7 (this file)
- **KPIs moved:** Baseline established (both KPIs were unmeasured → now have concrete audit findings and targets)
- **Decisions:**
  - Engaged 6 of 10 ai_team agents (dropped Architect, Frontend Developer, SRE — not KPI-relevant)
  - Designer is UX KPI owner; Market Researcher is Growth KPI owner
  - Proposed no new agents — existing roles cover both KPIs
  - Analytics instrumentation is the #1 priority (can't improve what you can't measure)

### Session 2026-05-27 (Part 2 — Sprint 1 Execution)
- **Worked on:** Executed 3 streams in parallel via subagents
- **Completed:**
  - Stream A: Analytics — AnalyticsEvent model + migration, analytics.py module, instrumented text/inline expense handlers, /analytics admin command (commits 823df78..70d5f0e)
  - Stream B: UX — Main menu 11→6 + "More...", error CTAs, amount confirmation ≥10K, text expense tip (commit a9e5800)
  - Stream C: Growth — referred_by + referral_bonus_granted fields, referral deep links, BotFather API setup, GitHub SEO + v2.6.1 release (commit 66347ce)
- **KPIs moved:**
  - User growth: 0 → analytics instrumented, referral links active, GitHub SEO live, v2.6.1 release published
  - UX: Main menu 11→6, error dead-ends→0, amount confirmation added, text expense discovery added
- **All 186 tests pass**
- **Blockers:** Need to deploy to production. Bot directories not yet submitted.
- **Next concrete step:** (1) Push + deploy to prod, (2) Submit to bot directories, (3) Create landing page

### Session 2026-05-27 (Part 3 — Analytics & Deep Link UX)
- **Worked on:** Completed missing analytics instrumentation and deep link join notification
- **Completed:**
  - Added track_event(EVENT_START) in /start handler (new + returning users, command + callback)
  - Added track_event(EVENT_FAMILY_JOINED) when user joins family via deep link
  - Added track_event(EVENT_REFERRAL_JOIN) when referral link is successfully processed
  - Added track_event(EVENT_EXPENSE_ADDED) in button-based expense handler (expenses.py)
  - Added track_event(EVENT_INCOME_ADDED) in button-based income handler (incomes.py)
  - Added notify_member_joined_family() — notifies existing family members when someone joins via deep link
  - Added MSG_FAMILY_MEMBER_JOINED_NOTIFICATION constant
  - 5 new tests (3 analytics event tests + 2 join notification tests), 191 total pass
- **KPIs moved:**
  - Analytics: 2/12 event types tracked → 7/12 tracked (start, text_expense, inline_expense, expense_added, income_added, family_joined, referral_join)
  - UX: Family members now get notified when someone joins their family via deep link
- **Next concrete step:** (1) Text expense parsing edge case tests, (2) Deploy

### Session 2026-05-27 (Part 4 — "ты" Form Standardization)
- **Worked on:** Standardized all user-facing Russian strings from formal "вы" to informal "ты" form
- **Completed:**
  - constants.py: ~30 string edits (pronouns, imperatives, possessives)
  - 15 handler files updated in parallel via subagents: edit_delete, family, family_settings, expenses, incomes, categories, quick_expense, search, screenshot, statistics, detailed_reports, settings, help, recent_operations, middleware, errors
  - Utility files: rate_limiter.py, message_utils.py, bot/__init__.py, scheduler.py
  - Final sweep caught and fixed remaining missed forms
  - Only admin_bot.py left with formal forms (intentional — admin panel uses formal register)
  - 191 tests pass, no regressions
- **KPIs moved:**
  - UX: Consistent informal "ты" brand voice across all user-facing strings
- **Next concrete step:** (1) Text expense parsing edge case tests, (2) Deploy

### Session 2026-05-28 (Rate-limit fix)
- **Worked on:** Resumed ai_team session. Reconciled stale plan (shareable summary cards were already shipped via PR #49 but plan listed them as the next action). Investigated live prod rate-limit trips.
- **Completed:**
  - Confirmed root cause: the global `TypeHandler(type=object)` in `group=-2` counts *every* update — including each inline button tap — against the per-user budget; a real prod user (id 425739206) hit the 10/60s cap during normal navigation.
  - Shipped rate-limit budget 10→20 (commit ab45d81, pre-existing on branch) and added `tests/test_rate_limiter.py` (7 tests — the limiter previously had zero coverage).
  - Opened PR #52 → main; verified base=main; full suite green (362 passed).
- **KPIs moved:** UX — rate-limit dead-ends for active users reduced (pending merge+deploy). Tests 335 → 362.
- **Decisions and rationale:** Shipped the committed 10→20 mitigation rather than expanding scope (user chose "smallest scope" option). Flagged a follow-up (raise to ~30 or exempt button-tap callbacks) since text/command spam is the real abuse vector, not navigation.
- **Blockers:** PR #52 awaiting merge. Prod deploy not done — high-blast-radius (restart prod systemd service); confirm before deploying.
- **Next concrete step:** Merge PR #52 + deploy to prod; then choose next backend feature (i18n vs AI-assisted categorization).
- **Update (post-deploy):** PR #52 squash-merged to main (9b71003) and deployed to prod 16:36 UTC (service healthy, no errors). Verification surfaced that f9d1efb already had max_requests=20, so this PR delivered test coverage + plan reconciliation, not the value bump. Journal confirms user 425739206 tripped the limiter at 20/60s twice today (16:08, 16:18) → 20 is insufficient. Real UX fix (exempt button-tap callbacks / raise budget) DEFERRED by user; logged as a HIGH follow-up task.

### Session 2026-05-28 (KPI measurement — read-only prod query)
- **Worked on:** User asked to measure real KPIs before choosing the next backend feature (i18n vs AI categorization). Queried prod SQLite read-only over SSH (`?mode=ro`, python3 — no sqlite3 CLI on prod, no writes, no restart).
- **Findings (see KPI Dashboard above + memory `project_prod_kpi_reality.md`):**
  - Active base ~4 users, **2 power users = 99% of 1117 lifetime expenses**. 11 registered, ~7 inactive.
  - **K-factor = 0** (0 referral joins despite live loop). Just-shipped features ~0 adoption (goals/recurring=0, budgets≈1).
  - AnalyticsEvent table only ~1 day old → D7 not yet computable; used `expenses.created_at` for true recency.
  - Categorization: 23/39 categories are custom/idiosyncratic — history-based matcher already fits these better than generic AI would.
- **Decision/rationale:** Data reverses the "build i18n or AI categorization next" framing. With ~4 active users and zero viral acquisition, both are premature — **acquisition/activation is the constraint**, which is manual distribution work. Recommended: verify referral loop, instrument first_expense/family_created, drive bot-directory/launch work. Awaiting user pick.
- **Blockers:** Distribution tasks (directories, launches) need manual action by user.
- **Next concrete step:** User to choose: (1) verify/fix referral loop, (2) close activation-analytics gaps, (3) prep distribution package, or (4) build i18n anyway.

### Session 2026-05-28 (Fix referral loop — it was inbound-only)
- **Worked on:** User chose to verify the referral loop (K-factor=0). Systematic debugging confirmed root cause; then built the full fix (TDD) on branch `feat/referral-loop-outbound`.
- **Root cause:** Loop was **inbound-only**. `start.py:_handle_referral_link` correctly parses `?start=ref_{id}`, but nothing generated/surfaced a referral link — `MSG_SHARE_REFERRAL` and `MSG_REFERRAL_BONUS_GRANTED` were dead code, and `premium.check_transaction_limit` never consulted `referral_bonus_granted`, so the +20 reward did nothing. Users literally could not obtain a link → K=0 was structural, not low adoption. (Contrast: family-invite path is fully wired — explains 11 members / 10 families.)
- **Fix:** (1) `bot/handlers/referral.py` — "🎁 Пригласить друга" More-menu button (`share_referral`) + `/invite` command, builds `?start=ref_{user.id}` via new `helpers.build_referral_link`. (2) `_handle_referral_link` now grants the bonus to BOTH sides + returns the referrer; dispatch notifies the referrer via new `helpers.notify_referrer` (`MSG_REFERRAL_BONUS_GRANTED`). (3) `check_transaction_limit` adds `REFERRAL_BONUS_TRANSACTIONS` to the 50-txn ceiling when granted. (4) Wired command + callback in `bot/__init__.py`; button in `keyboards.get_more_menu_keyboard`.
- **Tests:** +8 (build_referral_link, both-sides bonus, notify_referrer success+swallow, both handlers render link, bonus extends limit, More-menu button present). Full suite 364 → **372 passing**. flake8 clean on new code.
- **Known limitation:** bonus is a boolean flag → does not stack across multiple referrals (would need a counter column + migration).
- **Blockers:** none. No schema change (columns already exist), so no migration needed.
- **Next concrete step:** close activation-analytics gaps (first_expense, family_created) and drive distribution.
- **Update (post-deploy):** PR #56 squash-merged to main (`204cd2e`); CI green (lint/test/typecheck/docker). Deployed to prod 2026-05-28 18:33 UTC — `git pull --ff-only`, `alembic upgrade head` (no migration ran), `systemctl restart family-finance-bot`; service `active (running)`, clean startup ("Bot is running"), no errors. NOT yet smoke-tested via the live Telegram UI (can't drive the client) — recommend a manual end-to-end check: tap "🎁 Пригласить друга", open the link from a 2nd account, confirm `referred_by` set + referrer notified.

### Session 2026-05-28 (Close activation-analytics gaps — family_created)
- **Worked on:** User chose to close the activation-analytics gaps so D7/activation become measurable. Goal: instrument `first_expense` + `family_created`.
- **Finding:** `first_expense` was **already fully instrumented** (button path in `expenses.py` + both paths in `text_expense.py`, all with `via` metadata) — the SESSION_PROMPT/plan "remaining 5/12" list was stale on this. Only `family_created` was genuinely missing (constant defined, never emitted — dead like the referral consts were).
- **Fix (TDD):** Instrumented `EVENT_FAMILY_CREATED` at both creation sites, inside the testable helper functions so the wiring is covered: `start.py:_get_or_create_user_with_family` (auto-family on first /start, `metadata={"family_id","via":"auto"}`) and `family.py:_create_family_in_db` (explicit user-created family, `via":"manual"`). Mirrors the existing `via` convention (first_expense `button`/`text`, family_joined `deep_link`). track_event uses `session.add` before the existing commit — same transaction, no extra commit, no migration (AnalyticsEvent table already exists).
- **Tests:** +3 in `tests/test_onboarding.py::TestFamilyCreatedAnalytics` (auto path emits via=auto, existing user emits nothing, manual path emits via=manual) — RED verified (NoResultFound) before GREEN. Full suite 372 → **375 passing**. flake8 + black clean.
- **Decision/rationale:** Tracked BOTH paths with distinguishing `via` rather than only the manual one — auto-family fires for ~every new user (≈EVENT_START population) but the `via` split lets the analyst filter intentional (`manual`) creation while keeping total-family counts complete. Cost is one extra row per new user, negligible.
- **Blockers:** none. No schema change → no migration.
- **Next concrete step:** drive manual distribution (bot directories — package ready); re-read `/analytics` on prod in ~7 days for the first real D7 number. Still pending from prior session: manual smoke-test of the referral loop via live Telegram UI.
