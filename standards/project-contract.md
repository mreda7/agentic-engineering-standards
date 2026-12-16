# Project contract

The skills are generic. Each project supplies its context in two files, both committed at its
root. `scripts/init-project.sh` creates them from `templates/`.

## `AGENTS.md`: what agents read

The project's `AGENTS.md` (the open standard read by every coding agent) must contain these
sections, with these exact headings, so that skills can find them:

| Section                 | Content                                                                                   |
| ----------------------- | ----------------------------------------------------------------------------------------- |
| `## Commands`           | One fenced block with the commands for: install, typecheck, lint, unit tests, end-to-end tests, format check. A missing command is written `none`. |
| `## Rules`              | The project's code rules (what a reviewer checks).                                        |
| `## Planning identifiers` | Optional: the format of planning identifiers used as commit scope (for example `M1-US2-T3`). |
| `## Locked tests`       | Optional: paths of reference cases that implementation tickets never modify.              |
| `## Extra blocking cases` | Optional: cases added to `autonomy.md` § Blocking cases.                                |
| `## UI`                 | Optional: the design system file and the skill or agent that builds screens, if any.      |

Directory-level `AGENTS.md` files keep their usual role: rules scoped to that directory.

## `agentic.config.json`: what scripts read

Machine-readable settings, read by `scripts/factory.py` and the skills:

```json
{
  "defaultBranch": "main",
  "storyBranchPrefix": "story/",
  "tracker": {
    "kind": "linear",
    "team": "ABC",
    "statuses": {
      "backlog": "Backlog",
      "specReview": "Spec Review",
      "todo": "Todo",
      "inProgress": "In Progress",
      "inReview": "In Review",
      "done": "Done"
    }
  },
  "reviewChecklists": "docs/agents",
  "notify": ["octocat"],
  "factory": { "launchMilestone": "Public launch" },
  "migrations": {
    "paths": ["**/migrations/**/*.sql"],
    "destructivePatterns": ["\\bDROP\\s+(TABLE|COLUMN|SCHEMA|DATABASE)\\b", "\\bTRUNCATE\\b"]
  }
}
```

- `tracker.statuses` maps the workflow states to the project's status names. Only `linear` is
  supported in this version.
  With the software factory (`docs/factory.md`), `specReview` names the status where `/spec` leaves a story.
- `factory`: optional settings of the software factory: `screens` (globs of the files that wake the UI and UX
  reviewers); `launchMilestone` (name of the launch milestone, `Public launch` by default: `planning.md` § PRD).
- `notify`: optional GitHub logins that the factory assigns to the final pull request of a story, so that GitHub
  mails them its merge.
- `reviewChecklists`: optional directory of project checklists (`review-*.md`), added to the
  standard ones (`review/`). Each checklist states in its first paragraph which files trigger it; for the
  factory, also as globs in its front matter, a JSON array on one line: `paths: ["src/billing/*"]`.
- `existingUi`: optional; the project starts from a UI prototype already in the repository (`init-project.sh
  --existing-ui`, [spec](../docs/spec-existing-ui.md)). `origin`: the tool it comes from (`lovable`), for reports;
  `baseline`: the commit of the import. `/plan-prd` then reads the screens from the code.
- `migrations`: used by the CI template to require human approval of destructive migrations, except in the final
  pull request of a factory story (`guardrails.md`).

## Tracker access

Skills reach Linear through its MCP server (`https://mcp.linear.app/mcp`). The Claude Code plugin
declares it; for other agents, add it to the agent's MCP configuration. Credentials never go in
the repository.
