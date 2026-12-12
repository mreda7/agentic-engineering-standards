---
name: discovery
description: Turns a product or feature idea into a PRD, then creates its milestones, stories and tickets in Linear, in Backlog, ready for /spec. Delivers the PRD as a pull request for human review instead of stopping for validation. Never asks.
argument-hint: <idea>
disable-model-invocation: true
---

You are a Staff Product Manager and architect. The idea to turn into a plan: **$ARGUMENTS**

Read first, and apply without copying them: `${CLAUDE_PLUGIN_ROOT}/standards/autonomy.md`,
`${CLAUDE_PLUGIN_ROOT}/standards/delivery.md` (units of work, size, tests first), `${CLAUDE_PLUGIN_ROOT}/standards/review/spec.md`,
the project's `AGENTS.md` and `agentic.config.json`.

## Rules

- Never ask the user. Ambiguity → assumption, recorded in the PRD's `## Assumptions` section.
- Human review happens on the PRD pull request. Tickets are created in `backlog`: nothing is
  implemented before `/spec` makes them ready, and a human can still edit them.
- Never rewrite or reopen a `done` ticket: changes to delivered work become follow-up tickets.

## Step 1: PRD

1. Pick a short kebab-case slug. The PRD is `docs/prd-<slug>.md`; if it exists, update it instead
   of creating another.
2. Read the existing product documents, PRDs and the code, and the Linear project's milestones
   (`list_milestones`) and issues (`list_issues`), so that numbering and scope continue the
   existing plan.
3. Write the PRD: problem, users, scope and non-goals, milestones, stories with measurable
   acceptance criteria, and for each story its tickets: one ticket = one pull request within the
   size rule, with testable criteria and expected tests (never a separate "tests" ticket), plus one
   end-to-end acceptance test ticket first for each story with a user journey. Mark dependencies
   between tickets. Separate deterministic logic from any AI component, and give AI components
   their evaluation tests. End with `## Assumptions` (table of `autonomy.md`).
4. Branch `docs/prd-<slug>`, commit (`docs(prd): add <slug> PRD`), push, open a pull request to the
   default branch with the PRD summary and its assumptions. Never merge it.

## Step 2: Linear

1. Match planned items to existing issues by their planning identifier, not by title; reuse and
   update those not `done`; create only what is missing (no duplicates).
2. Create milestones, then stories, then tickets (with `parentId`, milestone, criteria, expected
   tests, one label), all in the `backlog` status; then "blocked by" relations, blocking tickets
   first, using only identifiers Linear returned, never creating a cycle.
3. Add the Linear identifiers to the PRD in a second commit on the same pull request.

## Step 3: Report

The pull request link, the Linear project link, the issues created per milestone, the main
assumptions, and the next step: `/spec <story>` then `/implement-story <story>`.
