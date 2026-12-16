# Agentic engineering standards

A software factory that turns specified stories into pull requests ready for a human, in GitHub Actions, with
Claude. Design and setup: [docs/factory.md](docs/factory.md).

## What it gives a project

- **The factory:** one GitHub Actions run per story, whose graph a human follows: it implements the ready tickets one
  after the other, reviews them with separate reviewers, fixes what is red, merges them into the story branch, opens the
  final pull request and merges it once its CI passes.
- **Skills for the developer** (Claude Code plugin): `/spec` makes a story ready, `/discovery` and `/plan-prd` plan
  stories in Linear.
- **Rules:** autonomy and assumptions ([standards/autonomy.md](standards/autonomy.md)), delivery
  ([standards/delivery.md](standards/delivery.md)), review checklists ([standards/review/](standards/review/)),
  guardrails enforced by tools ([standards/guardrails.md](standards/guardrails.md)).

## The flow

```
Backlog ──/spec──▶ Spec Review ──developer──▶ Todo ──factory──▶ ticket pull requests ──review, fix──▶ story branch
                                                                                                        │
                                                auto-merge, mail to the developer ◀── CI ◀── final pull request
```

## Skills and reviewers

| Skill        | Does                                                                                        |
| ------------ | ------------------------------------------------------------------------------------------- |
| `spec`       | Completes a story's specification with the spec reviewer, writes it to Linear               |
| `discovery`  | Turns an idea into a PRD and Backlog tickets in Linear                                      |
| `plan-prd`   | Reviews your PRD and app screens, writes the final PRD, stops for your validation, then plans it in Linear |

Reviewers (read-only): `prd-reviewer` and `spec-reviewer` for the skills; `code-reviewer`, `security-reviewer`,
`ui-reviewer`, `ux-reviewer` and `checklist-reviewer` (a project's own checklists) for the factory.

## Use it in a project

```bash
git clone https://github.com/mreda7/agentic-engineering-standards ~/dev/agentic-engineering-standards
~/dev/agentic-engineering-standards/scripts/init-project.sh <project-dir>
```

`init-project.sh` creates, without overwriting anything: `AGENTS.md` and `agentic.config.json` (the project contract:
[standards/project-contract.md](standards/project-contract.md)), the pull request template, the
workflows of the factory, and `.claude/settings.json`, which pins the Claude Code plugin to a tag. Each contributor
installs the plugin once: `claude plugin install agentic@agentic-engineering-standards --scope project`. Then follow
[docs/factory.md](docs/factory.md) § Set up a project.

A project that starts from a UI prototype (Lovable…) passes `--existing-ui <tool>`, on a clone of the prototype's
repository: `init-project.sh` records it in `agentic.config.json` and scans the history for secrets
([spec](docs/spec-existing-ui.md)).

## Repository layout

| Path                  | What                                                                  | Edited by hand |
| --------------------- | --------------------------------------------------------------------- | -------------- |
| `docs/factory.md`     | Design of the factory                                                 | yes            |
| `.github/workflows/`  | Reusable workflows of the factory (`factory*.yml`), and the checks of this repository | yes |
| `standards/`          | Rules: autonomy, planning, delivery, guardrails, review checklists    | yes            |
| `skills/`             | Skills; rare cases in `references/`                                   | yes            |
| `agents/`             | Reviewers                                                             | yes            |
| `scripts/`            | `factory.py` (the factory; its code in `factory/`, one module per subject), `guard.sh` (hook of the plugin; its cases in `guard-cases.txt`), `init-project.sh`, `check.sh` | yes |
| `templates/`          | Files `init-project.sh` places in a project                           | yes            |
| `.claude-plugin/`, `hooks/`, `.mcp.json` | The repository is the Claude Code plugin `agentic`: manifest, guard hook, Linear server | yes |

## Change the standards

1. Edit the files in place: each one exists once. A `SKILL.md` has 1300 words at most, so that a human can review
   it (`scripts/check.sh` enforces it).
2. `scripts/check.sh`, then a pull request.
3. After merge: bump `version` in `.claude-plugin/plugin.json`, add a `CHANGELOG.md` entry, tag `vX.Y.Z`. The project
   moves to the new tag: the `ref` in `.claude/settings.json` and the `uses` of its factory workflows.

## Verified and unverified

Factory, checked on 2026-12-14: `job.workflow_repository` and `job.workflow_sha`, and the `github` context of a
called workflow (GitHub documentation); the inputs of `claude-code-action` and its checks on bots (source code of
v1.0.298); the Linear fields of `factory.py` (public schema). `factory.py` ran a full review cycle (review, fix, last
round, removal, stop) with real reviewers and real fixes on a sample project, and the orchestration on two simulated
stories, with GitHub and Linear replaced.

Pilot, checked on 2026-12-15 on GitHub runners: what `GITHUB_TOKEN` does starts no workflow, except a dispatch
(GitHub documentation), hence pushes and pull requests as the App. With `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB` on,
Claude Code refuses to run Bash without its sandbox, which `claude-code-action` v1.0.298 installs only for
`allowed_non_write_users` (its `action.yml`); once installed, the sandbox blocks Docker and the step summary, and adds
dotfiles to the repository. Unverified until the next run: that GitHub mails the assignees of a pull request when it merges.

Pipeline of a story, checked on 2026-12-15 (GitHub documentation, reusing workflows, workflow syntax and limits): up
to ten levels of workflows and 50 unique reusable workflows per run; a job with a matrix can call a reusable
workflow, whose outputs then come from one entry only; `$/.github/workflows/{filename}` calls a reusable workflow of
the repository of the file that writes it, at its commit; `uses` takes no expression; 6 hours per job, 35 days per
run, 256 jobs per matrix, 20 concurrent jobs on GitHub Free; standard runners free in public repositories, Linux
$0.006 a minute otherwise. Unverified until the pilot: the graph of a run, and nested calls through `$/` at every
level.

Names, checks and summary of a run, checked on 2026-12-16 (GitHub documentation: contexts, variables, workflow
commands, reusing workflows, events, REST API workflow jobs and runs): the name of a job may use `needs` and
`matrix`; a step may use `job.check_run_id`; `GITHUB_RUN_ID` is set on the runner; the jobs of a run are listed 100 per page, those of its latest attempt by default; a job summary shows
only once its job ends; `./` and `$/` in `uses` name the repository of the file that writes them, so a reusable
workflow of these standards cannot call the CI of a project; `branches-ignore` of `pull_request` filters on the base
branch; deleting a run needs write access. Unverified until the pilot: that the `check_run_url` of a job ends with
its `check_run_id`.

Report of a run, checked on 2026-12-16 (source code of `claude-code-action` v1.0.298, `action.yml` of
`upload-artifact` v7.0.2 and `download-artifact` v8.0.2): the action writes every message of a session to
`$RUNNER_TEMP/claude-execution-output.json`, also when the session fails; its last message, of type `result`, holds
`total_cost_usd` and `usage` (input, output, cache creation and cache read tokens); `download-artifact` takes
`pattern` and `merge-multiple`, `upload-artifact` takes `if-no-files-found`. Unverified until the next run: the
report on a real story.

Less noise, checked on 2026-12-16: Vitest 5 writes its job summary to `GITHUB_STEP_SUMMARY` and skips it when the
variable is empty (its source); a setting `env` of Claude Code reaches the commands of its sessions (run of
Claude Code with `--settings`); the input `settings` of `claude-code-action` v1.0.298 writes `~/.claude/settings.json`
(its source); in Linear, `Issue.relations` lists the relations whose source is the issue, a `blocks` relation
blocking its `relatedIssue`, and `Issue.parent` its parent (public schema).

Update from main, checked on 2026-12-16 on a local repository: the merge of the default branch into a story branch,
the commit of a resolved conflict, the refusal of a conflict marker left, and the renaming of a migration of the story
after the last one of the default branch (`git ls-tree` takes no `:(glob)` pathspec, `git diff` does). Unverified
until the next run of two stories in parallel: the job Updating from main on GitHub.

Workflows permission, checked on 2026-12-16 (GitHub Apps docs, `actions/create-github-app-token` README): an App
that edits files of `.github/workflows` needs the Workflows permission, and the token asks for it with
`permission-workflows`; asking for a permission the installation lacks fails. The docs do not say whether a pushed
merge that brings in the workflows of the default branch counts as an edit, nor whether merging a pull request does:
both are assumed, unverified until the first job Updating from main whose merge brings a workflow.

Auto-merge, seen on 2026-12-16 in the pilot: GitHub once never started the auto-merge of a pull request that was
mergeable, with its required check green, and logged no ruleset evaluation for it; the docs describe no such case.

Seen on GitHub on 2026-12-16, in the pilot and in throwaway runs: the API names the job of a called workflow
"caller / called"; the graph draws the jobs of a matrix in one box and flattens the other calls of reusable workflows
into the line of the run; a box is titled by the name of its job only when that name is fixed, else by its job id;
a box lists its jobs by job id; the list of jobs groups by the jobs at the top of the run, with their names.

Linear relay, checked on 2026-12-15 (Linear webhooks and Supabase Edge Functions docs): a Linear webhook is a POST
with no custom header, signed in `Linear-Signature` (HMAC-SHA256 of the body), with `webhookTimestamp`; an Edge
Function has a public URL and takes a call without a Supabase key when `verify_jwt` is `false`. Unverified until the
pilot: the hex encoding of the signature, and whether a paused free project stops its functions. Checked on
2026-12-15 in Linear's SDK (`@linear/sdk` 104.2.0, `IssueWebhookPayload`), the webhooks page not saying it: the
`data` of an issue event holds `identifier` and `state`, with its `name` and `type`.

Skills, checked on 2026-12-14: the limit of 500 lines for a `SKILL.md`, and supporting files one level deep in
`references/` (Agent Skills specification). Path variables are documented as replaced in `SKILL.md` only, hence no
path variable in `references/`. Checked on 2026-12-12: the Claude Code plugin, marketplace, settings and hook formats.
Checked on 2026-12-15 (Claude Code docs, plugin marketplaces and plugins reference): a plugin can be the marketplace
root, with its components at the plugin root; `${CLAUDE_PLUGIN_ROOT}` is replaced in skill and agent content; an
installed plugin is a copy of its folder, here the whole repository.
