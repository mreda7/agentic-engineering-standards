# Budgets

Every autonomous run has limits on turns, cost, time and tokens. Limits are enforced while the run
is going, by the launcher, not read afterwards on a dashboard: an agent that loops is stopped while
there is still something to save.

## Where the limits come from

`agentic.config.json` § `budgets` holds one budget per kind of run: `spec`, `ticket`, `story`,
`delivery` (the CI and CodeRabbit loops `/implement` starts in their own session).
`scripts/run-agent.sh --budget <kind>` applies it. The CI review (`delivery.md`
§ CI review) reads `ciReview` (`maxTurns` and `maxUsd` of one review; its workflow limits the time).
Starting values are in
`templates/agentic.config.json`; tune them from the traces (`traceability.md`).

## How each agent enforces them

| Limit      | Claude Code                         | Codex                                                  |
| ---------- | ----------------------------------- | ------------------------------------------------------ |
| Turns      | `--max-turns`                       | not available: covered by tokens and time              |
| Cost (USD) | `--max-budget-usd` (client estimate, subagents included) | not available: covered by tokens        |
| Tokens     | recorded, not limited (cost covers it) | `run-agent.sh` sums `usage` from `--json` events and stops the run |
| Time       | `run-agent.sh` watchdog             | `run-agent.sh` watchdog                                |

## Tokens consumed

Every run records the tokens it consumed in its trace (`traceability.md`, field `tokens`), for both
agents: input and output, cached input included. For Claude Code the count includes its subagents,
such as the reviewers of `/review`. The four `tokens_*` fields split the
total by type. Compare the total with `cost_usd`, not alone: cached input is often most of it and
costs much less. It is `n/a` when the agent stopped before reporting it, for
example on the time limit, and for interactive runs.

## When a limit is reached

The run stops. This is a blocking case (`autonomy.md`, case 6): the launcher records
`result: budget_exhausted` in the trace, and the orchestrator reports it with the work already
pushed. Nothing restarts automatically with a larger budget.

## Loop limits inside skills

Skills keep their own round limits, which are budgets too: `/ci` 3 rounds, `/ci-review` 3 rounds,
`/coderabbit` 5 rounds.
`/review` has no fixed maximum: it starts another round only for a blocking or must-fix
finding, and only while its fixes make progress. Reaching a limit ends the loop with a report, as
each skill describes.

`run-agent.sh` gives the agent its time limit in `AGENTIC_DEADLINE` (Unix time, in seconds), so that
a loop can end and report before the watchdog stops the run. `/review` starts no fix when less than
30 minutes remain, and stops waiting for its reviewers when less than 10 remain. The agent cannot see the other limits coming (turns, cost, tokens): reaching
one still ends the run without a report. Interactive runs have no deadline.

A session started by another one (a ticket of a story, a delivery session) has its own turns, cost and
trace, but not more time: `run-agent.sh` ends it at least 5 minutes before the deadline of the session
that started it, which can then report.
