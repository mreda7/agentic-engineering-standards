# Software factory

> **Status: in construction.** The pipeline of a story (v0.8.0) is built, and not tried on GitHub yet. See
> [Build order](#build-order).

The factory turns specified stories into pull requests ready for a human, in the cloud, with many tickets in
parallel. A developer acts at the start (validate the spec) and at the end (review the final pull request).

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
factory    the launcher starts the pipeline of the story: one run, "Software factory · ABC-12"
plan       sorts the ready tickets into waves
wave       per ticket, in parallel: one session (tests, then code) → pull request to the story branch,
           then rounds of CI, review and fix → auto-merge into the story branch
final      no ticket left → opens the final pull request
coderabbit up to 2 rounds of fixes, each a pull request to the story branch with its own rounds
merge      auto-merge into the default branch, GitHub mails the developer
```

In GitHub Actions, the run of the story shows each of these steps as a job: passed, running, failed or skipped.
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
tickets it blocks start; if the access still fails, their session fails and says so.

## Workflows

A project has three: `factory` (the launcher), `factory-story` (the pipeline) and `agentic-pr-checks`. The rest are
reusable workflows of these standards, called by the pipeline at a pinned version. `factory.py` makes the decisions.

| Workflow  | Started by                                             | Does                                        | Agent |
| --------- | ------------------------------------------------------ | ------------------------------------------- | ----- |
| `factory` | a change of status in Linear (through the relay); every hour as a safety net; by hand | starts the pipeline of each story that has work to do and none running | no |
| `factory-story` | `factory`, or by hand with the story identifier | the whole story, in one run              | yes   |

The jobs of a pipeline:

| Job | Does |
| --- | --- |
| Plan | reads Linear, creates the story branch, sorts the tickets into waves (5 at most) |
| Wave n · ticket | Implement (one session), Implement again if it failed, then the rounds of its pull request |
| Round n | CI (waits for the CI of the head), Review (the reviewers), Fix (one session, if something is red) |
| Merge | waits for the auto-merge of the pull request into the story branch |
| Final pull request | opens or refreshes it |
| CodeRabbit round n | waits for its verdict; if Critical or Major findings are left, Fix, then the rounds of that pull request |
| Merge | once CodeRabbit is done, the decisions in the description, then the auto-merge |

**Waves.** A ticket runs after the tickets that block it, and never in the same wave as a ticket of the same area
(`**Area:**` in its spec; without it, the ticket is alone in its wave). At most `factory.maxTickets` tickets run at
once (`agentic.config.json`, 3 by default), per story. A ticket that waits for something outside the pipeline (a
human ticket, another story) is left out: the launcher starts a new pipeline once it is free.

**The CI is not a job of the pipeline**: GitHub does not let a reusable workflow call the CI of the project, whose
name changes from one project to the next. The CI runs on the pull request as usual, and the job CI waits for it,
a few minutes. The pipeline gets the name of that workflow in `ci`.

**When the launcher starts a pipeline.** The story is in `Todo`, `In Progress` or `In Review`, no pipeline of it is
running, and it has a ticket to carry or a final pull request to open or to finish. After a pipeline that failed,
never on its own: a human looks, then re-runs its failed jobs or starts it again. The summary of each run says why.

**A ticket is ready when** it is `Todo`, its story is `Todo` or `In Progress`, and everything that blocks it is done
or planned in an earlier wave.

## Reviewers

Each has a fresh, read-only session. Changed files select them, not an agent.

| Reviewer           | Runs when                                      |
| ------------------ | ---------------------------------------------- |
| Code               | always                                         |
| Security           | always, except for a documentation-only change |
| UI                 | a screen changes                               |
| UX                 | a screen changes                               |
| Project checklists | a file matches their `paths` (front matter); without `paths`, always |

UI and UX judge screenshots taken by the end-to-end tests. After a fix, a reviewer checks its earlier findings and
the new commits only. The required check is `review`, which waits for all of them. Findings and decisions are in one
comment of the pull request.

## Limits

| Still there                  | Fixes at most | Then                                                         |
| ---------------------------- | ------------- | ------------------------------------------------------------ |
| Red build or tests           | 3             | the ticket stops; those that do not depend on it continue     |
| Blocking or must-fix finding | 2             | the reviewer decides, records it, and the ticket is merged    |
| Suggestion                   | 0             | recorded                                                     |
| CodeRabbit Critical or Major finding, on the final pull request | 2 rounds | joins the decisions |

**The reviewer decides**, never the author of the code: **keep** the code and record the risk, or **remove** the part
concerned, through `fix`. The final pull request lists what to redo in a new ticket.

A session that does not finish pushes its commits, and the job Implement again continues from the branch. After two
failed sessions, the ticket stops, with the tickets that wait for it; the others go on. A conflict with the story
branch stops it too: resolve it on the branch of its pull request, then re-run the failed jobs of the pipeline.

## Final pull request

- The description starts with the decisions: ticket, remaining problem, choice, risk, how to reverse it.
- It stays a draft if a ticket stopped.
- CodeRabbit reviews it. When its review of the last commit leaves Critical or Major findings, the pipeline runs a
  round of fixes: the agent fixes what is true and declines what is wrong, in a pull request to the story branch that
  goes through its rounds like a ticket, and answers each thread. After 2 rounds, the findings left join the
  decisions. When CodeRabbit did not review the last commit (its check also passes when it carries its previous review
  forward or is rate limited), the pipeline asks it once more. A commit that changes no file, such as a round that
  only declined findings, keeps the review of the commit before it. Once nothing is left to fix, the pipeline
  dismisses the CodeRabbit reviews that request changes, which would block the merge.
- Then the pipeline turns on its auto-merge (squash), with no human: the required checks of the default branch decide.
  A kept blocking finding or a destructive migration is listed, and stops nothing. Each CodeRabbit finding left says
  whether the agent declined it, fixed it, or did not handle it, with a link to its answer. The pipeline first assigns the
  pull request to the GitHub logins of `notify` in `agentic.config.json`, so GitHub mails them the merge.

## Set up a project

1. Create a GitHub App for the factory, installed on the project only: Contents, Pull requests and Actions (read and
   write), nothing else. It pushes and opens the pull requests, so that their CI runs (what `GITHUB_TOKEN` does starts
   no workflow), and starts the pipelines.
2. Copy `factory.yml`, `factory-story.yml` and `agentic-pr-checks.yml` from
   [the templates](../templates/github/workflows/), and add the variables and secrets that `factory-story.yml` lists.
   Set its `ci` to the `name` of the workflow of the CI.
3. Add `.github/actions/factory-setup/action.yml`, which installs the project and what its tests need.
4. Make the end-to-end tests upload their screenshots as the artifact `screenshots`.
5. Allow auto-merge and squash merging. Protect the story branches with a ruleset that requires the check `review`:
   without it, the pipeline opens the pull requests of the tickets but does not merge them. Require the CI on the default branch, without
   it the final pull request does not merge, but not an up-to-date branch: the story branch refuses direct pushes, and the CI of a pull request already runs on
   its merge with the default branch.
6. In Linear, add the status `Spec Review`, set `tracker.statuses.specReview` in `agentic.config.json`, and connect the
   GitHub integration.
7. Add the Linear relay (below), so that a story moved to `Todo` starts at once instead of within the hour.

### Linear relay

Linear cannot start a GitHub workflow: its webhook sends no token. A Supabase Edge Function receives it, checks its
signature, and starts the launcher `Factory` when an issue changes status.

1. Copy [`linear-to-factory`](../templates/supabase/functions/linear-to-factory/) (without `relay.test.ts`) to
   `supabase/functions/`, and set `verify_jwt` to `false` for it in the Supabase config: Linear sends no Supabase key.
2. Create a fine-grained GitHub token for the project only, with Actions: read and write.
3. In Linear, Settings > API > New webhook: the URL `https://<project>.supabase.co/functions/v1/linear-to-factory`,
   the team of the project, the events on issues. Keep its signing secret.
4. `supabase secrets set LINEAR_WEBHOOK_SECRET=… GITHUB_TOKEN=… GITHUB_REPO=owner/name`, then
   `supabase functions deploy linear-to-factory`.

A free Supabase project is paused after a week of inactivity: the hourly schedule then still starts the launcher.

## Security

- The default and story branches are protected, with required checks.
- The agent acts through a GitHub App, without the Workflows permission.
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
request, then about 10 minutes per CodeRabbit round. A ticket took 10 to 17 minutes: session 6 to 8, CI 2 to 6,
review 1 to 2.

- The run of a pipeline uses no runner; only its jobs do. The Claude sessions are the same as before the pipeline.
- Runner time spent waiting: the CI of each round, and CodeRabbit (5 to 10 minutes a round). Standard GitHub-hosted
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
   `factory-coderabbit.yml` from `.github/workflows/`; replace `factory.yml` by the template, and add
   `factory-story.yml` with `ci` set to the `name` of its CI; set the `ref` of `.claude/settings.json` to `v0.8.0`.
2. **Before the merge**, let no story run: no story in `Todo` or `In Progress`, or a run of `Factory ticket` or
   `Factory review` still going.
3. **Run.** Move a small specified story to `Todo` in Linear. In GitHub Actions, follow one run, "Software factory ·
   BON-…", and its graph.
4. Check the list below, and note each answer in the pull request of the pilot.

## To test in the pilot

- `$/.github/workflows/…` calls the reusable workflows of these standards at the same commit, at every level.
- The graph of a run shows the waves, the rounds and their jobs; a matrix of reusable workflows works with
  `max-parallel` from an output.
- The jobs of a ticket in a later wave wait for the merge of the tickets it waits for.
- A status posted by the pipeline satisfies the required check `review`, and the job Merge sees the auto-merge.
- The agent of `fix` can run the project's checks, its local database included.
- On the final pull request, the round of fixes merges into the story branch, its answers reach the threads, and
  CodeRabbit answers a `@coderabbitai review` written by the GitHub App.
- A story moved to `Todo` in Linear starts the launcher through the relay, which starts the pipeline; the hourly
  launcher starts nothing while it runs, and nothing after it failed.
- The final pull request merges once CodeRabbit is done, and GitHub mails its assignees the merge.
- Installing the project is fast enough on a GitHub runner. If not, consider Cursor cloud agents for `ticket`.
