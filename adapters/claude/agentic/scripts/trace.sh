#!/usr/bin/env bash
# Records an agent run on its pull request and ticket (standards/traceability.md):
# label agent:<agent> and one comment per run starting with <!-- agentic-trace -->.
# Metadata only: never prompts, file contents, secrets or ticket text.
#
# Usage:
#   trace.sh --record <trace.json> [--pr <number>]
#       post a record written by run-agent.sh
#   trace.sh [--pr <number>] --skill "<skill args>" --result <success|blocked|failed>
#            [--agent <claude|codex>] [--model <id>]
#       post a record from an interactive run (fields it does not know are null)
# Without --pr, the pull request of the current branch is used; without one, the record is only
# printed.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
record="" pr="" skill="" result="" agent="${AGENTIC_AGENT:-}" model=""
while (($#)); do
  case "$1" in
    --record) record="$2"; shift 2 ;;
    --pr) pr="$2"; shift 2 ;;
    --skill) skill="$2"; shift 2 ;;
    --result) result="$2"; shift 2 ;;
    --agent) agent="$2"; shift 2 ;;
    --model) model="$2"; shift 2 ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "trace.sh: unknown argument $1" >&2; exit 2 ;;
  esac
done

standards_version() {
  jq -r '.version // "unknown"' "$here/../.claude-plugin/plugin.json" 2>/dev/null ||
    cat "$here/../VERSION" 2>/dev/null || echo unknown
}

if [[ -z "$pr" ]]; then
  pr=$(gh pr view --json number --jq .number 2>/dev/null || true)
fi

assumptions=null
if [[ -n "$pr" ]]; then
  # Rows of the "## Assumptions" table, header and separator excluded; "None." counts 0.
  assumptions=$(gh pr view "$pr" --json body --jq .body | awk '
    /^## Assumptions/ {in_s=1; next}
    in_s && /^## / {in_s=0}
    in_s && /^\|/ {rows++}
    END {n = rows - 2; if (n < 0) n = 0; print n}')
fi

if [[ -n "$record" ]]; then
  json=$(jq --argjson a "$assumptions" '.assumptions = $a' "$record")
else
  [[ -n "$skill" && -n "$result" ]] || { echo "trace.sh: --skill and --result are required without --record" >&2; exit 2; }
  json=$(jq -n --arg skill "$skill" --arg result "$result" --arg agent "${agent:-unknown}" \
    --arg model "${model:-unknown}" --arg v "$(standards_version)" --argjson a "$assumptions" \
    --arg id "$(uuidgen 2>/dev/null | tr 'A-Z' 'a-z' || date +%s)" \
    --arg at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" '
    {run_id: $id, agent: $agent, model: $model, skill: $skill, identity: "interactive",
     started_at: $at, duration_s: null, turns: null, cost_usd: null, tokens: null,
     tokens_input: null, tokens_cache_read: null, tokens_cache_write: null, tokens_output: null,
     assumptions: $a, result: $result, standards: $v}')
fi

echo "$json"
[[ -n "$pr" ]] || exit 0

agent=$(jq -r .agent <<<"$json")
label="agent:$agent"
gh label create "$label" --color 5319e7 --description "Pull request work done by an agent" >/dev/null 2>&1 || true
gh pr edit "$pr" --add-label "$label" >/dev/null

body=$(jq -r '
  def v: if . == null then "n/a" else tostring end;
  "<!-- agentic-trace -->\n**Agent run** `\(.run_id)`\n\n| Field | Value |\n|---|---|\n" +
  ([ "agent", "model", "skill", "identity", "started_at", "duration_s", "turns", "cost_usd",
     "tokens", "tokens_input", "tokens_cache_read", "tokens_cache_write", "tokens_output", "assumptions", "result", "standards" ] as $k
   | . as $r | [$k[] | "| \(.) | \($r[.] | v) |"] | join("\n")) +
  "\n\n<details><summary>Record</summary>\n\n```json\n\(tojson)\n```\n</details>"' <<<"$json")
gh pr comment "$pr" --body "$body" >/dev/null
echo "trace.sh: recorded run on pull request #$pr" >&2
