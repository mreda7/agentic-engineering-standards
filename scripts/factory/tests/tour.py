"""The screen tour on the base of a pull request: which commands, and when there is none."""
from ..tour import base_screens, commands_of, tour_of

AGENTS = """# Project

## Commands

```bash
install: pnpm install --frozen-lockfile
e2e: pnpm test:e2e
screen-tour: pnpm exec playwright test e2e/screen-tour.spec.ts
```

## Rules

- no: rule
"""


def cases(check):
    check("commands of AGENTS.md", commands_of(AGENTS), {
        "install": "pnpm install --frozen-lockfile", "e2e": "pnpm test:e2e",
        "screen-tour": "pnpm exec playwright test e2e/screen-tour.spec.ts"})
    check("commands: none outside § Commands", "no" in commands_of(AGENTS), False)
    check("commands: no AGENTS.md", commands_of(None), {})
    ui = {"existingUi": {"origin": "lovable", "baseline": "abc"}}
    check("tour of the base", tour_of(AGENTS, ui),
          ("pnpm install --frozen-lockfile", "pnpm exec playwright test e2e/screen-tour.spec.ts"))
    check("tour: not an existing UI", isinstance(tour_of(AGENTS, {}), str), True)
    check("prompt: the folder of the base", "`in/screenshots-base/`" in base_screens("in"), True)
    check("tour: no screen-tour command at the base",
          isinstance(tour_of(AGENTS.replace("screen-tour:", "other:"), ui), str), True)
