# Planning

How a product need becomes a PRD, then milestones, stories and tickets in the tracker. Applied by
`/discovery` (starts from an idea) and `/plan-prd` (starts from a PRD and screens supplied by a
human).

## Rules

- Never ask the user. Ambiguity → assumption, recorded in the PRD's `## Assumptions` section
  (`autonomy.md`).
- Human review happens on the PRD pull request. Tickets are created in `backlog`: nothing is
  implemented before `/spec` makes them ready, and a human can still edit them.
- Never rewrite or reopen a `done` ticket: changes to delivered work become follow-up tickets.

## PRD

1. Pick a short kebab-case slug. The PRD is `docs/prd-<slug>.md`; if it exists, update it instead
   of creating another.
2. Read the existing product documents, PRDs and the code, and the Linear project's milestones
   (`list_milestones`) and issues (`list_issues`), so that numbering and scope continue the
   existing plan. A PRD that another one declares superseded (`Supersedes:` line) is history, not a
   source of scope, unless it is the input of the run.
3. Content: problem, users, scope and non-goals, milestones, stories with measurable
   acceptance criteria, and for each story its tickets: one ticket = one pull request within the
   size rule (`delivery.md` § Size), with testable criteria and expected tests (never a separate
   "tests" ticket), plus one end-to-end acceptance test ticket first for each story with a user
   journey. Mark dependencies between tickets. Separate deterministic logic from any AI component,
   and give AI components their evaluation tests. End with `## Assumptions` (table of
   `autonomy.md`).
4. On branch `docs/prd-<slug>`, created from the default branch before the first commit: commit
   (`docs(prd): add <slug> PRD`), push, open a pull request to the default branch with the PRD
   summary and its assumptions. Never merge it.

## Linear

1. Match planned items to existing issues by their planning identifier, not by title; reuse and
   update those not `done`; create only what is missing (no duplicates).
2. Create milestones, then stories, then tickets (with `parentId`, milestone, criteria, expected
   tests, one label), all in the `backlog` status; then "blocked by" relations, blocking tickets
   first, using only identifiers Linear returned, never creating a cycle.
3. Add the Linear identifiers to the PRD in a new commit on the same pull request.

## Report

The pull request link, the Linear project link, the issues created per milestone, the main
assumptions, and the next step: `/spec <story>` then `/implement-story <story>`.
