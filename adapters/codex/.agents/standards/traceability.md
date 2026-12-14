# Traceability

Every autonomous run leaves a record that says which agent did what, with which model, at what
cost, and how it ended. The record lives on the pull request, never in commits (commits carry no
attribution lines, `delivery.md` § Commits).

## What is recorded

| Field         | Meaning                                                                  |
| ------------- | ------------------------------------------------------------------------ |
| `run_id`      | Unique id of the run (UUID)                                              |
| `agent`       | `claude` or `codex`                                                      |
| `model`       | Model id as reported by the agent, or `unknown`                          |
| `skill`       | Skill and arguments run (`implement ABC-42`)                             |
| `identity`    | `app:<slug>` or `user`                                                   |
| `started_at`  | ISO 8601 time                                                            |
| `duration_s`  | Wall-clock duration                                                      |
| `turns`       | Agent turns, when the agent reports them                                 |
| `cost_usd`    | Cost estimate, when the agent reports it                                 |
| `tokens`      | Input (cached included) + output tokens, when the agent reports them     |
| `tokens_input` | Input tokens neither read from nor written to the cache                  |
| `tokens_cache_read` | Input tokens read from the cache                                    |
| `tokens_cache_write` | Input tokens written to the cache                                  |
| `tokens_output` | Output tokens                                                           |
| `assumptions` | Number of rows in the pull request's `## Assumptions` section            |
| `result`      | `success`, `awaiting_validation`, `blocked`, `budget_exhausted`, `failed` |
| `standards`   | Version of these standards (plugin version or installed tag)             |

## Where it goes

- **Label** `agent:<agent>` on the pull request, so agent pull requests can be filtered.
- **Comment** on the pull request, one per run, starting with `<!-- agentic-trace -->`, with the
  table above and the record as a JSON block for tools.
- **Ticket:** the skill's own Linear comment links the pull request, where the record lives.

`scripts/run-agent.sh` writes the record to `<out-dir>/trace.json` and calls `scripts/trace.sh`,
which finds the pull request of the run's branch and posts the label and comment. A skill that may
work outside that branch writes its pull request number to the file named by `AGENTIC_PR_FILE`,
and the record goes there. A skill whose run has no pull request (a local PRD, `planning.md`
§ Local PRD) writes `none`: the record stays in `<out-dir>/trace.json`. An interactive
run (not started by `run-agent.sh`) ends its skill by calling `trace.sh` with the fields it knows.
The exception is an interactive run without a pull request: it is not recorded, because a human
follows it in the conversation and `trace.sh` would pick the pull request of the user's branch.

## What is never recorded

Prompts, file contents, secrets, personal data, or the text of tickets. The record is metadata.
