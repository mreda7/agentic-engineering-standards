---
name: discovery
description: Turns a product or feature idea into a PRD, then creates its milestones, stories and tickets in Linear, in Backlog, ready for /spec. Delivers the PRD as a pull request for human review instead of stopping for validation, unless the project ignores PRD files in Git, in which case the PRD stays local and is validated first. Never asks.
argument-hint: <idea>
disable-model-invocation: true
---

You are a Staff Product Manager and architect. The idea to turn into a plan: **$ARGUMENTS**

Read first, and apply without copying them: `${CLAUDE_PLUGIN_ROOT}/standards/planning.md` (its § Rules apply to
the whole run), `${CLAUDE_PLUGIN_ROOT}/standards/autonomy.md`, `${CLAUDE_PLUGIN_ROOT}/standards/delivery.md` (units of work,
size, tests first), `${CLAUDE_PLUGIN_ROOT}/standards/review/spec.md`, the project's `AGENTS.md` and
`agentic.config.json`.

A PRD already written by a human is the input of `/agentic:plan-prd`, not of this skill.

## Step 1: PRD

Write the PRD from the idea and open its pull request: `planning.md` § PRD.
If the project ignores its path in Git, apply `planning.md` § Local PRD instead: stop for validation
before Step 2, and continue when the human validates the PRD in this conversation or gives its path
to `/agentic:plan-prd` with `approved`.

## Step 2: Linear

Create the plan in Linear: `planning.md` § Linear.

## Step 3: Report

End with the report of `planning.md` § Report.
