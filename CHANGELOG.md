# Changelog

Versions follow semantic versioning. Projects pin a tag and upgrade when they choose.

## 0.15.0 - 2026-12-17

The existing UI mode: a project starts from the repository of a UI prototype (Lovable…) instead of rebuilding
its screens from images ([spec](docs/spec-existing-ui.md)).

- `init-project.sh --existing-ui <tool>`: sets up a project from the repository of a UI prototype (Lovable…). It
  requires a Git repository with a `package.json`, records `existingUi` (`origin`, `baseline` commit) in
  `agentic.config.json` without overwriting it, scans the whole history for secrets with gitleaks when installed,
  and prints the next steps of the mode. First step of [the existing UI mode](docs/spec-existing-ui.md).
- `/plan-prd` with `existingUi`: reads the screens from the code (routes, files, data sources, missing states), and
  plans a first milestone, `Foundation`: checks, a locked screen tour with a temporary visual check, design tokens,
  mock data behind adapters, the end of the visual check, accessibility (`skills/plan-prd/references/existing-ui.md`,
  `planning.md` § PRD). Stories then change the existing screens instead of building them.
- With `existingUi`, the job Running the checks also runs the screen tour of the base of the pull request (the
  `screen-tour` command of its `AGENTS.md`, in a worktree of the merge base) and uploads `screenshots-base-<head>`.
  The UI and UX reviewers get those screenshots next to those of the head, and report a change the ticket does not
  ask for. Without them, they judge without a reference; the round never fails for it (`factory.py base-tour`).
- Reviews of an existing UI: the spec review checks that a ticket on an existing screen names its file and what
  changes, and allows a test **planned for removal** only for the Foundation visual check (`review/spec.md`, item 12);
  UI and UX check the screens against those of the base (`review/ui.md` item 7, `review/ux.md` item 7). The ticket
  prompt deletes a test its criteria name as planned for removal, and no other.

Upgrade: point the `uses:` lines of `factory.yml` and `factory-story.yml` at the commit of `v0.15.0`, and `ref` in
`.claude/settings.json` at `v0.15.0`. No other change for a project without `existingUi`. A new project from a
prototype: `init-project.sh --existing-ui <tool> <dir>`, then `/agentic:plan-prd`.

## 0.14.0 - 2026-12-16

- A story that resumes takes in the default branch before its first ticket (job Update-first, `factory-update.yml`
  with `when: start`), not only before its final pull request. Its tickets build on the default branch of today, and a
  conflict comes up early and small; the update at the end then usually has nothing to do. The tickets wait for it,
  and none starts if it fails.
- The agent of a ticket runs what the round runs before it finishes: every check, and the whole integration and
  end-to-end suites, locked tests included (cut to the tests of what changed only past about 10 minutes). Before, it
  ran the tests it judged needed, and a red end-to-end test cost a round of fixes. A fix runs the end-to-end tests of
  what it changed and every locked test.

Upgrade: copy `templates/github/workflows/factory-story.yml` again (a job Update-first, which the tickets need), with
its 10 references at the commit of `v0.14.0`; point `factory.yml` at it too, and `ref` in `.claude/settings.json` at
`v0.14.0`.

## 0.13.1 - 2026-12-16

- Ticket splitting rules (`delivery.md` § Splitting), applied by `/plan-prd` when it creates the tickets and by
  `/spec` when it reviews them (`review/spec.md`, item 6): one layer and one behavior per ticket, contract first;
  tickets that change the same file ordered by a relation; a dependency on another story's code is a relation
  between the stories, and that code reaches the default branch first; earlier locked tests named; human tasks in
  the launch milestone; tests inside each ticket.
- The update of a story branch with conflicts sets the project up on the story head, then merges again for the
  agent. Before, the setup ran on files with conflict markers, and failed on a configuration file before the agent
  could start (`factory.py update-merge`).
- The job Final pull request fails when the story is no longer to finish (in Done, for example) while its branch is
  not merged into the default branch. Before, it ended in success without opening the final pull request.

Upgrade: point the `uses:` lines of `factory.yml` and `factory-story.yml` at the commit of `v0.13.1`, and `ref` in
`.claude/settings.json` at `v0.13.1`. No other change in the project.

## 0.13.0 - 2026-12-16

- The update of a story branch (job Updating from main) is on `update/<head>`, and its pull request title no longer
  names the story. With the identifier in either, Linear's GitHub integration linked the pull request to the story
  and moved the story to Done at its merge; the final pull request then stopped on a story in Done.
- Why the factory stopped is shown without opening the logs. Each stop of `factory.py` (an agent blocked, a ticket
  that waits, a refused pull request) is an error annotation at the top of the run and a line of its job summary. The
  launcher adds, under a story whose last pipeline failed, the messages that pipeline stopped on, with their ticket.
  It reads them from the logs of the failed jobs, with the permission `actions: read` it already has; Linear stays
  read only.
- The spec review checks the locked tests of earlier stories (`review/spec.md`, item 11). When a story changes on
  purpose a behavior that one of them asserts, the spec names the ticket that changes it, the locked file and the
  assertions to update. That ticket updates them in its own commit (`delivery.md` § Locked tests); before, it stopped
  on case 4 of `autonomy.md`, since both the old and the new locked tests could not pass.
- To upgrade: change the tag to `v0.13.0` in `factory-story.yml` (its 9 references), `factory.yml` and
  `.claude/settings.json`. No new permission or secret.

## 0.12.3 - 2026-12-16

- The update of a story branch from the default branch (job Updating from main) asks the factory App for the
  Workflows permission: GitHub refuses an App the push of a merge that brings in changed workflows. It pushes only if
  the workflows of the merge are those of the default branch, since an agent resolved its conflicts. The other jobs
  still leave the permission out.
- To upgrade: give the factory App the Workflows permission (read and write) and accept it on the installation, then
  change the tag to `v0.12.3` in `factory-story.yml` (its 9 references), `factory.yml` and `.claude/settings.json`.
  Without the permission, the job Updating from main fails at its token.

## 0.12.2 - 2026-12-16

- A pull request into the story branch that GitHub does not auto-merge, though it is mergeable with its review green
  and its auto-merge on, is merged by the factory after 2 minutes, with the method of its auto-merge. GitHub once
  never started such an auto-merge: the job failed after 15 minutes, and every later ticket of the story waited.
  The jobs Merging into the story branch get the token of the factory App for it.
- To upgrade: change the tag to `v0.12.2` in `factory-story.yml` (its 9 references), `factory.yml` and
  `.claude/settings.json`.

## 0.12.1 - 2026-12-16

- Launch milestone: `/plan-prd` and `/discovery` plan what only the hosted environments or the launch need
  (provider accounts, hosted secrets, domain, production settings, checks on real devices) as `human` tickets of a
  last milestone, outside any story, and no other ticket waits for them; the code uses simulated providers.
  `/spec` moves such a ticket there. In a story, it kept the final pull request from opening, and the stories it
  blocks waited.
- To upgrade: change the tag to `v0.12.1` in `factory-story.yml` (its 9 references), `factory.yml` and
  `.claude/settings.json`; set `factory.launchMilestone` in `agentic.config.json` if the milestone is not named
  `Public launch`.

## 0.12.0 - 2026-12-16

- Stories in parallel: before its final pull request, a story takes in the default branch (job Updating from main).
  A script merges it; an agent resolves the conflicts; the migrations of the story that would run before the last
  one of the default branch get a later version. Its pull request into the story branch has the rounds of a ticket
  without reviewers, the checks judge, and merges with a merge commit. Before, the final pull request of the second
  story was checked against an old default branch, and its migrations could arrive out of order.
- To upgrade: copy `factory-story.yml` again (new job Update), and pin its 9 references to the same version; change
  the tag to `v0.12.0` in `factory.yml` and `.claude/settings.json`. The story ruleset must allow merge commits.

## 0.11.3 - 2026-12-16

- The commands of a Claude session no longer write to the job summary: a test runner such as Vitest added a report
  at each run, pages of them before the report of the factory.
- With a Linear key (`LINEAR_API_KEY`, Read), the Linear relay starts the launcher on a move to `Done` or `Canceled`
  only if it can start work: the issue blocks an open issue, or it is a ticket of an open story whose pipeline is
  not running. No more empty launcher run for each ticket merged by a pipeline.
- To upgrade: change the tag to `v0.11.3` in `factory-story.yml` (its 8 references), `factory.yml` and
  `.claude/settings.json`; copy `linear-to-factory` again, set its secret `LINEAR_API_KEY` and deploy it.

## 0.11.2 - 2026-12-16

- The summary of a story run ends with a report: the story and its totals (tickets merged, time, Claude sessions,
  tokens, cost in dollars), one row per ticket, and under each ticket, folded, its steps with their time, tokens and
  cost. It replaces the table of 0.11.0. Each Claude session leaves its numbers in an artifact `usage-<job>`.
- To upgrade: change the tag to `v0.11.2` in `factory-story.yml` (its 8 references), `factory.yml` and
  `.claude/settings.json`.

## 0.11.1 - 2026-12-16

- A run reads from top to bottom. The list of jobs groups the jobs of each ticket under its name ("BON-253 · Login
  form"), and the graph draws each ticket as one box, Ticket-1 to Ticket-6, with its jobs in the order they run. In
  0.11.0 the graph was one long line of every job, and the list one group, Story. The jobs of the pipeline move to
  the `factory-story.yml` of the project, which calls `factory-plan.yml`, `factory-story-ticket.yml` and
  `factory-final.yml`; the `factory-story.yml` of these standards is gone.
- To upgrade: copy `factory-story.yml` again, and pin its 8 references to the same version; change the tag to
  `v0.11.1` in `factory.yml` and `.claude/settings.json`.

## 0.11.0 - 2026-12-16

- The jobs of a story pipeline say what they do: "Planning the tickets", "BON-209 · Login form",
  "Implementation", "Round 1 / Running the checks", "Security review", "Fixing the red checks", "Merging into the story
  branch". A ticket is one node of the graph, with its title; a level of nesting is gone (`factory-pr.yml`).
- The tickets of a story run one after the other, 6 at most per run, instead of in waves: one node per ticket in the
  graph, and no conflicts between tickets, at the cost of time. The factory no longer reads `**Area:**` nor
  `factory.maxTickets`.
- The summary of the run ends with a table: one row per ticket, its steps round by round, each linked to its log.
- One run per story in the list of runs. The checks of a ticket pull request run in the run of its story (job Running
  the checks, through the action `factory-ci` of the project), not in a CI run of their own; the CI and the Agentic
  PR checks ignore the pull requests into story branches. The launcher deletes its earlier runs that started nothing.
- To upgrade, in this order: add `.github/actions/factory-ci` (template in `templates/github/actions/`) and make the
  CI call it, with `branches-ignore: ['story/**']`; copy `factory-story.yml` and `agentic-pr-checks.yml` again (the
  input `ci` is gone); change the tag to `v0.11.0` in `factory.yml` and `.claude/settings.json`. The first launcher
  run also deletes the earlier launcher runs, which have no job Pipelines started.

## 0.10.1 - 2026-12-16

- A fix of red checks first merges the story branch, as it is, into the branch of the pull request, unless they
  conflict. Tickets of one wave no longer each repair the same check, in ways that then conflict: the fix sees the
  repairs already merged. After that merge, the next review reads the whole diff again. To upgrade: change the tag
  to `v0.10.1` in `factory.yml`, `factory-story.yml` and `.claude/settings.json`.

## 0.10.0 - 2026-12-16

- The pipeline of a story ends when its final pull request merges into the default branch, not when it opens: a
  green run means the story is delivered. The run fails if the pull request is closed, conflicts, loses its
  auto-merge, or has not merged after 20 minutes. To upgrade: change the tag to `v0.10.0` in `factory.yml`,
  `factory-story.yml` and `.claude/settings.json`.

## 0.9.0 - 2026-12-15

- A run name says what it does: "Software factory · ABC-12 · build 3 tickets" or "· final pull request", and
  "Software factory · launcher · ABC-15 Done", "· hourly check" or "· by hand".
- The Linear relay starts the launcher only when an issue moves to Todo, Done or Canceled: no more runs for each
  move of a running pipeline to In Progress or In Review.
- To upgrade: copy `factory.yml` and `factory-story.yml` again, merge, then copy and deploy `linear-to-factory`
  again. In that order: the relay now sends an input that the old `factory.yml` does not declare.

## 0.8.3 - 2026-12-15

- The spec review asks for a "blocked by" relation between stories, not between their tickets, when a story
  needs another one: a ticket is done once merged into its story branch, so a ticket of the other story would start
  without that code in the default branch.

## 0.8.2 - 2026-12-15

- `/spec` moves each ticket it specified to Todo in a factory project too: its last step read as if only the story
  moved, to Spec Review, so the tickets stayed in Backlog and the factory never started them.

## 0.8.1 - 2026-12-15

- The summary of the launcher says why a story has nothing to do: each ticket not done, with its reason, such as
  "still in Backlog".
- The launcher is named "Software factory · launcher" in GitHub Actions, next to the pipelines "Software factory ·
  ABC-12": "Factory" looked like a run of a story. To upgrade: copy `factory.yml` again.

## 0.8.0 - 2026-12-15

- **Breaking.** One run per story, "Software factory · ABC-12", instead of a run per event: its graph shows each
  step of the story (waves of tickets, their sessions, rounds of CI, review and fix, merges, the final pull request,
  the CodeRabbit rounds), and "Re-run failed jobs" retries one. `factory` becomes the launcher: it starts the
  pipeline of each story with work to do, never after a pipeline that failed, and runs only on the relay, by hand and
  every hour. To upgrade: delete `factory-ticket.yml`, `factory-review.yml` and `factory-coderabbit.yml`, copy
  `factory.yml` and the new `factory-story.yml` from the templates, and set its `ci` to the name of the CI.
- The tickets of a story run in waves: a ticket after those that block it, never with one of its area.
- **Breaking.** No CodeRabbit in the factory: its rounds took too long. The final pull request gets its auto-merge as
  soon as every ticket is merged, and the CI of the default branch decides. `templates/coderabbit.yaml` is gone; a
  project may delete its `.coderabbit.yaml` and uninstall CodeRabbit. A review of the whole story is to try next.

## 0.7.1 - 2026-12-15

- The code checklist (`standards/review/code.md`, Data) checks each migration: no data loss without a copy or a
  reason, constraints on tables with rows, long locks, migrations that fail when run twice. The reviewers of each
  ticket now catch what the final pull request no longer stops. A blocking finding is fixed before the merge, or,
  kept after its fixes, listed in the decisions (`standards/review/format.md`).
- The decisions of a final pull request say, for each CodeRabbit finding left, whether the agent declined it, fixed
  it, or did not handle it, with a link to its answer: only the last needs a read.

## 0.7.0 - 2026-12-15

- **Breaking.** The final pull request of a story merges with no human: once CodeRabbit is done, `factory` turns on
  its auto-merge (squash), and the required checks of the default branch decide. A kept blocking finding or a
  destructive migration is listed in the decisions and stops nothing. To upgrade: copy `agentic-pr-checks.yml`
  again (no job `decisions`), and replace the required check `decisions` of the default branch by the CI.
- `notify` in `agentic.config.json`: GitHub logins assigned to the final pull request, so GitHub mails them its merge.

## 0.6.3 - 2026-12-15

- A round of CodeRabbit fixes that changes no file (every finding declined) no longer stops the final pull request.
  CodeRabbit does not review such a commit, so `factory` waited for its review forever; it now keeps the review of
  the commit with the same files.
- Once CodeRabbit has no finding left to fix (none left, or 2 rounds used and the rest in the decisions), `factory`
  dismisses its reviews that request changes: they blocked the merge of the final pull request.

## 0.6.2 - 2026-12-15

- The caller `factory.yml` also runs when the check of CodeRabbit ends on a final pull request. When CodeRabbit
  carries its previous review forward, or is rate limited, its check passes without a review, so no
  `pull_request_review` started `factory`, and asking CodeRabbit again waited for the hourly schedule.

## 0.6.1 - 2026-12-15

- Fixes found by the pilot. The GitHub App of the factory now needs **Actions: read and write**: `factory.py` starts
  the sessions as the App, because a run that `GITHUB_TOKEN` starts sends no `workflow_run` at its end, so a failed
  session never started `factory` again. The caller `factory.yml` grants `actions: read` instead of `write`.
- The agent workflows turn `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB` off. On, Claude Code requires its sandbox, which was
  not installed, so no command ran; installed, it blocks Docker, so the local database. Commands of the agent can
  read its Claude credentials (`docs/factory.md`, Security).
- A ticket whose pull request comes from a branch with a folder (`feature/abc-12-...`, made before the factory) is
  seen as delivered once that pull request is merged, instead of started again.

## 0.6.0 - 2026-12-15

- Set-up: the default branch requires `decisions` but not an up-to-date branch. The access check of a human ticket
  is dropped: a session that still lacks the access fails and says so. `/spec` names `Spec Review` in its rules.
- The factory runs on events: a failed session of `Factory ticket` or `Factory CodeRabbit`, a CodeRabbit review of a
  final pull request, and a change of status in Linear through the new Supabase Edge Function
  `templates/supabase/functions/linear-to-factory`. The schedule of `factory.yml` goes from every 15 minutes to every
  hour, as a safety net. A failed session is tried again at once, on its failure event, instead of one hour later.
- `factory.py` is split into `scripts/factory/`, one module per subject: GitHub, Linear, the review, the stories,
  the tickets, CodeRabbit. The pure decisions (`*_rules.py`) are apart from the calls to GitHub and Linear, the
  prompts are Markdown files in `prompts/`, the tests are in `tests/`, and no line is over 120 characters
  (`check.sh`). The cases of `guard.sh` move to `scripts/guard-cases.txt`. No change of behavior.
- **Breaking:** the factory replaces the local delivery flow. Removed: Codex support and its adapter, the skills
  `implement`, `implement-story`, `review`, `ci` and `ci-review`, the roles `code-explorer` and `screen-checker`, the
  scripts `run-agent.sh`, `trace.sh`, `deliver.sh`, `ci.sh`, `ci-review.sh`, `lock.sh`, `quiet.sh`, `gh-app-token.sh`
  and `install-codex.sh`, the workflow `agentic-review.yml`, the standards `budgets.md`, `traceability.md` and
  `identity.md`, and the Playwright MCP server of the plugin. `init-project.sh` places the factory workflows.
- **Breaking:** the repository is the Claude Code plugin (marketplace source `./`). No generated copy: `adapters/`,
  `scripts/build_adapters.py`, the path tokens and `VERSION` are removed; `roles/` becomes `agents/`; the version is
  in `.claude-plugin/plugin.json`.
- **Breaking:** the factory runs from `factory.py` alone. Removed: the skill `coderabbit`, `coderabbit.sh` and
  `review-inputs.sh` (its job is in `factory.py`). New reusable workflow `factory-coderabbit.yml`: when CodeRabbit
  leaves Critical or Major findings on the final pull request, `factory` starts it; it fixes them through a pull
  request to the story branch with auto-merge and answers each thread, 2 rounds at most, then the findings left join
  the decisions. `factory.yml` needs `checks: read`. Template: `templates/github/workflows/factory-coderabbit.yml`.
- The final pull request lists the decisions of every pull request merged into the story branch, rounds of fixes
  included. Only a kept blocking finding needs the label `approved:factory-decisions`.
- Software factory, in construction (`docs/factory.md`): reusable workflows `factory-review.yml` and
  `factory-fix.yml`. After the CI of a ticket pull request, separate reviewers (code, security, UI, UX, project
  checklists) give one `review` status, and one session fixes what is red: 3 fixes at most for the checks, 2 for the
  findings, then the reviewers keep or remove the code and record the risk. Template:
  `templates/github/workflows/factory-review.yml`.
- Software factory: `factory.yml` starts the ready tickets of every story in `Todo`, in parallel, and opens the final
  pull request; `factory-ticket.yml` implements one ticket and opens its pull request with auto-merge. A new check,
  `decisions`, asks for a human label when a blocking finding was kept.
- Skill `spec`: each ticket declares its area. In a factory project, a missing account becomes a ticket labelled
  `human`, and the story waits in `Spec Review` for the developer.
- Reviewers and CodeRabbit report a rare case only if it can lose data, expose a secret or break the main journey,
  and never ask to document one.

## 0.5.0 - 2026-12-14

- `coderabbit.sh`: reads the findings of the section "Architecture review", Major ones included; they
  were silently ignored. The empty review that CodeRabbit creates with each answer in a thread no longer
  hides the real one. A format that the script does not know is now a blocking `unknown` finding.
- `coderabbit.sh wait`, `wait-replies`: a short network failure no longer stops the wait.
- `coderabbit.sh --self-test`: offline cases of the parser, run by `check.sh`.
- Skill `coderabbit`: reads the findings without a thread every round, and writes the decision on each
  one in the pull request description. A finding of an older commit, checked as fixed on the head, no
  longer prevents success.
- Tests first: a wrong test that is not locked can be corrected in its own justified commit;
  `implement` and the code checklist no longer contradict `delivery.md` on this.
- Tests first: tests check behavior and mock only external boundaries; visual rendering, configuration
  and renames are exempt. The code reviewer checks that each test would fail without its criterion.
- CI review (optional, pilot): the workflow `agentic-review.yml` has an independent reviewer apply the
  code checklist to ticket pull requests, with one thread per finding. New skill `ci-review` (3 rounds):
  the author fixes or disputes, only the reviewer closes. `implement` uses both when the project has the
  workflow, and `review` has a new option `--without <checklist>`. To enable it:
  `init-project.sh <project-dir> --ci-review`, two secrets, and Actions read and write for the GitHub App.
  A branch that changes any workflow then needs a human before its merge (new item of blocking case 2).
- Autonomy: blocking case 5 also covers a check or a blocking review finding that is still there after the
  fix attempts a skill allows; `implement` already used it for checks.
- Skills `implement`, `review` and `coderabbit` are shorter, with the same rules. Rare cases are in
  `references/`, read only when they happen. New scripts: `deliver.sh` (wait for CI, delivery session,
  merge conditions) and `review-inputs.sh` (inputs of a review, shared with the CI review).
- `check.sh` limits the size of the skills: 1300 words for a `SKILL.md`, 500 for a file of `references/`.

## 0.4.0 - 2026-12-14

- `run-agent.sh`, `trace.sh`: the trace splits the tokens by type (`tokens_input`,
  `tokens_cache_read`, `tokens_cache_write`, `tokens_output`); `tokens` stays their total.
- Skill `review`: severity decides from the first round (it did from the third). Only a blocking or
  must-fix finding starts another round; a suggestion alone goes under **Not fixed**.
- Skill `review`: end-to-end tests run in parallel with the reviewers; a failure is a blocking finding.
  `implement` no longer runs them before the review, nor repeats commands already green on its head.
- Skill `review`: for a small screen change, `ui-reviewer` applies both `ui.md` and `ux.md`. Security
  always keeps its own reviewer.
- Skill `implement`: CI fixes and CodeRabbit run in a fresh headless session (new budget kind
  `delivery`: add it to the project's `agentic.config.json`, or the launcher's defaults apply). In
  story mode a green CI starts no session. Commits that session pushes are reviewed before the merge
  (`review --since <commit>`, new option: the rules that apply stay those of the branch base).
- New subagent `screen-checker`: looks at screens for `implement`, so that page trees and screenshots
  stay out of the main session.
- New subagent `code-explorer` and rule `delivery.md` § Context size: `implement` gets a map of the code
  instead of reading it, then opens only the files it changes and one reference.
- `run-agent.sh`: Claude Code runs no longer load the account's claude.ai connectors and skills, nor the
  bundled skills (about 8,000 tokens less on every turn). `AGENTIC_CLAUDE_SETTINGS` changes that.
- New script `quiet.sh` and rule `delivery.md` § Context size: one line on success, the end of the
  output on failure. `ci.sh failed-log` prints 80 lines per job by default (was 150).
- `guard.sh`: no longer takes a jq filter such as `.key` for a key file, nor the lines or commands after
  a `git push` for its arguments (a text with the word `main`, `rm -f`).
- `run-agent.sh`: a run started by another run ends 5 minutes before it at the latest.

## 0.3.0 - 2026-12-13

- Skill `review`: no longer ends after 3 reviews whatever remains, and never stops for a human
  decision. From review 3 on, severity decides: a blocking or must-fix finding is fixed and
  re-reviewed; suggestions go under **Not fixed**, as does a finding whose fixes make no progress. A
  locked test that looks wrong is reported there too: the review finishes, then `implement` blocks
  (`autonomy.md`, case 4).
- `run-agent.sh`: the trace now records the tokens consumed by Claude Code runs, subagents included
  (it was always empty; Codex runs already had it). `implement-story` reports them per ticket and in
  total, and keeps the traces of every launch of a ticket.
- `run-agent.sh`: gives the agent its time limit in `AGENTIC_DEADLINE`; `review` starts no fix in the
  last 30 minutes and stops waiting for reviewers in the last 10, so that it can report.
- Skill `review`: its report starts with `Review complete.` or `Review incomplete: <reviewers>.`.
  `implement` does not merge a ticket into its story after an incomplete review, and blocks instead.
- `run-agent.sh`: a Claude Code run stopped before its JSON result (time limit) now leaves a trace;
  `trace.json` was empty.

## 0.2.0 - 2026-12-13

- Skill `plan-prd`: reviews a human-written PRD and the screens of the app to build, writes the final
  PRD, stops until a human validates it, then creates the plan in Linear
  (`plan-prd approved <prd>` from another session). Screens are read from `docs/design/` by default.
  It starts by adding `docs/prd*.md`, `docs/design/` and `.mcp.json` to the project's `.gitignore`:
  the PRD stays local, without a pull request. New reviewer `prd-reviewer` and checklist
  `standards/review/prd.md`.
- `standards/planning.md`: PRD, Linear and report rules shared by `discovery` and `plan-prd`,
  extracted from `discovery`. A PRD that Git ignores is local: no pull request, and a human validates
  it before anything is created in Linear, with `discovery` too. `discovery` now also resumes the
  open pull request of a PRD, requires an `## Assumptions` section in it, lists the Linear items a
  PRD no longer contains, and records interactive runs with `trace.sh`.
- `run-agent.sh`: sets `AGENTIC_PR_FILE`, where a skill can write its pull request number so that the
  run is recorded there, or `none` when it has no pull request. Without it, nothing changes. New
  result `awaiting_validation` (exit code 5) for a run that stops for a human's validation.
- Workflows: `actions/checkout` v4 → v5 (Node.js 20 is deprecated on GitHub runners), in this
  repository's check and in the `agentic-pr-checks.yml` template.
- `templates/coderabbit.yaml`: deprecated `reviews.request_changes_workflow` replaced by
  `reviews.auto_approvals.enabled` (same behavior).

## 0.1.0 - 2026-12-12

First version, extracted and generalized from the Payli tooling.

- Standards: autonomy (closed list of blocking cases, assumptions), delivery (CodeRabbit only on
  pull requests to the default branch, Definition of Ready), project contract, guardrails, budgets,
  agent identity (GitHub App), traceability; review checklists for code, security, UI, UX and spec.
- Skills: `spec`, `implement`, `implement-story`, `review`, `ci`, `coderabbit`, `discovery`.
- Reviewers: `spec-reviewer`, `code-reviewer`, `security-reviewer`, `ui-reviewer`, `ux-reviewer`,
  `checklist-reviewer`.
- Scripts: `guard.sh` (pre-tool hook with self-test), `run-agent.sh` (headless runs with budgets,
  identity and trace), `trace.sh`, `gh-app-token.sh`, `ci.sh`, `coderabbit.sh`, `lock.sh`,
  `build_adapters.py`, `install-codex.sh`, `init-project.sh`, `check.sh`.
- Adapters: Claude Code plugin `agentic` (marketplace in this repository) and Codex files.
