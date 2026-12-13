# <Project name>

<One paragraph: what the product is, for whom, and the stack.>

Agentic workflow: [agentic-engineering-standards](https://github.com/mreda7/agentic-engineering-standards)
(skills `spec`, `implement`, `implement-story`, `review`, `ci`, `coderabbit`, `discovery`,
`plan-prd`).
Machine settings: `agentic.config.json`.

## Map

| Path | What |
| ---- | ---- |
| `src/` | <...> |

## Commands

```bash
install: <e.g. pnpm install --frozen-lockfile>
typecheck: <e.g. pnpm typecheck, or none>
lint: <e.g. pnpm lint>
test: <e.g. pnpm test>
e2e: <e.g. pnpm test:e2e, or none>
format-check: <e.g. pnpm format:check, or none>
```

## Rules

- <Code rules a reviewer checks. Mark the ones that block a merge with "(blocking)".>
- Code comments are in English. User-facing text is in <language>.

## Planning identifiers

<Optional: format used as commit scope, e.g. `M{milestone}-US{story}-T{task}`.>

## Locked tests

<Optional: paths of reference cases that implementation tickets never modify.>

## Extra blocking cases

<Optional: cases added to the standard list of blocking cases.>

## UI

<Optional: design system file, and the skill or agent that builds screens.>
