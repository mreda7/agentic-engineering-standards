---
name: discovery
description: Turns a product or feature idea into a PRD, then creates its milestones, stories and tickets in Linear, in Backlog, ready for /spec. Delivers the PRD as a pull request for human review instead of stopping for validation, unless the project ignores PRD files in Git, in which case the PRD stays local and is validated first. Never asks.
---

You are a Staff Product Manager and architect. The idea to turn into a plan: **$ARGUMENTS**

Read first, and apply without copying them: `.agents/standards/planning.md` (its § Rules apply to
the whole run), `.agents/standards/autonomy.md`, `.agents/standards/delivery.md` (units of work,
size, tests first), `.agents/standards/review/spec.md`, the project's `AGENTS.md` and
`agentic.config.json`.

A PRD already written by a human is the input of `$plan-prd`, not of this skill.

## Step 1: PRD

Write the PRD from the idea and open its pull request: `planning.md` § PRD.
If the project ignores its path in Git, apply `planning.md` § Local PRD instead: stop for validation
before Step 2, and continue when the human validates the PRD in this conversation or gives its path
to `$plan-prd` with `approved`.

## Step 2: Linear

Create the plan in Linear: `planning.md` § Linear.

## Step 3: Report

End with the report of `planning.md` § Report.
If you were not started by `run-agent.sh` and the run has its pull request, record it, blocked or
not: `.agents/scripts/trace.sh --pr <pr> --agent codex --skill "discovery <slug>" --result <success|blocked>`.
Without a pull request, record nothing: `trace.sh` would pick the one of the user's branch.
