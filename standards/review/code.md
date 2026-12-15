# Review checklist: code

Review of any diff that touches application code, tests, build or CI configuration, or deployment
files. Rules are not here: each item points to the file that carries the rule. Finding format:
`format.md`.

## Read first

- The root `AGENTS.md` and the `AGENTS.md` of each touched directory.
- `delivery.md` (size, tests first, locked tests).
- The ticket: acceptance criteria, expected tests, and its `## Assumptions` section.

## Check

1. **Correctness:** the code does what the acceptance criteria say, including edge cases (empty,
   zero, negative, duplicate, concurrency). Missing or wrong logic is a finding even if tests pass.
2. **Project rules:** every rule of the `AGENTS.md` files that applies to the touched files.
3. **Contracts:** shared types and schemas come from the place the project's rules define; a change
   to an existing contract updates every consumer in the same pull request.
4. **Data:** a schema change ships its migration (and its rollback, if the project requires one). A migration
   loses no data (dropped table or column, changed type, delete, truncate) without a copy, a data migration or a
   written reason. A constraint added to a table that has rows first fixes those rows, or skips checking them
   (`not valid` in Postgres). A migration that locks a large table, or fails when it runs twice, is a finding.
   Since the final pull request of a story merges with no human, a data loss is blocking.
5. **Tests:** every acceptance criterion and expected test has its test, or its check by a tool
   when a test would prove nothing. Compare each test with its criterion: one that would still pass
   if the criterion were not met is a finding. Tests committed first only gained new tests, except
   for justified corrections of wrong tests. All of this as `delivery.md` § Tests first defines it.
   No locked test is touched (`delivery.md` § Locked tests).
6. **Assumptions:** each assumption is idiomatic as `autonomy.md` defines it; one that contradicts
   a rule or the existing code is a finding.
7. **Language:** code comments in English; user-facing text in the project's language.
8. **Deployment:** if the diff touches CI, deployment files or environment variables, the deploy
   order and rollback still work, and each new variable is declared where it is needed.
9. **Diff hygiene:** no debug logging, no dead or commented-out code, no temporary file, no change
   outside the ticket's scope.

## Out of this checklist

Personal data, sessions, secrets: `security.md`. Visual rendering: `ui.md`. Journeys and texts:
`ux.md`. Project domain rules: the project's own checklists.
