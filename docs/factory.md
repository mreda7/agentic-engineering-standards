# Software factory

> **Status: in construction.** The pipeline of a story (v0.8.0) is built, and not tried on GitHub yet. See
> [Build order](#build-order).

The factory turns specified stories into pull requests ready for a human, in the cloud, one ticket after the
other. A developer acts at the start (validate the spec) and at the end (review the final pull request).

## Principles

1. **GitHub does what it can:** waiting, blocking a merge, merging, limiting jobs.
2. **A script decides** what must be predictable: which ticket starts, when to stop.
3. **An agent judges:** writing code, reviewing, fixing.
4. **One run per story, and the state outside it.** The pipeline of a story carries it, so that a human follows it
   in one place. Linear says what to do, GitHub what is done (branches, pull requests, statuses): a pipeline that
   stops is started again and goes on from there.

## Flow

```
Developer  runs /spec on the story, reads the assumptions, moves the story to Todo
factory    the launcher starts the pipeline of the story: one run, "Software factory · ABC-12 · build 3 tickets"
plan       puts the ready tickets in order, 6 at most
update     a story that resumes takes in first what merged into the default branch since it started (as below)
ticket     one after the other: one session (tests, then code) → pull request to the story branch,
           then rounds of checks, review and fix → auto-merge into the story branch
update     the default branch moved (another story merged) → merges it into the story branch: an agent resolves
           the conflicts, the migrations of the story get a later version, the checks run on both, fixes if red
final      no ticket left → opens the final pull request, with its auto-merge, and waits for its merge
GitHub     merges it into the default branch once its CI passes, mails the developer
```

In GitHub Actions, the run of the story shows each of these steps as a job: passed, running, failed or skipped.

**Run names.** A name says what the run does; GitHub's icon says how it goes (running, succeeded, failed, canceled).

| Run                                                 | Means                                             |
| --------------------------------------------------- | ------------------------------------------------- |
| Software factory · ABC-12 · build 3 tickets         | the pipeline of the story carries 3 tickets        |
| Software factory · ABC-12 · final pull request      | its tickets are done: it opens or finishes the final pull request |
| Software factory · launcher · ABC-15 Done           | the launcher, started by this change in Linear     |
| Software factory · launcher · hourly check          | the launcher, started by its schedule              |
"Re-run failed jobs" retries a step.

## Statuses of a story

| Status        | Meaning                           | Set by    |
| ------------- | --------------------------------- | --------- |
| `Backlog`     | Not specified                     | planning  |
| `Spec Review` | Specified, assumptions to read    | `/spec`   |
| `Todo`        | **Go: the factory may start**     | developer |
| `In Progress` | At least one ticket started       | Linear    |
| `In Review`   | Final pull request open           | Linear    |

**Tickets.** `/spec` moves each ticket it specified to `Todo`; only the story waits in `Spec Review`. A ticket starts
when both are `Todo` or further, so the developer moves the story alone. A ticket still in `Backlog`, added later for
example, is not specified: `factory` does not start it, and says so in the summary of its run.

**Human tickets.** When a story needs an account, a secret or a permission, `/spec` still completes the spec and
creates a ticket labelled `human`: steps, exact secret names, where to put them (never in Linear). It blocks only the
tickets that need it. A need shared by several stories gets one ticket, on the milestone. When it is done, the
tickets it blocks start; if the access still fails, their session fails and says so. A task that only the hosted
environments or the launch need (hosted secrets, production settings, checks on real devices) gets no parent and no
relation, on the launch milestone (`planning.md` § PRD), which `/plan-prd` and `/discovery` plan last: an open
`human` ticket in a story keeps its final pull request from opening, and the stories it blocks wait.

## Workflows

A project has three: `factory` (the launcher), `factory-story` (the pipeline) and `agentic-pr-checks`. The jobs of
the pipeline are in its `factory-story`, at the top of the run: each calls a reusable workflow of these standards, at
a pinned version (`factory-plan`, `factory-story-ticket` for each ticket, `factory-update`, `factory-final`). `factory.py` makes the
decisions.

| Workflow  | Started by                                             | Does                                        | Agent |
| --------- | ------------------------------------------------------ | ------------------------------------------- | ----- |
| `factory` | a move to `Todo`, `Done` or `Canceled` in Linear (through the relay); every hour as a safety net; by hand | starts the pipeline of each story that has work to do and none running | no |
| `factory-story` | `factory`, or by hand with the story identifier | the whole story, in one run              | yes   |

The jobs of a pipeline:

| Job | Does |
| --- | --- |
| Planning the tickets | reads Linear, creates the story branch, puts the tickets in order (6 at most) |
| ABC-13 · title | one ticket, after the one before it: the jobs below |
| Updating from main, first | before the first ticket, if the story already has a branch and the default branch moved: the same jobs as the update at the end. The tickets wait for it, and none starts if it fails |
| Implementation | one session writes the tests, then the code, and opens the pull request |
| Implementation, second attempt | only if the first failed: continues from its branch |
| Round n | Running the checks, then Reviews (Code review, Security review…, Review verdict), then a fix if something is red: Fixing the red checks, Fixing the review findings or Removing the refused code |
| Merging into the story branch | waits for the auto-merge of the pull request; merges it if the auto-merge has not started 2 minutes after the pull request is ready |
| Updating from main | once every ticket is merged, if the default branch moved: Merging the default branch (a script; an agent for the conflicts), Opening the pull request, rounds without reviewers (the checks judge), Merging into the story branch |
| Final pull request | opens or refreshes it, the decisions in its description, turns on its auto-merge, and waits for its merge |

**Following a run.** The list of jobs groups the jobs of each ticket under its name, "ABC-13 · title", in the order
they run. In the graph, each ticket is one box, Ticket-1 to Ticket-6, with its jobs inside, from Writing tests and
code to Merging into the story branch. The summary of the run ends with its report: the story with its totals
(tickets merged, time, Claude sessions, tokens, cost in dollars), one row per ticket (result, time, rounds, tokens,
cost), and under each ticket, folded, its steps round by round (✅ ❌ ⏳) with their time, tokens and cost, each a link
to the log of its job. GitHub shows it once the run ends. The cost is what Claude Code counts at API prices: on a
subscription, it measures use, not a bill.

How GitHub draws a run decides the shape of `factory-story`: the list of jobs groups by the jobs at the top of the
run, so the tickets are there; the graph draws the jobs of a matrix in a box and flattens the other calls, so each
ticket is a matrix of one entry; a box is titled by a fixed name only, else by its job id, hence Ticket-1; and it lists
its jobs by job id, so the ids are numbered in the order the jobs run.

**One run per story, nothing else.** The checks of the tickets run in the run of their story, and the launcher
deletes its earlier runs that started nothing: the list of runs of the project shows the pipelines, the runs that
started them, and the CI of the final pull requests and of the humans.

**One ticket at a time.** The tickets run one after the other, each after the tickets that block it, 6 at most per
run: the graph reads from left to right, one box per ticket, and each ticket starts from a story branch that already
has the tickets before it, so tickets do not conflict with each other. The price is time: a run lasts the sum of its
tickets. A ticket that waits for something outside the pipeline (a human ticket, another story), or the seventh, is
left out: the launcher starts a new pipeline once it is free.

**The checks run in the pipeline.** The job Running the checks of a round runs the action `factory-ci` of the
project on the head of the pull request, after `factory-setup`, with no secret. A red check leaves the job green, with
an annotation: the round goes on to Fixing the red checks, and the run ends green once it is fixed. The CI workflow
of the project calls the same action, and ignores the pull requests into story branches: GitHub cannot show the run
of another workflow inside this one, and a reusable workflow of these standards cannot call the CI of the project.

**When the launcher starts a pipeline.** The story is in `Todo`, `In Progress` or `In Review`, no pipeline of it is
running, and it has a ticket to carry or a final pull request to open or to finish. After a pipeline that failed,
never on its own: a human looks, then re-runs its failed jobs or starts it again. The summary of each run says why.

**A ticket is ready when** it is `Todo`, its story is `Todo` or `In Progress`, and everything that blocks it is done
or planned before it in the run.

## Reviewers

Each has a fresh, read-only session. Changed files select them, not an agent.

| Reviewer           | Runs when                                      |
| ------------------ | ---------------------------------------------- |
| Code               | always                                         |
| Security           | always, except for a documentation-only change |
| UI                 | a screen changes                               |
| UX                 | a screen changes                               |
| Project checklists | a file matches their `paths` (front matter); without `paths`, always |

UI and UX judge screenshots taken by the end-to-end tests. In a project that starts from an existing UI
(`existingUi`), they also get the screenshots of the base of the pull request, taken by its `screen-tour`
command, and compare the two. After a fix, a reviewer checks its earlier findings and
the new commits only. The required check is `review`, which waits for all of them. Findings and decisions are in one
comment of the pull request.

## Limits

| Still there                  | Fixes at most | Then                                                         |
| ---------------------------- | ------------- | ------------------------------------------------------------ |
| Red build or tests           | 3             | the ticket stops; those that do not depend on it continue     |
| Blocking or must-fix finding | 2             | the reviewer decides, records it, and the ticket is merged    |
| Suggestion                   | 0             | recorded                                                     |

**A fix of red checks starts from the story branch as it is.** The pipeline first merges the story branch into the
branch of the pull request, unless they conflict. A check that a ticket merged since has repaired is not repaired a
second time, in another way, which would then conflict. After that merge, the next review reads the whole diff again.

**The reviewer decides**, never the author of the code: **keep** the code and record the risk, or **remove** the part
concerned, through `fix`. The final pull request lists what to redo in a new ticket.

A session that does not finish pushes its commits, and the job Implementation, second attempt, continues from the branch. After two
failed sessions, the ticket stops, with the tickets that wait for it; the others go on. A conflict with the story
branch stops it too: resolve it on the branch of its pull request, then start the pipeline of the story again, not
"Re-run failed jobs": the new head needs its CI and its review, and the new run takes the pull request where it is.

## Final pull request

- The description starts with the decisions: ticket, remaining problem, choice, risk, how to reverse it.
- It stays a draft if a ticket stopped.
- Once every ticket is merged, the pipeline turns on its auto-merge (squash), with no human: the required checks of
  the default branch decide. A kept blocking finding or a destructive migration is listed, and stops nothing. The
  pipeline first assigns the pull request to the GitHub logins of `notify` in `agentic.config.json`, so GitHub mails
  them the merge.
- Before it, the story branch takes in the default branch (job Updating from main): stories run in parallel, and
  another one may have merged meanwhile. A story that resumes does it also before its first ticket (job
  Update-first), so that its tickets build on the default branch of today, and a conflict comes up early and small;
  the update at the end then usually has nothing to do. A script merges it on `update/<head>` (never the story identifier: Linear would
  move the story to Done at its merge). With conflicts, the project is set up on the story head first, then the
  merge is done again and an agent resolves the
  conflicts, keeping both intentions; the migrations of the story that would run before the last one of the default
  branch get a later version, so they apply in order. Its pull request into the story branch has the rounds of a
  ticket, up to 4, without reviewers: the code of the default branch is already reviewed, and the checks judge the
  merge. It merges with a merge commit, not a squash, so that the default branch stays an ancestor of the story.
- The run of the story ends when the final pull request merges: green, the story is in the default branch. It fails
  if the pull request is closed, conflicts with the default branch, loses its auto-merge, or has not merged after
  20 minutes (a red check, seen only then). A story that merged between the update and the final merge is not taken
  in: the CI of the final pull request then decides, and a conflict ends the run; the next run updates again.
- No external reviewer on it for now: each ticket was reviewed by the reviewers of the factory. A review of the whole
  story (Claude's code review, or a reviewer of the factory) is to try next.

## Set up a project

1. Create a GitHub App for the factory, installed on the project only: Contents, Pull requests, Actions and Workflows
   (read and write), nothing else. It pushes and opens the pull requests, so that the CI of the final one runs (what
   `GITHUB_TOKEN` does starts no workflow), starts the pipelines, and deletes the launcher runs that started nothing.
   Only the update of a story branch asks for Workflows: GitHub refuses an App the push of a merge that brings in
   changed workflows of the default branch.
2. Copy `factory.yml`, `factory-story.yml` and `agentic-pr-checks.yml` from
   [the templates](../templates/github/workflows/), and add the variables and secrets that `factory-story.yml` lists.
3. Add `.github/actions/factory-setup/action.yml`, which installs the project and what its tests need.
4. Move the checks of the CI into `.github/actions/factory-ci/action.yml`
   ([template](../templates/github/actions/factory-ci/action.yml)), which uploads the screenshots of the end-to-end
   tests under the artifact named in its input `screenshots`. Make the CI workflow call it, and add
   `branches-ignore: ['story/**']` to its `pull_request` trigger.
5. Allow auto-merge and squash merging, and turn on "Automatically delete head branches" (Settings > General > Pull
   Requests): each ticket branch, then the story branch, goes once merged. Protect the story branches with a ruleset
   that requires the check `review` and no other: without it, the pipeline opens the pull requests of the tickets but
   does not merge them, and the CI, which ignores them, would never post another. Require the CI on the default
   branch, without it the final pull request does not merge, but not an up-to-date branch: the story branch refuses
   direct pushes, and the CI of a pull request already runs on its merge with the default branch.
6. In Linear, add the status `Spec Review`, set `tracker.statuses.specReview` in `agentic.config.json`, and connect the
   GitHub integration.
7. Add the Linear relay (below), so that a story moved to `Todo` starts at once instead of within the hour.

### Linear relay

Linear cannot start a GitHub workflow: its webhook sends no token. A Supabase Edge Function receives it, checks its
signature, and starts the launcher (`factory.yml`) when an issue moves to `Todo` (a go), or to `Done` or `Canceled`
(a blocker lifted). It ignores the other moves, such as those of a running pipeline to `In Progress` or `In Review`.
With a Linear key, a move to `Done` or `Canceled` starts the launcher only if it can start work: the issue blocks an
open issue, or it is a ticket of an open story whose pipeline is not running (a stopped ticket merged by a human). A
ticket of a running pipeline is followed by that pipeline.

1. Copy [`linear-to-factory`](../templates/supabase/functions/linear-to-factory/) (without `relay.test.ts`) to
   `supabase/functions/`, and set `verify_jwt` to `false` for it in the Supabase config: Linear sends no Supabase key.
2. Create a fine-grained GitHub token for the project only, with Actions: read and write.
3. In Linear, Settings > API > New webhook: the URL `https://<project>.supabase.co/functions/v1/linear-to-factory`,
   the team of the project, the events on issues. Keep its signing secret.
4. `supabase secrets set LINEAR_WEBHOOK_SECRET=… GITHUB_TOKEN=… GITHUB_REPO=owner/name LINEAR_API_KEY=…` (a Linear
   key with Read; optional, it saves a launcher run per ticket merged), then `supabase functions deploy
   linear-to-factory`.

A free Supabase project is paused after a week of inactivity: the hourly schedule then still starts the launcher.

## Security

- The default and story branches are protected, with required checks.
- The agent acts through a GitHub App. Its tokens leave out the Workflows permission, except the update of a story
  branch, which pushes only if its workflows are those of the default branch.
- A job that runs the code of a branch has no token that can push or merge: a separate job pushes.
- Commands of the agent can read its Claude credentials (`CLAUDE_CODE_OAUTH_TOKEN`): hiding them needs the sandbox of
  Claude Code, which blocks Docker, so the local database of the project. Replace the token if a session may have
  leaked it.
- Forks and unknown users never start an agent.
- In a public repository, logs and pull requests are public: no sensitive data in tickets. An exposed secret alerts a
  human at once, and is replaced.

## Claude only

The factory runs Claude through `claude-code-action`. The Claude Code plugin of these standards gives the developer
`/spec` and the planning skills (`/discovery`, `/plan-prd`); the factory reads its reviewer roles.

## Cost

Measured on showroom (story M2-US1, 2 tickets in a row, before the pipeline): about 27 minutes up to the final pull
request, then 10 minutes or more per CodeRabbit round, now gone. A ticket took 10 to 17 minutes: session 6 to 8, CI 2 to 6,
review 1 to 2.

- The run of a pipeline uses no runner; only its jobs do. The Claude sessions are the same as before the pipeline.
- Runner time spent waiting: the CI of each round. Standard GitHub-hosted
  runners are free in a public repository; in a private one, Linux costs $0.006 a minute.
- A waiting job takes one of the concurrent jobs of the plan: 20 on GitHub Free.

## Build order

1. Branch protection, required checks, auto-merge.
2. `review` and `fix`.
3. `ticket`, started by hand.
4. `factory` on one story, 3 tickets in parallel; then several stories, then milestones.
5. Events instead of the schedule: GitHub events, and a Supabase relay for Linear. The schedule stays as a safety net.
6. One pipeline per story (v0.8.0): one run that a human can follow, instead of a run per event.

## Remaining work

- Everything in § To test in the pilot.

## Pilot on showroom

Remove this section after the pilot. Version: `v0.8.0`. Showroom already runs `v0.7.1` (App, secrets, setup action,
rulesets, Linear, relay): only the workflows change.

1. **One pull request in showroom**, on a branch from `main`: delete `factory-ticket.yml`, `factory-review.yml` and
   `factory-coderabbit.yml` from `.github/workflows/`, and `.coderabbit.yaml`; replace `factory.yml` by the template, and add
   `factory-story.yml` with `ci` set to the `name` of its CI; set the `ref` of `.claude/settings.json` to `v0.8.0`.
2. **Before the merge**, let no story run: no story in `Todo` or `In Progress`, or a run of `Factory ticket` or
   `Factory review` still going.
3. **Run.** Move a small specified story to `Todo` in Linear. In GitHub Actions, follow one run, "Software factory ·
   BON-…", and its graph.
4. Check the list below, and note each answer in the pull request of the pilot.

## To test in the pilot

- `$/.github/workflows/…` calls the reusable workflows of these standards at the same commit, at every level.
- The list of jobs groups each ticket under its name; the graph shows one box per ticket, Ticket-1 to Ticket-6, with
  its jobs inside in the order they run; an unused slot shows as a skipped job.
- The checks of a ticket run in its round: `factory-ci` fails on a red check, the round fixes it, the run ends green;
  the UI and UX reviewers get the screenshots; no CI or Agentic PR checks run appears for a ticket pull request.
- The launcher deletes its earlier runs that started nothing, and keeps those with the job Pipelines started.
- The report of the summary lists every ticket and its steps: `actions: read` lets the final job list them and
  download the numbers of each Claude session (artifacts `usage-*`: the last message of its execution file, never
  its transcript).
- A ticket starts once the one before it has merged, or stopped: a stopped ticket stops only those that wait for it.
- A status posted by the pipeline satisfies the required check `review`, and the job Merging into the story branch sees the auto-merge.
- The agent of `fix` can run the project's checks, its local database included.
- A story moved to `Todo` in Linear starts the launcher through the relay, which starts the pipeline; the hourly
  launcher starts nothing while it runs, and nothing after it failed.
- The final pull request merges once its CI passes, GitHub mails its assignees the merge, and the run of the story
  ends then, green.
- Installing the project is fast enough on a GitHub runner. If not, consider Cursor cloud agents for `ticket`.
