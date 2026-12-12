# agentic-engineering-standards

Shared standards, skills and reviewer agents for autonomous coding agents, generated into each
agent's format. Overview and layout: `README.md`.

## Commands

```bash
install: none
typecheck: none
lint: scripts/check.sh
test: scripts/guard.sh --self-test
e2e: none
format-check: python3 scripts/build_adapters.py --check
```

## Rules

- `adapters/` is generated: never edit it. Change the sources, run `scripts/build_adapters.py`,
  commit both. (blocking)
- Skills and roles stay agent-neutral: no agent-specific path, tool name or variable in
  `skills/` or `roles/`; use the tokens `{{STANDARDS_DIR}}`, `{{SCRIPTS_DIR}}`, `{{SKILL_DIR}}`,
  `{{AGENT}}` and `{{INVOKE:<skill>}}`, resolved by `scripts/build_adapters.py`. (blocking)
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
