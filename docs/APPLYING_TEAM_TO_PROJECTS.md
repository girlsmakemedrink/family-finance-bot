# Applying the AI Team to a New Project

This document describes the standard workflow for applying the `ai_team` framework to any external project. Follow this pattern to ensure consistency, reusability, and session-to-session continuity across all projects the team works on.

## When to use this workflow

Use it whenever you want the AI team to:
- Audit and improve an existing codebase
- Drive a project toward specific KPIs (growth, UX, performance, etc.)
- Coordinate work across multiple sessions without losing context
- Feed learnings back into the team framework

## The 7-step pattern

### Step 0 — Bootstrap from `ai_team`
Always start by reading this repository to load current agent definitions, conventions, and templates. Never redefine roles in a one-off prompt.

### Step 1 — Locate the target project
Capture repo URL, branch, tech stack, current status, and any existing KPI telemetry.

### Step 2 — Engage the team
Activate relevant agents. State each agent's scope through the project's ns. Promote 1–2 agents as **KPI owners**.

### Step 3 — Audit
Each engaged agent produces:
- Current state (facts only)
- Issues (with priority)
- Concrete recommendations
- KPI impact per recommendation (drop anything that moves no KPI)

### Steps 4–5 — Core deliverable plans
One plan per top-level KPI. Each plan is concrete, ranked, and quantified.

### Step 6 — Roadmap
Single timeline across Sprint 1 / Month 1–2 / Quarter / 6+ months. Every item names: responsible agent, expected outcome, KPI moved, target number.

### Step 7 — Persistent progress tracking
Create `PROJECT_PLAN.md` in the target project's repo, following the standard template (see below). Update it every session.

## `PROJECT_PLAN.md` standard template

Every project the team works on must maintain this file at the repo root (or `docs/PROJECT_PLAN.md` if a docs folder exists).

```markdown
# Project Plan

## 🔖 Resume here
<max 10 lines — what any new session reads first>
- Current roadmap position:
- Current KPI snapsho action:
- Open questions awaiting input:

---

## Metadata
- Last updated: YYYY-MM-DD
- Status: <e.g. "Audit complete, Sprint 1 in progress">
- Active agents: [list]

## KPI Dashboard
<one block per top-level KPI, updated every session>

## Master Task List
- [ ] [PRIORITY] [AGENT] [KPI] Task description
      Status: not started | in progress | blocked | done
      Started: YYYY-MM-DD | Completed: YYYY-MM-DD
      Target impact: <number>
      Actual impact: <filled after completion>
      Notes: <context, decisions, blockers>

## Session Log
## Session YYYY-MM-DD
- Worked on:
- Completed (links):
- KPIs moved (before → after):
- Decisions and rationale:
- Blockers:
- Next concrete step:
```

## Session continuity protocol

### Start of every session
1. Read `ai_team` for any updates to agent definitions or conventions
2. Read `PROJECT_PLAN.md` from the project repo
3. Summarize current status in 5–7 bullets, leading with the KPIs
4. Propose next concrete step based on the "Resume here" block
5. Wait user confirmation before executing

### End of every session
1. Update task statuses in `PROJECT_PLAN.md`
2. Update the KPI dashboard with latest numbers
3. Append a new Session log entry
4. Refresh the "Resume here" block
5. Commit with message: `chore(plan): update progress – <short summary>`
6. If any reusable pattern emerged, open a PR back to `ai_team` to standardize it

## Feedback loop into `ai_team`

The team gets stronger over time. Whenever a project surfaces:
- A new agent role worth keeping
- A workflow improvement
- A template refinement
- A useful prompt pattern

…open a PR against `ai_team` to add it. Project-specific work stays in the project repo; reusable patterns come home.

## Starter prompt

For a new project, use the standard application prompt at:
`prompts/apply-team-to-project.md`

Customize only the **Mission** and **KPIs** sections — the rest of the workflow stays the same across all projects.
