# Software factory

> **Status: in construction.** The four workflows are built, and not tried on GitHub yet. See [Build order](#build-order).

The factory turns specified stories into pull requests ready for a human, in the cloud, with many tickets in
parallel. A developer acts at the start (validate the spec) and at the end (review the final pull request).

## Principles

1. **GitHub does what it can:** waiting, blocking a merge, merging, limiting jobs.
2. **A script decides** what must be predictable: which ticket starts, when to stop.
3. **An agent judges:** writing code, reviewing, fixing.
4. **No session carries the flow.** Each does one thing, leaves its result on GitHub and ends. Linear says what to
   do, GitHub what is done: any run can be lost and started again.

## Flow

```
Developer  runs /spec on the story, reads the assumptions, moves the story to Todo
factory    starts every ready ticket, in parallel
ticket     one session: tests, then code → pull request to the story branch
CI+review  checks, green or red
fix        if red: one session fixes everything that is red
GitHub     auto-merge into the story branch → wakes factory
factory    no ticket left to run → opens the final pull request
coderabbit up to 2 rounds of fixes
GitHub     auto-merge into the default branch, mails the developer
```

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

| Workflow  | Started by                                             | Does                                        | Agent |
| --------- | ------------------------------------------------------ | ------------------------------------------- | ----- |
| `factory` | a change of status in Linear (through the relay), a merge into a story branch, a failed session, a CodeRabbit review of a final pull request; every hour as a safety net | starts ready tickets, opens the final pull request | no |
| `ticket`  | `factory`                                              | implements one ticket, opens its pull request | yes |
| `review`  | end of the CI of a ticket pull request                 | if green, runs the reviewers, gives one check | yes |
| `fix`     | `review`, when the CI or a finding is red              | fixes, pushes once                          | yes   |
| `coderabbit` | `factory`, when CodeRabbit left Critical or Major findings on the last commit of a final pull request | fixes them in a pull request to the story branch, answers each thread | yes |

`factory` only reads Linear: the GitHub integration of Linear moves the tickets. The summary of each of its runs says
where every ticket is, and why.

They live here as reusable workflows; a project calls them at a pinned version. `factory.py` makes the decisions.

**A ticket is ready when** it is `Todo`, its story is `Todo` or `In Progress`, everything that blocks it is done, it has
no active run, no running ticket of the story touches the same area (`**Area:**` in its spec; without it, the ticket
runs alone in its story), and the limit of parallel tickets is not reached (`factory.maxTickets` in
`agentic.config.json`, 3 by default).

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

A session that does not finish pushes its commits; its failure starts `factory`, and a new session continues from
the branch. After two
failed sessions, the ticket stops. A conflict with the story branch stops it too: resolve it on the branch of its pull
request, or close that pull request. To start a ticket again by hand: run the workflow `Factory ticket`.

## Final pull request

- The description starts with the decisions: ticket, remaining problem, choice, risk, how to reverse it.
- It stays a draft if a ticket stopped.
- CodeRabbit reviews it. When its review of the last commit leaves Critical or Major findings, `factory` starts
  `coderabbit`: the agent fixes what is true and declines what is wrong, in a pull request to the story branch that
  goes through CI and `review` like a ticket, and answers each thread. After 2 rounds, the findings left join the
  decisions. When CodeRabbit did not review the last commit (its check also passes when it carries its previous review
  forward or is rate limited), `factory` asks it once more, as soon as that check ends. A commit that changes no
  file, such as a round that only declined findings, keeps the review of the commit before it. Once nothing is
  left to fix, `factory` dismisses the CodeRabbit reviews that request changes, which would block the merge.
- Then `factory` turns on its auto-merge (squash), with no human: the required checks of the default branch decide.
  A kept blocking finding or a destructive migration is listed, and stops nothing. Each CodeRabbit finding left says
  whether the agent declined it, fixed it, or did not handle it, with a link to its answer. `factory` first assigns the
  pull request to the GitHub logins of `notify` in `agentic.config.json`, so GitHub mails them the merge.

## Set up a project

1. Create a GitHub App for the factory, installed on the project only: Contents, Pull requests and Actions (read and
   write), nothing else. Actions lets it start the sessions: a run that `GITHUB_TOKEN` starts sends no `workflow_run`
   at its end, so its failure would not start `factory` again.
2. Copy `factory.yml`, `factory-ticket.yml`, `factory-review.yml`, `factory-coderabbit.yml` and `agentic-pr-checks.yml` from
   [the templates](../templates/github/workflows/), and add the variables and secrets that `factory-review.yml` lists.
3. Add `.github/actions/factory-setup/action.yml`, which installs the project and what its tests need.
4. Make the end-to-end tests upload their screenshots as the artifact `screenshots`.
5. Allow auto-merge and squash merging. Protect the story branches with a ruleset that requires the check `review`:
   without it, `ticket` opens its pull requests but does not merge them. Require the CI on the default branch, without
   it the final pull request does not merge, but not an up-to-date branch: the story branch refuses direct pushes, and the CI of a pull request already runs on
   its merge with the default branch.
6. In Linear, add the status `Spec Review`, set `tracker.statuses.specReview` in `agentic.config.json`, and connect the
   GitHub integration.
7. Add the Linear relay (below), so that a story moved to `Todo` starts at once instead of within the hour.

### Linear relay

Linear cannot start a GitHub workflow: its webhook sends no token. A Supabase Edge Function receives it, checks its
signature, and starts the workflow `Factory` when an issue changes status.

1. Copy [`linear-to-factory`](../templates/supabase/functions/linear-to-factory/) (without `relay.test.ts`) to
   `supabase/functions/`, and set `verify_jwt` to `false` for it in the Supabase config: Linear sends no Supabase key.
2. Create a fine-grained GitHub token for the project only, with Actions: read and write.
3. In Linear, Settings > API > New webhook: the URL `https://<project>.supabase.co/functions/v1/linear-to-factory`,
   the team of the project, the events on issues. Keep its signing secret.
4. `supabase secrets set LINEAR_WEBHOOK_SECRET=… GITHUB_TOKEN=… GITHUB_REPO=owner/name`, then
   `supabase functions deploy linear-to-factory`.

A free Supabase project is paused after a week of inactivity: the hourly schedule then still starts the factory.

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

## Build order

1. Branch protection, required checks, auto-merge.
2. `review` and `fix`.
3. `ticket`, started by hand.
4. `factory` on one story, 3 tickets in parallel; then several stories, then milestones.
5. Events instead of the schedule: GitHub events, and a Supabase relay for Linear. The schedule stays as a safety net.

## Remaining work

- Everything in § To test in the pilot.

## Pilot on showroom

Remove this section after the pilot. Version: `v0.7.1`.

1. **GitHub App.** Create it (§ Set up a project, step 1) and install it on showroom only. In showroom, add the
   variables `FACTORY_APP_CLIENT_ID` and `FACTORY_APP_SLUG`, and the secrets `FACTORY_APP_PRIVATE_KEY`,
   `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token`) and `LINEAR_API_KEY` (read only, team `BON`).
2. **One pull request in showroom**, on a branch from `main`:
   - `scripts/init-project.sh ~/dev/showroom` adds the missing factory workflows. It never overwrites: copy by
     hand `agentic-pr-checks.yml`, and set the `ref` of `.claude/settings.json` to `v0.7.1`.
   - `agentic.config.json`: add `"specReview": "Spec Review"` to `tracker.statuses`; remove `budgets`, no longer read.
   - Add `.github/actions/factory-setup/action.yml`, which installs the project and what its tests need, and make
     the end-to-end tests upload their screenshots as the artifact `screenshots`.
   - Copy the relay to `supabase/functions/linear-to-factory/` (without `relay.test.ts`), and add
     `"functions": { "linear-to-factory": { "verify_jwt": false } }` to `supabase/config.jsonc`.
3. **GitHub settings.** Allow auto-merge and squash merging. Ruleset on `story/**`: require the check `review`.
   Ruleset on `main`: require the CI, and turn off "require branches to be up to date". CodeRabbit (free plan) stays installed.
4. **Linear.** Add the status `Spec Review` to the team, check that the GitHub integration is on, and add the webhook
   of the relay (§ Linear relay, step 3).
5. **Supabase.** Create the GitHub token of the relay (§ Linear relay, step 2), then `supabase secrets set` and
   `supabase functions deploy linear-to-factory` (step 4).
6. **Run.** `/spec` on a small story whose ticket changes a screen: the story goes to `Spec Review`. Read the
   assumptions, then move it to `Todo` in Linear. In GitHub Actions, follow: `Factory` (started by the relay), then
   `Factory ticket`, its pull request, `CI`, `Factory review` (and `Factory fix` if red), the merge into the story
   branch, `Factory` again, and the final pull request with its CodeRabbit review.
7. Check the list below, and note each answer in the pull request of the pilot.

## To test in the pilot

- `factory` starts `ticket`, and a merged ticket starts `factory` again.
- A status posted by the workflow satisfies the required check `review`.
- The agent of `fix` can run the project's checks, its local database included.
- On the final pull request, `factory` starts `coderabbit`, its pull request merges into the story branch, its answers
  reach the threads, and CodeRabbit answers a `@coderabbitai review` written by the GitHub App.
- A story moved to `Todo` in Linear starts `factory` through the relay, and the signature of Linear is the HMAC in hex
  that `relay.ts` expects.
- The final pull request merges once CodeRabbit is done, and GitHub mails its assignees the merge.
- Installing the project is fast enough on a GitHub runner. If not, consider Cursor cloud agents for `ticket`.
