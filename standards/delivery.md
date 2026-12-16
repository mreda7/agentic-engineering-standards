# Delivery

How work flows from a ticket to the default branch, with the software factory (`docs/factory.md` of these
standards). These rules apply to every agent that writes code. Code rules belong to each project's `AGENTS.md`.

## Units of work and branches

- **Story:** a tracker issue with sub-tickets. It gets its own branch, `story/<story-id>-<slug>`,
  created from the default branch.
- **Ticket of a story:** one branch and one pull request per ticket, targeting the story branch.
- **Standalone ticket:** the factory delivers only stories. Put a ticket in a story, even alone.
- Branch names contain the tracker identifier in lower case (for example `abc-42-add-invoices`),
  so the tracker can link branches and pull requests.
- Never commit directly on the default branch or on a story branch: both are protected.

## Review and merge

| Pull request                  | Checks before merge                                   | Who merges              |
| ----------------------------- | ----------------------------------------------------- | ----------------------- |
| Ticket → story branch         | CI and `review` green on the same head                | GitHub (auto-merge)     |
| Story branch → default branch | CI green                                              | GitHub (auto-merge)     |

The limits of fixes and the decisions of the reviewers: `docs/factory.md` § Limits.

## Definition of Ready

A ticket is ready when its status is `Todo` (or the project's equivalent). Only `/spec` moves a
ticket from `Backlog` to `Todo`, after completing its specification (`review/spec.md`). The factory
starts nothing that is still in `Backlog`.

## Size

Keep a pull request atomic and readable: about 400 changed lines of code at most, excluding tests,
lockfiles and generated files. Above that, split the ticket, or justify the size in the pull
request description. `/spec` splits tickets that would exceed it.

## Splitting

How planning (`/plan-prd`) and `/spec` cut a story into tickets. Each review round of a ticket costs
an agent run; each conflict between parallel tickets, a merge by hand.

1. **One layer per ticket** when a change crosses layers: the migration and its policies, then the
   server contract (Edge Function, auth flow), then each screen. Contract tickets come first and
   block their consumers.
2. **One behavior per ticket**, visible in its criteria; a ticket whose criteria cover several
   screens or journeys is two tickets.
3. **Separate areas**: tickets that change the same file (a shared test fake, a config file, a
   documentation page listed by step) do not run in parallel: a "blocked by" relation orders them,
   or one ticket owns the shared change and the others wait for it.
4. **Dependencies between stories**: a story that needs another story's code waits for it, through a
   relation between the stories; that code reaches the default branch first. Never a ticket of one
   story blocked by a ticket of another.
5. **Earlier locked tests**: a ticket that changes a behavior a locked test of an earlier story
   asserts names that test, and says how it changes (`review/spec.md` item 11).
6. **Humans outside the story**: accounts, hosted secrets and production settings are `human`
   tickets of the launch milestone (`planning.md` § PRD); the code uses a simulated provider.
7. **Tests with the code**: the expected tests are part of each ticket, never a separate ticket;
   only the end-to-end acceptance test of the story is its own ticket, first.

## Commits

Conventional Commits, in English, with the tracker identifier as a footer:

```
feat(<scope>): clear summary

Refs <TRACKER-ID>
```

- The scope is the project's planning identifier if it has one (see its `AGENTS.md`), otherwise a
  short descriptive word (`api`, `ci`, `tooling`).
- No attribution lines in commits (no `Co-Authored-By`, no tool or model name).
- The pull request title is the future squash commit message, with the tracker identifier at the
  end: `feat(invoices): add invoice list (ABC-42)`.

## Tests first, in the same pull request

- A ticket ships its tests with its code, never in a separate ticket.
- Write the tests from the acceptance criteria first, run them, and check that the tests of missing
  behavior fail for the right reason (the feature is missing, not a mistake in the test). Commit
  them alone: `test(<scope>): add failing tests`.
- The implementation makes them pass without modifying or deleting them. Adding tests later is
  allowed.
- **Wrong test:** a test that turns out to be wrong (criterion misread, impossible case) and is not
  locked is corrected in its own commit, `test(<scope>): correct <test>`, which touches only tests and
  says in its body why the test was wrong. Record it as an assumption in the pull request. A test that
  is only hard to pass is not wrong.
- **What a test proves:** it checks observable behavior, not the implementation, and would fail if its
  criterion were not met. Mock only what the code does not own or control (network, clock, third-party
  services), never the code under test.
- **No test first** when a test would prove nothing: purely visual rendering (check it on screen),
  configuration, renames and moves without behavior change. Check these with the suitable tool or the
  existing tests, and say how in the pull request. Any behavior in the same ticket still gets its
  tests first.

## Context size

Everything a command prints or a file read returns stays in the agent's context and is sent again at
each later turn. What is read before the first line of code is paid for during the whole run.

**Reading**

- Open the files you change, and one reference. Search for the rest, and open the lines you need.
- Never print a list of files in one command "to know the code", nor the rest of an output that was cut
  because it was too long: ask a narrower question.
- Never open the source of a dependency in the main session: a subagent reads it and returns the answer.

**Command output**

- While coding, run the tests of the files you touch; run the full suite once, at the end.
- Never run a suite in a loop to look for a flaky test: repeat only the suspected test.

## Locked tests

Some tests are written and validated before the implementation, and judge it: a story's
end-to-end acceptance test, and any reference cases the project declares in its `AGENTS.md`. An
implementation ticket never modifies them. The only exception is the story's last ticket, which
may enable a pending story test (remove its skip marker) and nothing else. A second exception: a
locked test of an earlier story that asserts a behavior the current story changes on purpose. The
ticket that changes the behavior updates exactly the assertions its spec names
(`review/spec.md`, item 11), in its own commit, `test(<scope>): update <test> for <story>`, which
touches only that test and names the spec in its body. A locked test that looks wrong for any other
reason is a blocking case (`autonomy.md`, case 4).

## One writer at a time

On one branch, only one session commits and pushes at a time. Never `git push --force`.

## Pull request description

In English, with these sections:

- `Closes <TRACKER-ID>` (or `Refs <TRACKER-ID>` for a ticket of a story);
- **Summary:** what changed and why, in a few lines;
- **Tests:** what was run and its result;
- **Review:** where the review is (the check `review` and its comment, for a ticket);
- **Assumptions:** the table of `autonomy.md` § Assumptions, or `None.`;
- **Screenshots** when a screen changed.

No generated summary blocks from other tools: the description becomes the squash commit message.
