# Family Finance Bot — Comprehensive Audit & Growth Strategy

> **Date:** 2026-05-27
> **Repository:** https://github.com/girlsmakemedrink/family-finance-bot
> **Audited by:** AI development team (7 specialized sub-agents)

---

## Executive Summary

1. **Active but stalled MVP.** The bot (v0.3.0, ~22.5K LOC Python) has solid core functionality — family groups, expense/income tracking, statistics with charts, HTML reports — but the last meaningful feature commit was 2026-03-22 and critical table-stakes features (edit/delete transactions) are missing.
2. **Critical Dockerfile bug.** The multi-stage build copies packages to `/root/.local` then switches to `botuser` who can't read that path — the Docker image is broken out of the box.
3. **Zero CI/CD.** No GitHub Actions, no linting gate, no automated tests on push. The claimed ">70% coverage" is contradicted by analysis showing ~5-10% actual coverage (40 tests for 20K LOC).
4. **God-modules are the #1 tech debt.** `crud.py` (3,364 lines, 55 functions) and `expenses.py` (2,167 lines) need splitting; there's an active bug where a commented-out function body executes as module-level code.
5. **Invisible on GitHub.** Empty description, no topics, no social preview, placeholder URLs in README, no releases. The demo GIF exists in `assets/` but isn't shown anywhere.
6. **Product gap vs competitors.** No transaction editing, no budgets/limits, no recurring payments, no solo-user mode, Russian-only. The unique differentiator — native multi-user family collaboration with invite codes in a self-hostable bot — is real but under-marketed.
7. **Clear growth path.** Fix the Docker bug + add CI in week 1, ship edit/delete + GitHub SEO in week 2, publish on Habr/Reddit in week 3 — this sequence gets the project from 1 star to community traction within a quarter.

---

## Step 1: Repository Snapshot

| Field | Value |
|-------|-------|
| **Repository** | https://github.com/girlsmakemedrink/family-finance-bot |
| **Default branch** | `development` |
| **Latest commit** | `6fdd2baf` — 2026-03-22 (v2.5.1) |
| **Last push** | 2026-05-26 |
| **Codebase** | 58 Python files, ~22,500 lines |
| **Tests** | 3 files, ~1,032 lines, 40 test functions |
| **Stack** | Python 3.11+, python-telegram-bot 21.1+, SQLAlchemy 2.x async, Alembic, aiosqlite/PostgreSQL 15, Docker |
| **CI/CD** | None |
| **License** | MIT |
| **Status** | Active MVP, v0.3.0 |

---

## Step 2: Sub-Agent Assignments

| Role | Scope | Status |
|------|-------|--------|
| **Code Reviewer / Tech Lead** | Architecture, code quality, design patterns, tech debt, security, performance, error handling | Done |
| **QA Engineer** | Test coverage, test quality, missing tests, edge cases, testing strategy | Done |
| **DevOps Engineer** | CI/CD, Docker, deployment, monitoring, logging, backups, secrets | Done |
| **Product Manager** | Features, competitors, audience, monetization, user journey | Done |
| **UX / Bot Conversation Designer** | Dialogue flows, onboarding, keyboards, navigation, error messages | Done |
| **Marketing / Growth Specialist** | GitHub SEO, acquisition channels, content marketing, community, differentiation | Done |
| **Tech Writer** | README, documentation quality, redundancy, completeness, i18n | Done |

---

## Step 3: What Can Be Improved

### 3.1 Code Reviewer / Tech Lead

**Current state.** Reasonable layered architecture (models -> CRUD -> handlers -> utils). Clean naming, good docstrings, well-structured ConversationHandlers with dataclass state objects. SQLAlchemy ORM used throughout (low SQL injection risk). Good DB indexes on composite keys.

**Issues:**

| Priority | Issue |
|----------|-------|
| CRITICAL | **God-module `crud.py`** — 3,364 lines, 55 functions. Zero domain decomposition: user, family, category, expense, income, statistics, templates, search all in one file. Three near-identical 150-line report functions. |
| CRITICAL | **Active bug in `expenses.py:1962`** — commented-out function signature but the body remains uncommented, executing as module-level code. |
| HIGH | **God-handler `expenses.py`** — 2,167 lines mixing add/view/family-view/pagination/export/builders/conversation wiring in a single file. |
| HIGH | **~160 lines of commented-out code in `bot/__init__.py`** (lines 73-236) — dead handler registrations. |
| HIGH | **Rate limiter defined but never wired.** `rate_limit_decorator` exists in `rate_limiter.py` but grep shows zero usage across all handlers. Every command is unthrottled. |
| HIGH | **N+1 queries in statistics.** `get_detailed_statistics` fetches category aggregates then loops per-category with separate queries. 20 categories = 21 round-trips. |
| HIGH | **`admin_bot.py` LIKE injection.** Search uses `ilike(f"%{query_text}%")` with unescaped wildcards — `%` or `_` from user input triggers full-table scans. |
| MEDIUM | **`admin_bot.py` logs DATABASE_URL** which may contain credentials in PostgreSQL mode. |
| MEDIUM | **Duplicate query logic.** `admin_bot.py` writes raw `select()` queries instead of reusing the CRUD layer. |
| MEDIUM | **Middleware declared but never wired.** `performance_logging_middleware` and `user_context_middleware` are dead code. |
| LOW | f-string logging everywhere (formatting cost even when log level suppresses the message). |

**Recommendations:**
1. Fix the `expenses.py:1962` bug immediately (delete the dangling code).
2. Split `crud.py` into `crud/users.py`, `crud/families.py`, `crud/expenses.py`, `crud/incomes.py`, `crud/statistics.py`.
3. Split `expenses.py` into `add_expense.py`, `view_expenses.py`, `family_expenses.py`.
4. Wire the rate limiter to all command handlers.
5. Refactor N+1 statistics queries into single queries with JOINs or subqueries.
6. Delete all commented-out code blocks.

---

### 3.2 QA Engineer

**Current state.** 40 tests across 3 files. `conftest.py` is well-structured with 10 async fixtures using in-memory SQLite. Tests cover 12 of 62 CRUD functions (19%) and ~6 of ~200 handler functions (3%).

**Issues:**

| Priority | Issue |
|----------|-------|
| CRITICAL | **Claimed >70% coverage is false.** Realistic estimate: 5-10%. TESTING_GUIDE.md internally admits 19%. No coverage report artifact exists. |
| CRITICAL | **`admin_bot.py` (834 lines, 25 functions) has zero tests** — this is security-sensitive admin interface code. |
| HIGH | **50 of 62 CRUD functions untested**, including all statistics, reporting, search, income CRUD, category mutations, template operations — the financial calculation core. |
| HIGH | **Zero tests for the income flow** — `incomes.py` (627 lines, 13 functions). Income/expense imbalance means financial reports could silently break. |
| HIGH | **Expense handlers: 4 tests for 31 functions.** Pagination, category creation mid-flow, and the conversation state machine are untested. |
| MEDIUM | **Weak assertions.** Multiple tests only check `reply_text.assert_called()` without verifying content. `test_error_handler` asserts `True` — a literal no-op. |
| MEDIUM | **No concurrency test for family join.** `join_family_code` does read-then-write without locking — race condition risk for duplicate `FamilyMember` rows. |
| MEDIUM | **SQLite vs PostgreSQL divergence.** Tests run on SQLite; production uses PostgreSQL. No integration tests validate Postgres-specific behavior. |
| LOW | **Charts, HTML export (1,572 lines) and rate limiter completely untested.** |

**Recommendations:**
1. Run actual `pytest --cov` and set a CI gate. Correct the README claim.
2. Priority 1: Test CRUD statistical queries (financial calculations).
3. Priority 2: Test `admin_bot.py` authorization and data access.
4. Priority 3: Add income flow tests mirroring expense tests.
5. Add PostgreSQL integration tests with testcontainers.
6. Add a race condition test for `join_family_code`.

---

### 3.3 DevOps Engineer

**Current state.** Multi-stage Dockerfile + docker-compose (bot + admin_bot + postgres). Systemd service files and shell scripts for VPS deployment. No CI/CD at all. `RotatingFileHandler` with plain-text logs. No monitoring beyond `pgrep` health check. No backup strategy for PostgreSQL.

**Issues:**

| Priority | Issue |
|----------|-------|
| CRITICAL | **Dockerfile path mismatch.** `COPY --from=builder /root/.local /root/.local` but bot runs as `botuser` who cannot read `/root/.local`. Bot fails with `ModuleNotFoundError`. |
| CRITICAL | **No CI/CD pipeline.** Zero automated testing, linting, or scanning before deployment. |
| HIGH | **Hardcoded default password.** `DB_PASSWORD:-changeme` in docker-compose.yml. PostgreSQL port 5432 published to host. |
| HIGH | **Backup script targets SQLite** but production uses PostgreSQL. No `pg_dump` anywhere. |
| HIGH | **Root service file** (`family-finance-bot-root.service`) runs bot as root — contradicts security design. |
| MEDIUM | **No structured logging.** Plain-text logs can't be parsed by log aggregators. |
| MEDIUM | **Redundant `sleep 5`** in docker-compose despite `depends_on: service_healthy`. |
| MEDIUM | **No `.dockerignore`** — build context includes `.git`, docs, tests, shell scripts. |
| MEDIUM | **No resource limits** on Docker containers. |
| LOW | Deprecated `version: '3.8'` in docker-compose. |

**Recommendations:**
1. Fix Dockerfile: `COPY --from=builder /root/.local /home/botuser/.local` and update `PATH`.
2. Add GitHub Actions: lint -> typecheck -> test -> Docker build -> deploy (gated on main).
3. Remove default passwords, stop publishing port 5432 to host, add `.env.example`.
4. Replace SQLite backup script with `pg_dump` cron job.
5. Delete the root service file.
6. Add `.dockerignore`, container resource limits, JSON logging.

---

### 3.4 Product Manager

**Current state.** Russian-language Telegram bot for collaborative family expense/income tracking. v0.3.0 with: family groups (invite codes), roles (admin/member), expense/income tracking with 6 default categories, user-created categories, statistics with charts, HTML reports, quick expense templates, monthly summaries, admin panel. Roadmap extends to v1.0 (budgets, recurring payments, bank API, AI).

**Issues:**

| Priority | Issue |
|----------|-------|
| CRITICAL | **No edit/delete for transactions.** Users cannot correct mistakes. This is table-stakes — every competitor has it. |
| CRITICAL | **No budgets or spending limits.** Without budget caps and alerts, the bot is a passive ledger with no behavior-change mechanism. |
| HIGH | **Onboarding lacks a "wow moment."** New users face a wall of text then must create a family before doing anything. No demo data, no guided first-expense. |
| HIGH | **"Family" framing excludes solo users.** Must create a "family" even for personal tracking — needless friction. |
| HIGH | **No recurring/subscription tracking.** Manual re-entry of monthly fixed bills guarantees churn. |
| MEDIUM | **Russian-only, no i18n infrastructure.** All strings hardcoded in Russian. Timezone picker Russia/Ukraine/Kazakhstan only. |
| MEDIUM | **Only 6 default categories** vs 15-30 in competitors. |
| MEDIUM | **No AI-assisted categorization.** Every transaction requires manual category selection. |
| LOW | **HTML-only export** (no CSV/PDF). About page says "v1.0.0" while README says "v0.3.0". |

**Recommendations:**
1. Ship edit/delete transactions immediately (v0.3.1).
2. Add solo-user mode (rename "family" to "space" internally).
3. Guided first-expense onboarding: first value in under 60 seconds.
4. Budget limits with 80%/100% push notifications.
5. Recurring transactions (auto-log monthly fixed expenses).
6. Monetization: freemium hosted instance (free: 1 group + 2 members; paid: unlimited groups, OCR, bank sync, PDF).
7. Expand default categories to 15+.

---

### 3.5 UX / Bot Conversation Designer

**Current state.** `/start` auto-registers (zero-friction). Add expense flow is lean (2-3 steps). Every screen has a Home button. ConversationHandler fallbacks prevent users from getting stuck. Quick expense templates enable one-tap recording. Help is structured with back navigation.

**Issues:**

| Priority | Issue |
|----------|-------|
| HIGH | **Main menu button overload.** 11 buttons across 6 rows on mobile. "Join family" (rare) competes with "Add expense" (daily). |
| MEDIUM | **Cancel UX uses error icon.** Red cross reads as an error, not a neutral action. |
| MEDIUM | **No confirmation for large amounts.** Entering "50000" instead of "5000" saves instantly with no review step. |
| MEDIUM | **5+ utility functions duplicated** between `expenses.py` and `quick_expense.py`. |
| LOW | **Back button ends conversation** instead of navigating to previous state. |
| LOW | **Help references slash commands** while the bot is primarily button-driven. |

**Recommendations:**
1. Split main menu into two tiers: daily actions on top, rare actions behind "More..." button.
2. Add confirmation for amounts above a configurable threshold.
3. Extract shared helpers to `bot/utils/conversation_helpers.py`.
4. Use neutral cancellation language.
5. Make Back button pop conversation state instead of ending it.

---

### 3.6 Marketing / Growth Specialist

**Current state.** 1 GitHub star, 0 forks. Empty description, no topics, no social preview. README is Russian-only with placeholder URLs. Demo GIFs exist in `assets/` but aren't embedded. No GitHub Releases. MIT license.

**Issues:**

| Priority | Issue |
|----------|-------|
| CRITICAL | **Empty GitHub About section.** Search engines and GitHub Explore cannot surface the repo. |
| CRITICAL | **Placeholder URLs** (`your-repo`, `your-email@example.com`) signal abandonment. |
| HIGH | **No English README.** Excludes the global audience entirely. |
| HIGH | **No GitHub Releases/tags.** Users cannot gauge project maturity. |
| HIGH | **Demo GIF exists but is invisible** — not embedded in README. |
| MEDIUM | **No `.github/` directory** — no issue templates, no `good first issue` labels, no contributor on-ramp. |
| MEDIUM | **No social preview image** for link sharing. |
| LOW | No Telegram support group. No CI badges. |

**Recommendations:**
1. **Week 1 — GitHub SEO:** Set description + topics + homepage URL + social preview. Fix placeholder URLs. Embed demo GIF in README. Create v0.3.0 Release.
2. **Week 2 — English + contributor on-ramp:** Add English README section. Create `.github/` with templates. Add "good first issue" labels.
3. **Week 3 — Platform launches:** Habr article, Reddit (r/selfhosted, r/python, r/telegram), Telegram bot directories.
4. **Week 4 — Community:** Telegram support group, demo video, outreach to Russian finance Telegram channels.
5. **USP positioning:** "Privacy-first, self-hosted, family-native finance bot — no ads, no bank linking, runs on your server."

---

### 3.7 Tech Writer

**Current state.** 11 Markdown files at repo root. All in Russian. README is 476 lines — comprehensive but long. Python docstrings are good (Google style with Args/Returns). Five files cover deployment with significant overlap and contradictions.

**Issues:**

| Priority | Issue |
|----------|-------|
| CRITICAL | **Phantom CHANGELOG.md.** CONTRIBUTING.md tells contributors to update it, but the file doesn't exist. |
| CRITICAL | **Placeholder URLs throughout** README, DEPLOYMENT_INSTRUCTIONS, Support section. |
| HIGH | **5 deployment docs with severe overlap and contradictions.** DEPLOYMENT_GUIDE references hardcoded local path `/Users/kirillterskih/...`. DEPLOYMENT_SUMMARY dates from 2024-11-15. |
| HIGH | **Hardcoded developer path** leaked in DEPLOYMENT_GUIDE.md line 18. |
| MEDIUM | **No English documentation.** |
| MEDIUM | **No badges, screenshots, or demo GIF** in README. |
| MEDIUM | **DATABASE_MODELS.md diverges from code** (mentions `asyncpg` driver while codebase uses `psycopg`). |
| MEDIUM | **Coverage contradiction:** README claims ">70%", TESTING_GUIDE admits 19%. |
| LOW | HTML_EXPORT_GUIDE.md is 250 lines for a single feature (excessive). DEPLOYMENT_SUMMARY is a snapshot, not a living doc. |

**Recommendations:**
1. Consolidate 5 deployment docs into one `docs/deployment.md` with sections: Docker Quick Start, VPS/systemd, PostgreSQL, Backups. Delete DEPLOYMENT_SUMMARY.
2. Create CHANGELOG.md (Keep a Changelog format).
3. Replace all placeholder URLs with actual GitHub URLs.
4. Remove the hardcoded local path.
5. Add English README section or `README.en.md`.
6. Add badges + embed demo GIF at top of README.
7. Reconcile coverage claims honestly.

---

## Step 4: Popularization Plan

### 4.1 Open-Source Audience (GitHub stars, Reddit, HN, Product Hunt)

| Channel | Action | Expected Result |
|---------|--------|-----------------|
| **GitHub SEO** | Description + 8 topics + social preview + demo GIF in README + v0.3.0 Release | Appear in GitHub search for "telegram finance bot", "family budget tracker" |
| **Reddit** | r/selfhosted ("self-hosted family finance bot"), r/python ("Show r/python"), r/telegram | 50-200 stars from self-hosted community |
| **Hacker News** | "Show HN: Open-source family finance Telegram bot" (after English README exists) | Spike traffic, 100+ stars if front-paged |
| **Product Hunt** | Launch as "Family Finance Bot — Self-hosted Telegram expense tracker for families" | Awareness in non-developer audience |

### 4.2 End Users (Families, Couples, Roommates)

| Channel | Action |
|---------|--------|
| **Telegram bot directories** | Submit to StoreBot, BotList.co, tlgrm.ru |
| **SEO-optimized articles** | Target queries: "семейный бюджет бот телеграм", "учёт расходов телеграм бот" |
| **Telegram finance channels** | Negotiate mentions with @fin_education, @money_smarts, personal finance channels |
| **Word of mouth** | Add "Invite friend" button in bot UI with family invite code sharing |

### 4.3 Content Marketing

| Type | Platform | Title Idea |
|------|----------|------------|
| **Tutorial (RU)** | Habr | "Как мы сделали семейный финансовый бот в Telegram на Python" |
| **Tutorial (EN)** | Dev.to / Medium | "Building a Family Finance Bot with Python, SQLAlchemy & Telegram" |
| **Demo video** | YouTube, Telegram | 60-second GIF/video walkthrough of adding expense -> seeing chart |
| **Architecture deep-dive** | Habr / Dev.to | "Designing async Telegram bots with SQLAlchemy 2.0 and ConversationHandlers" |

### 4.4 Community Building

- Create a **Telegram support/discussion group**, link from bot's `/about` and README
- Add **`.github/ISSUE_TEMPLATE/`** with bug report + feature request templates
- Create **5 "good first issue"** tickets (English translations, CSV export, `/balance` command, more default categories, CI pipeline)
- Add **FUNDING.yml** for GitHub Sponsors if accepting donations
- Monthly "What's New" post in the Telegram group

### 4.5 Differentiation from Competitors

| Feature | This Bot | ZenMoney | CoinKeeper | Monefy |
|---------|----------|----------|------------|--------|
| Self-hosted / privacy-first | **Yes** | No | No | No |
| Open source (MIT) | **Yes** | No | No | No |
| Native multi-user family | **Yes** | Partial | No | No |
| Invite code collaboration | **Yes** | No | No | No |
| No ads, no tracking | **Yes** | No | No | No |
| Bank API integration | No | Yes | Yes | No |
| Budget limits/alerts | No | Yes | Yes | Yes |
| AI categorization | No | Yes | Yes | No |

**USP:** "The only open-source, self-hosted, family-native finance bot for Telegram. No ads, no bank linking, your data on your server."

---

## Step 5: Action Roadmap

### Sprint 1 (Weeks 1-2) — Quick Wins & Critical Fixes

| # | Action | Owner | Outcome | Success Metric |
|---|--------|-------|---------|----------------|
| 1 | Fix Dockerfile `COPY` path for `botuser` | DevOps | Docker image actually runs | `docker compose up` succeeds |
| 2 | Fix `expenses.py:1962` dangling code bug | Tech Lead | No module-level code execution | Unit test passes, no import side effects |
| 3 | Delete ~200 lines commented-out code (`__init__.py`, `expenses.py`) | Tech Lead | Clean codebase | Zero commented-out function bodies |
| 4 | Add GitHub Actions CI (lint + typecheck + test + Docker build) | DevOps | Automated quality gate | All pushes get green/red status |
| 5 | GitHub SEO: description, topics, social preview, embed demo GIF, fix placeholder URLs, create v0.3.0 Release | Marketing + Tech Writer | Discoverable on GitHub | Appear in search for "telegram finance bot" |
| 6 | Wire rate limiter to all handlers | Tech Lead | Bot protected from spam | Rate-limited responses verified in test |
| 7 | Add `.env.example`, remove default passwords from docker-compose, add `.dockerignore` | DevOps | Secure defaults | No hardcoded credentials in tracked files |
| 8 | Consolidate 5 deployment docs into 1, create CHANGELOG.md, remove hardcoded local paths | Tech Writer | Clear documentation | Single deployment guide, no contradictions |
| 9 | Run `pytest --cov`, publish honest coverage number, add coverage badge | QA | Accurate quality signal | Coverage badge in README matches reality |
| 10 | Ship edit/delete transactions (v0.3.1) | Tech Lead | Table-stakes feature | Users can modify/remove expenses |

### Month 1-2 — Architecture & UX Improvements

| # | Action | Owner | Outcome | Success Metric |
|---|--------|-------|---------|----------------|
| 11 | Split `crud.py` into domain modules | Tech Lead | Maintainable data layer | No file >500 lines in `crud/` |
| 12 | Split `expenses.py` into 3 handler files | Tech Lead | Maintainable handlers | No handler file >800 lines |
| 13 | Fix N+1 queries in statistics functions | Tech Lead | 10x faster reports | 1 query per report instead of N+1 |
| 14 | Add PostgreSQL integration tests (testcontainers) | QA | Catch SQLite/Postgres divergence | CI runs tests against both DBs |
| 15 | Test CRUD statistical queries + admin_bot auth | QA | Financial calc correctness | >40% coverage on `crud.py` |
| 16 | Solo-user mode (no family creation required) | Product + Tech Lead | Remove onboarding friction | New user can add expense in <30 sec |
| 17 | Guided first-expense onboarding flow | UX + Tech Lead | Wow moment | Drop-off rate at /start decreases |
| 18 | Simplify main menu (2-tier layout) | UX | Cleaner mobile experience | 6 visible buttons instead of 11 |
| 19 | Add English README section | Tech Writer + Marketing | International reach | GitHub traffic from non-RU countries |
| 20 | Publish Habr article + submit to bot directories | Marketing | First external traffic wave | 50+ GitHub stars, bot directory listings |

### Quarter (Month 3) — Major Features & Marketing

| # | Action | Owner | Outcome | Success Metric |
|---|--------|-------|---------|----------------|
| 21 | Budget limits with 80%/100% push notifications | Product + Tech Lead | Behavior-change tool | Users set budgets, receive alerts |
| 22 | Recurring transactions (auto-log monthly bills) | Tech Lead | Reduced churn | Monthly active users increases |
| 23 | Expand default categories to 15+ | Product | Less manual setup | <2 custom categories needed per user |
| 24 | i18n infrastructure + English translation | Tech Lead | Multi-language support | Bot usable in English |
| 25 | Reddit launch (r/selfhosted, r/python, r/telegram) | Marketing | Community awareness | 200+ GitHub stars |
| 26 | Structured JSON logging + Prometheus metrics | DevOps | Production observability | Dashboard with request count, latency, errors |
| 27 | PostgreSQL backup cron job (`pg_dump`) | DevOps | Data safety | Nightly backups verified |
| 28 | Reach 60% test coverage overall | QA | Confidence in releases | Coverage gate in CI |

### 6+ Months — Scaling & Community

| # | Action | Owner | Outcome | Success Metric |
|---|--------|-------|---------|----------------|
| 29 | AI-assisted categorization (keyword matching -> LLM) | Tech Lead | Reduced friction | 80% of transactions auto-categorized |
| 30 | Freemium hosted instance | Product + DevOps | Monetization | Paying users |
| 31 | Receipt photo OCR (amount + category extraction) | Tech Lead | Unique feature | Photos -> auto-expense |
| 32 | CSV/PDF export | Tech Lead | Power-user retention | Export downloads per month |
| 33 | Telegram group community + contributor ecosystem | Marketing | Sustainable growth | 10+ external contributors, 500+ stars |
| 34 | Hacker News / Product Hunt launch | Marketing | Mainstream visibility | 1,000+ stars, press mentions |

---

## Top-10 Priority Actions for the Next 2 Weeks

| # | Action | Why It's Urgent | Owner |
|---|--------|-----------------|-------|
| **1** | **Fix Dockerfile `COPY` path** — packages installed to `/root/.local` are unreadable by `botuser` | Docker image is broken; bot cannot start in container | DevOps |
| **2** | **Fix `expenses.py:1962` active bug** — commented-out function header but body executes as module-level code | Latent runtime bug; could cause import-time errors or data corruption | Tech Lead |
| **3** | **Add GitHub Actions CI** (ruff/flake8 + mypy + pytest + Docker build) | Zero quality gate today; any push can break production | DevOps |
| **4** | **Ship edit/delete transactions** | Table-stakes feature; users who make a typo have zero recourse, destroying trust | Tech Lead |
| **5** | **GitHub SEO: description, topics, social preview, embed demo GIF, fix placeholder URLs** | Repo is invisible to search; takes 30 minutes for highest-ROI growth action | Marketing |
| **6** | **Create v0.3.0 GitHub Release** with release notes | No releases = no maturity signal; visitors assume abandoned project | Marketing |
| **7** | **Wire rate limiter to all handlers** | Rate limiter exists but is never called; bot is unprotected from spam | Tech Lead |
| **8** | **Remove hardcoded `changeme` password from docker-compose, add `.env.example`** | Security risk: forgotten `.env` = exposed database with known password | DevOps |
| **9** | **Run `pytest --cov`, publish honest coverage number, add coverage badge** | README claims >70%, reality is ~5-10%; dishonest metric erodes trust | QA |
| **10** | **Consolidate 5 deployment docs into 1, create CHANGELOG.md, remove hardcoded local paths** | Contradictory docs confuse deployers; phantom CHANGELOG blocks contributors | Tech Writer |

---

## Data Gaps

- **Actual test coverage percentage** could not be verified (no coverage report artifact exists).
- **Docker image build** could not be tested (no Docker daemon in audit environment).
- **Production traffic and user count** are unknown — usage metrics would refine product recommendations.
