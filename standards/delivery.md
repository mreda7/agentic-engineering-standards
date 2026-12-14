# Delivery

How work flows from a ticket to the default branch. These rules apply to every skill that writes
code. Code rules belong to each project's `AGENTS.md` files.

## Units of work and branches

- **Story:** a tracker issue with sub-tickets. It gets its own branch, `story/<story-id>-<slug>`,
  created from the default branch.
- **Ticket of a story:** one branch and one pull request per ticket, targeting the story branch.
- **Standalone ticket:** one branch and one pull request targeting the default branch.
- Branch names contain the tracker identifier in lower case (for example `abc-42-add-invoices`),
  so the tracker can link branches and pull requests. Use the branch name the tracker suggests.
- Never commit directly on the default branch or on a story branch, except for fixes to the
  story's final pull request.

## Review and merge flow

| Pull request                    | Checks before merge                                       | Who merges          |
| ------------------------------- | --------------------------------------------------------- | ------------------- |
| Ticket → story branch           | `/review` passed, CI green on the same head               | the agent (squash)  |
| Story branch → default branch   | CI green, `/coderabbit` loop finished, human review       | a human (squash)    |
| Standalone ticket → default     | `/review` passed, CI green, `/coderabbit` loop finished   | a human (squash)    |

CodeRabbit reviews only pull requests that target the default branch: the
`templates/coderabbit.yaml` template sets no `base_branches`. Ticket pull requests into a story
branch are reviewed by `/review` (independent reviewer agents) and CI only.

## CI review

Optional, per project: it is on when the base of the pull request has
`.github/workflows/agentic-review.yml`: a branch that deletes the file does not turn it off. A
reviewer that has seen neither the session nor the description of its author then reviews each ticket
and standalone pull request, in CI.

- **Split:** the CI reviewer applies `review/code.md`; `/review` leaves that checklist out and keeps the
  others. The final pull request of a story is not reviewed again: its tickets were.
- **One fixer:** the agent that wrote the code answers with `/ci-review`, in the same session. If that
  session is gone, a new agent takes over from the pull request and the ticket alone.
- **The reviewer closes:** the author fixes, or disputes with evidence, in the thread of the finding. Only
  the reviewer's verdict closes it (`resolved`, `withdrawn`); without one, it stays open. Suggestions
  are in the summary of the round and need no answer.
- **Rounds:** each push starts a review. From the second one, it judges the answers and, on the same merge base, only looks for
  defects in the new commits. 3 rounds of fixes at most, then a human decides.
- **Merge:** besides its other checks, a pull request needs a review complete on its head, with no
  blocking or must-fix finding open. A review that did not complete is never a pass, and a branch that
  changes anything in `.github/workflows/` or `.github/actions/` needs a human.
  Another merge base with the target branch (target changed, or merged into the branch) makes the review
  incomplete: the next one covers the whole diff again.
- **Trust:** a branch runs its own version of the workflows, with their secrets, and every workflow
  writes as `github-actions[bot]`. So the agent's GitHub App never gets the Workflows permission
  (`identity.md`), and no workflow that runs the code of a branch gets `pull-requests: write`. The branch name chooses
  the ticket that the reviewer reads, only in the team of `agentic.config.json` at the base.

## Definition of Ready

A ticket is ready when its status is `Todo` (or the project's equivalent). Only `/spec` moves a
ticket from `Backlog` to `Todo`, after completing its specification (`review/spec.md`).
`/implement` runs `/spec` first on any ticket, or story, still in `Backlog`.

## Size

Keep a pull request atomic and readable: about 400 changed lines of code at most, excluding tests,
lockfiles and generated files. Above that, split the ticket, or justify the size in the pull
request description. `/spec` splits tickets that would exceed it.

## Commits

Conventional Commits, in English, with the tracker identifier as a footer:

```
feat(<scope>): clear summary

Refs <TRACKER-ID>
```

- The scope is the project's planning identifier if it has one (see its `AGENTS.md`), otherwise a
  short descriptive word (`api`, `ci`, `tooling`).
- No attribution lines in commits (no `Co-Authored-By`, no tool or model name). Provenance is
  recorded on the pull request instead (`traceability.md`).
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

- Run typecheck, lint, tests, format checks and builds through `scripts/quiet.sh <command>` (in these
  standards' scripts directory): one line on success, the end of the output on failure, the full
  output in a log file. Search that log instead of running the command again to see more.
- While coding, run the tests of the files you touch; run the full suite once, before the review.
- Never run a suite in a loop to look for a flaky test: repeat only the suspected test.

## Locked tests

Some tests are written and validated before the implementation, and judge it: a story's
end-to-end acceptance test, and any reference cases the project declares in its `AGENTS.md`. An
implementation ticket never modifies them. The only exception is the story's last ticket, which
may enable a pending story test (remove its skip marker) and nothing else. A locked test that looks
wrong is a blocking case (`autonomy.md`, case 4).

## One writer at a time

Waiting is parallel, writing is serial. On one branch, only one loop commits and pushes at a time
(`/ci` and `/coderabbit` coordinate as their skills describe). Never `git push --force`.

## Pull request description

In English, with these sections:

- `Closes <TRACKER-ID>` (or `Refs <TRACKER-ID>` for a ticket of a story);
- **Summary:** what changed and why, in a few lines;
- **Tests:** what was run and its result;
- **Review:** the `/review` report (reviewers run, findings fixed and dismissed);
- **Assumptions:** the table of `autonomy.md` § Assumptions, or `None.`;
- **Screenshots** when a screen changed.

No generated summary blocks from other tools: the description becomes the squash commit message.
