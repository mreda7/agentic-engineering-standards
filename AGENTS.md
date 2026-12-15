# agentic-engineering-standards

Shared standards, skills, reviewer agents and the software factory (`docs/factory.md`), for Claude. Overview and layout: `README.md`.

## Commands

```bash
install: none
typecheck: none
lint: scripts/check.sh
test: scripts/guard.sh --self-test
e2e: none
format-check: none
```

## Rules

- The repository is the Claude Code plugin: no copy of a skill, agent, standard or script. Skills and agents
  reach the other files through `${CLAUDE_PLUGIN_ROOT}` (`${CLAUDE_SKILL_DIR}` for a skill's own folder), never
  through an absolute or `../` path. (blocking)
- A rule lives in one place: skills point to `standards/` instead of copying it.
- Nothing project-specific: no project name, stack, command or domain rule. Projects supply them
  through their `AGENTS.md` and `agentic.config.json` (`standards/project-contract.md`).
- Scripts run on Bash 3.2 (the macOS default) and on Linux: no associative arrays, no `mapfile`
  (except in GitHub Actions templates), no GNU-only flags.
- An agent fact (file format, flag, path) is checked in the agent's official documentation before
  it is used, and the `README.md` § Verified and unverified section says what was checked.
- Everything is in English.
- Delivery follows `standards/delivery.md`; a change to a skill is tried on a real ticket of a
  project before its pull request is marked ready.
