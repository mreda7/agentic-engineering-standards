# Agentic engineering standards

Shared standards, skills and reviewer agents for delivering software with autonomous coding
agents, across projects and across agents (Claude Code and Codex today). One source of truth,
generated into each agent's native format.

## What it gives a project

- **An autonomous delivery flow.** `/spec` makes a story ready, `/implement` and `/implement-story`
  deliver it ticket by ticket, `/review` has independent reviewers check each change, `/ci` makes CI
  green, `/coderabbit` handles CodeRabbit on pull requests to the default branch. Agents never stop
  to ask: they record their decisions as assumptions in the pull request and stop only on a closed
  list of blocking cases ([standards/autonomy.md](standards/autonomy.md)).
- **Guardrails enforced by tools**: no force push, no merge into the default branch, no reading
  secrets, destructive migrations gated in CI ([standards/guardrails.md](standards/guardrails.md)).
- **Budgets enforced during the run**: turns, cost, time, tokens ([standards/budgets.md](standards/budgets.md)).
- **An agent identity** through a GitHub App ([standards/identity.md](standards/identity.md)).
- **A trace of every run** on its pull request ([standards/traceability.md](standards/traceability.md)).

## The flow

```
Backlog ──/spec──▶ Todo ──/implement-story──▶ ticket PRs ──(review + CI)──▶ story branch
                                                                                 │
                         human review and merge ◀── CodeRabbit + CI ◀── final PR to main
```

| Pull request                  | Reviewed by                      | Merged by  |
| ----------------------------- | -------------------------------- | ---------- |
| Ticket → story branch         | `/review` reviewers, CI, CI review if enabled | the agent  |
| Story branch → default branch | CodeRabbit, CI, a human          | a human    |
| Standalone ticket → default   | `/review`, CodeRabbit, CI, human | a human    |

Details: [standards/delivery.md](standards/delivery.md).

## Skills and reviewers

| Skill             | Does                                                                                 |
| ----------------- | ------------------------------------------------------------------------------------ |
| `spec`            | Completes a story's specification with the spec reviewer, writes it to Linear, moves Backlog → Todo |
| `implement`       | Delivers one ticket end to end; runs `spec` first if it is still in Backlog          |
| `implement-story` | Orchestrates a story: one headless session per ticket, parallel when independent, final pull request |
| `review`          | Picks reviewers from the changed files, runs them in parallel, verifies and fixes findings |
| `ci`              | Diagnoses failed CI jobs from their logs, reproduces, fixes (3 rounds)               |
| `ci-review`       | Answers the independent review that runs in CI, if the project has it (3 rounds)      |
| `coderabbit`      | Triages and answers CodeRabbit on pull requests to the default branch (5 rounds)     |
| `discovery`       | Turns an idea into a PRD pull request and Backlog tickets in Linear                  |
| `plan-prd`        | Reviews your PRD and app screens, writes the final PRD, stops for your validation, then plans it in Linear |

Reviewers (read-only subagents): `prd-reviewer`, `spec-reviewer`, `code-reviewer`, `security-reviewer`,
`ui-reviewer`, `ux-reviewer`, and `checklist-reviewer` for a project's own checklists. Two
others work for `implement` and return a summary: `code-explorer` reads the code, `screen-checker`
looks at the screens.

## Use it in a project

```bash
git clone https://github.com/mreda7/agentic-engineering-standards ~/dev/agentic-engineering-standards
~/dev/agentic-engineering-standards/scripts/init-project.sh <project-dir> --agent both
```

`init-project.sh` creates, without overwriting anything: `AGENTS.md` and `agentic.config.json`
(the project contract: [standards/project-contract.md](standards/project-contract.md)),
`.coderabbit.yaml`, the pull request template, the `agentic-pr-checks` workflow, and per agent:

- **Claude Code:** `.claude/settings.json` registers this repository as a plugin marketplace,
  pinned to a tag, and enables the `agentic` plugin. Each contributor installs it once:
  `claude plugin install agentic@agentic-engineering-standards --scope project`. Skills are invoked
  as `/agentic:implement ABC-42`.
- **Codex:** `scripts/install-codex.sh` copies the Codex adapter into the project (`.agents/` for
  skills, standards and scripts; `.codex/` for reviewer agents, hooks and rules), to commit. Skills
  are invoked as `$implement ABC-42`. Re-run it to upgrade.

**CI review** (optional, Claude Code only): `init-project.sh <project-dir> --ci-review` also places
`.github/workflows/agentic-review.yml`, an independent code reviewer for ticket pull requests
([standards/delivery.md](standards/delivery.md) § CI review). Add the repository secrets
`LINEAR_API_KEY` (restricted to the Read permission and to the project's team), and `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token`). To
turn it off, delete the workflow on the default branch.

The skill and the workflow need `v0.5.0` or later. Keep the same version in both: the `ref` of the
standards checkout in `agentic-review.yml`, and the plugin's `ref` in `.claude/settings.json`.

The repository is public: contributors and CI jobs need no token to read it. From a private copy, they
need one with read access, also as the `token` of the standards checkout in `agentic-review.yml`.

Headless runs (used by `implement-story`, usable from CI):

```bash
scripts/run-agent.sh --agent claude --budget ticket --skill implement --args ABC-42
```

## Repository layout

| Path          | What                                                                        | Edited by hand |
| ------------- | --------------------------------------------------------------------------- | -------------- |
| `standards/`  | Rules: autonomy, planning, delivery, guardrails, budgets, identity, traceability, review checklists | yes |
| `skills/`     | Skills in the Agent Skills format, with `{{TOKENS}}` for agent-specific paths; rare cases in `references/`, where `{{INVOKE:<skill>}}` is the only token | yes |
| `roles/`      | Reviewer subagents in a neutral format                                      | yes            |
| `scripts/`    | Guard, launcher, trace, CI and CodeRabbit plumbing, build and install tools | yes            |
| `templates/`  | Files `init-project.sh` places in a project                                 | yes            |
| `adapters/`   | Generated Claude Code plugin and Codex files                                | **no**         |

## Change the standards

1. Edit `standards/`, `skills/`, `roles/`, `scripts/` or `templates/`.
   A `SKILL.md` has 1300 words at most, so that a human can review it (`scripts/check.sh` enforces it).
2. `scripts/build_adapters.py` to regenerate `adapters/`, then `scripts/check.sh`.
3. Pull request with both the sources and the regenerated adapters; CI fails if they differ.
4. After merge: bump `VERSION`, add a `CHANGELOG.md` entry, tag `vX.Y.Z`. Projects move to the new
   tag when they choose (Claude: the `ref` in `.claude/settings.json`; Codex: re-run
   `install-codex.sh` from the tag).

## Verified and unverified

Factory, checked on 2026-12-14: `job.workflow_repository` and `job.workflow_sha`, and the `github` context of a
called workflow (GitHub documentation); the inputs of `claude-code-action` and its checks on bots (source code of
v1.0.298). `factory.py` ran a full cycle (review, fix, last round, removal, stop) with real reviewers and real fixes
on a sample project, with GitHub simulated and no ticket. Unverified until the pilot: the workflows on GitHub, the
Linear call, the screenshots, and a fix that runs the checks of the project. The orchestration (`start`, `ticket-pr`)
ran on two simulated stories, GitHub and Linear replaced; its Linear fields were checked in the public schema. No
real session of `factory-ticket.yml` ran yet.

Skills, checked on 2026-12-14: the limit of 500 lines for a `SKILL.md`, and supporting files one level
deep in `references/` (Agent Skills specification). Path variables are documented as replaced in
`SKILL.md` only, hence no path token in `references/`. `/review` ran two rounds on a sample project.
Unverified: `deliver.sh session` and `gate` on a real pull request (offline cases only).

CI review, checked on 2026-12-14: the Claude Code flags that `ci-review.sh run` uses (`--restricted`
from the help of version 2.1.346), the install script with a pinned version, the Linear `issue` query
and key header, the GitHub comment, reply and re-run documentation, and a commit sha as the `ref` of a
marketplace. `prepare`, `run`, `post`, `reply` and `state` ran for two rounds with the real reviewer on
a sample project, with GitHub and Linear simulated. Unverified until the pilot: the workflow on GitHub, `wait` and `rerun`, the real
Linear call, and that `pull-requests: write` is enough to post.

Checked on 2026-12-14: the Claude Code settings `run-agent.sh` passes with `--settings`
(`disableClaudeAiConnectors`, `disableBundledSkills`, `syncClaudeAiSkills`: documented, and their
effect measured on a session); the `usage` fields of `codex exec --json` (source code of Codex).
Unverified: that its `input_tokens` includes the cached and cache-write tokens, which the split by
type of the trace assumes. Checked against the official documentation on 2026-12-13: the token
counts of the Claude Code JSON result (`modelUsage`, subagents included). Checked on 2026-12-12: the
Claude Code plugin, marketplace, settings, hook and headless formats; Codex skills
(`.agents/skills`), custom agents (`.codex/agents/*.toml`), rules (`.codex/rules`) and `codex exec
--json`. Two points are assumptions to confirm on first use with Codex: the `.codex/hooks.json`
schema (written in the Claude-compatible shape the Codex hooks page describes), and the sandbox
settings `codex exec` needs for network access (pass them through `AGENTIC_CODEX_ARGS`). Also
unverified: whether a Codex custom agent can open image files (`plan-prd` gives `prd-reviewer` a
written inventory of the screens in case it cannot).
