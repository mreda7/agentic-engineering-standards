#!/usr/bin/env bash
# Runs one skill headless, with a budget, an identity and a trace (standards/budgets.md,
# identity.md, traceability.md). The agent cannot ask questions: there is nobody to answer.
#
# Usage:
#   run-agent.sh --agent <claude|codex> --budget <spec|ticket|story|delivery> --skill <name>
#                [--args "<arguments>"] [--context-file <file>] [--out <dir>] [--workdir <dir>]
#
# Writes to <out> (default: a new temporary directory, printed on stderr):
#   agent-output.*   the agent's raw output (claude: JSON; codex: JSONL events)
#   last-message.txt the agent's final message (its report)
#   result.json      {"result": success|awaiting_validation|blocked|budget_exhausted|failed,
#                     "exit_code": n}
#   trace.json       the run record, also posted on the run's pull request, if any, by trace.sh
# Exit code: 0 success, 3 blocked, 4 budget exhausted, 5 awaiting a human's validation, 1 failed.
#
# Environment:
#   AGENTIC_GH_APP_*      optional GitHub App identity (standards/identity.md)
#   AGENTIC_PR_FILE       set by this script for the agent: a skill may write its pull request number
#                         there; without it, the trace goes to the pull request of <workdir>'s branch.
#                         `none`: the run has no pull request, the trace is not posted
#   AGENTIC_DEADLINE      set by this script for the agent: Unix time at which the watchdog stops the run.
#                         Already set (run started by another run): the earlier limit applies
#   AGENTIC_CLAUDE_SETTINGS  Claude Code settings of the run, as JSON, instead of the default ones, which
#                         leave out claude.ai connectors, bundled skills and claude.ai skills
#   AGENTIC_CODEX_ARGS    extra arguments for `codex exec` (for example sandbox settings)
set -uo pipefail

here=$(cd "$(dirname "$0")" && pwd)
agent="" budget="" skill="" args="" context="" out="" workdir="$PWD"
while (($#)); do
  case "$1" in
    --agent) agent="$2"; shift 2 ;;
    --budget) budget="$2"; shift 2 ;;
    --skill) skill="$2"; shift 2 ;;
    --args) args="$2"; shift 2 ;;
    --context-file) context="$2"; shift 2 ;;
    --out) out="$2"; shift 2 ;;
    --workdir) workdir="$2"; shift 2 ;;
    -h|--help) sed -n '2,27p' "$0"; exit 0 ;;
    *) echo "run-agent.sh: unknown argument $1" >&2; exit 2 ;;
  esac
done
[[ "$agent" == claude || "$agent" == codex ]] || { echo "run-agent.sh: --agent claude|codex" >&2; exit 2; }
[[ -n "$budget" && -n "$skill" ]] || { echo "run-agent.sh: --budget and --skill are required" >&2; exit 2; }
command -v jq >/dev/null || { echo "run-agent.sh: jq is required" >&2; exit 2; }
[[ -z "$context" || -r "$context" ]] || { echo "run-agent.sh: cannot read $context" >&2; exit 2; }
if [[ -z "$out" ]]; then out=$(mktemp -d "${TMPDIR:-/tmp}/agentic-run.XXXXXX"); fi
mkdir -p "$out"; out=$(cd "$out" && pwd)
echo "run-agent.sh: output in $out" >&2
cd "$workdir" || exit 2

# Budget from the project's agentic.config.json, with conservative defaults.
cfg="$(git rev-parse --show-toplevel 2>/dev/null || pwd)/agentic.config.json"
b() { # <field> <default>
  local v=""
  [[ -f "$cfg" ]] && v=$(jq -r --arg k "$budget" --arg f "$1" '.budgets[$k][$f] // empty' "$cfg")
  echo "${v:-$2}"
}
max_turns=$(b maxTurns 100); max_usd=$(b maxUsd 10); max_minutes=$(b maxMinutes 60); max_tokens=$(b maxTokens 4000000)

# Identity: a GitHub App when configured, the current gh login otherwise.
identity=user
if [[ -n "${AGENTIC_GH_APP_ID:-}" ]]; then
  if token=$("$here/gh-app-token.sh") && slug=$("$here/gh-app-token.sh" --slug); then
    export GH_TOKEN="$token"
    bot_id=$(gh api "users/${slug}%5Bbot%5D" --jq .id 2>/dev/null || echo 0)
    export GIT_AUTHOR_NAME="${slug}[bot]" GIT_COMMITTER_NAME="${slug}[bot]"
    export GIT_AUTHOR_EMAIL="${bot_id}+${slug}[bot]@users.noreply.github.com"
    export GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
    # Git authenticates through gh, which reads GH_TOKEN.
    export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0="credential.https://github.com.helper" \
      GIT_CONFIG_VALUE_0="!gh auth git-credential"
    identity="app:$slug"
  else
    echo "run-agent.sh: GitHub App token failed: blocking case 1 (missing access)" >&2
    echo '{"result":"blocked","exit_code":3}' >"$out/result.json"
    exit 3
  fi
fi
export AGENTIC_AGENT="$agent"
export AGENTIC_PR_FILE="$out/pr-number"
rm -f "$AGENTIC_PR_FILE"

run_id=$(uuidgen 2>/dev/null | tr 'A-Z' 'a-z' || date +%s)
started_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
start=$(date +%s)
deadline=$((start + max_minutes * 60))
# Started by another run: end before it does, so that it can still report.
parent_deadline="${AGENTIC_DEADLINE:-}"
if [[ "$parent_deadline" =~ ^[0-9]+$ ]] && ((parent_deadline - 300 < deadline)); then
  deadline=$((parent_deadline - 300))
fi
export AGENTIC_DEADLINE="$deadline"

if [[ "$agent" == claude ]]; then
  # What comes from the account or with the agent weighs on every turn, and a run needs none of it:
  # claude.ai connectors (drive, mail), bundled skills, claude.ai skills. The project's own stay.
  settings='{"disableClaudeAiConnectors": true, "disableBundledSkills": true, "syncClaudeAiSkills": false}'
  settings="${AGENTIC_CLAUDE_SETTINGS:-$settings}"
  prompt="/agentic:$skill${args:+ $args}"
  cmd=(claude -p "$prompt" --output-format json --max-turns "$max_turns" --max-budget-usd "$max_usd"
       --permission-mode auto --permission-prompts none --settings "$settings")
  [[ -n "$context" ]] && cmd+=(--append-system-prompt-file "$context")
  raw="$out/agent-output.json"
else
  prompt="\$$skill${args:+ $args}"
  if [[ -n "$context" ]]; then
    prompt="$(cat "$context")

$prompt"
  fi
  # shellcheck disable=SC2206 # AGENTIC_CODEX_ARGS is a list of flags, split on purpose.
  cmd=(codex exec --sandbox workspace-write --json -o "$out/last-message.txt" ${AGENTIC_CODEX_ARGS:-} "$prompt")
  raw="$out/agent-output.jsonl"
fi

"${cmd[@]}" </dev/null >"$raw" 2>"$out/agent-stderr.log" &
pid=$!

# Watchdog: wall-clock limit for every agent, token limit for Codex (it has no budget flag).
killed=""
tokens_of() {
  jq -s '[.[] | select(.type == "turn.completed") | .usage
          | (.input_tokens // 0) + (.output_tokens // 0)] | add // 0' "$raw" 2>/dev/null || echo 0
}
# Codex counts cached and cache-write input inside input_tokens: subtract them, so that the types
# add up to the total.
codex_types() {
  jq -s '[.[] | select(.type == "turn.completed") | .usage] | if length == 0 then null else
         {tokens_input: (map((.input_tokens // 0) - (.cached_input_tokens // 0)
                             - (.cache_write_input_tokens // 0)) | add),
          tokens_cache_read: (map(.cached_input_tokens // 0) | add),
          tokens_cache_write: (map(.cache_write_input_tokens // 0) | add),
          tokens_output: (map(.output_tokens // 0) | add)} end' "$raw" 2>/dev/null || true
}
while kill -0 "$pid" 2>/dev/null; do
  sleep 5
  if (($(date +%s) > deadline)); then killed="time"; fi
  if [[ "$agent" == codex && -z "$killed" ]] && (($(tokens_of) > max_tokens)); then killed="tokens"; fi
  if [[ -n "$killed" ]]; then
    echo "run-agent.sh: budget exhausted ($killed), stopping the run" >&2
    kill -TERM "$pid" 2>/dev/null; sleep 10; kill -KILL "$pid" 2>/dev/null
    break
  fi
done
wait "$pid"; code=$?
duration=$(($(date +%s) - start))

# Normalize what each agent reports.
turns=null cost=null tokens=null types=null model=unknown
if [[ "$agent" == claude ]]; then
  jq -r '.result // ""' "$raw" >"$out/last-message.txt" 2>/dev/null || true
  turns=$(jq '.num_turns // null' "$raw" 2>/dev/null || echo null)
  cost=$(jq '.total_cost_usd // null' "$raw" 2>/dev/null || echo null)
  # modelUsage includes the subagents; usage does not. Empty or zeroed (crash): unknown, not 0.
  types=$(jq '[.modelUsage // {} | .[]]
              | {tokens_input: (map(.inputTokens // 0) | add // 0),
                 tokens_cache_read: (map(.cacheReadInputTokens // 0) | add // 0),
                 tokens_cache_write: (map(.cacheCreationInputTokens // 0) | add // 0),
                 tokens_output: (map(.outputTokens // 0) | add // 0)}
              | if add == 0 then null else . end' "$raw" 2>/dev/null || true)
  tokens=$(jq 'if . == null then null else add end' <<<"${types:-null}")
  model=$(jq -r '(.modelUsage // {} | keys | first) // "unknown"' "$raw" 2>/dev/null || echo unknown)
  # A run killed before its JSON result leaves an empty file: jq then prints nothing, without error.
  turns=${turns:-null} cost=${cost:-null} tokens=${tokens:-null} model=${model:-unknown}
  subtype=$(jq -r '.subtype // ""' "$raw" 2>/dev/null || true)
  [[ "$subtype" == *max_turns* || "$subtype" == *budget* ]] && killed="${killed:-$subtype}"
else
  tokens=$(tokens_of)
  types=$(codex_types)
fi
types=${types:-null}

first_line=$(head -n 1 "$out/last-message.txt" 2>/dev/null || true)
if [[ -n "$killed" ]]; then result=budget_exhausted; rc=4
elif [[ "$first_line" == BLOCKED:* ]]; then result=blocked; rc=3
elif ((code == 0)) && [[ "$first_line" == "AWAITING VALIDATION:"* ]]; then result=awaiting_validation; rc=5
elif ((code == 0)); then result=success; rc=0
else result=failed; rc=1
fi
jq -n --arg r "$result" --argjson c "$code" '{result: $r, exit_code: $c}' >"$out/result.json"

jq -n --arg id "$run_id" --arg agent "$agent" --arg model "$model" --arg skill "$skill${args:+ $args}" \
  --arg identity "$identity" --arg at "$started_at" --argjson d "$duration" --argjson turns "$turns" \
  --argjson cost "$cost" --argjson tokens "$tokens" --argjson types "$types" --arg result "$result" \
  --arg v "$(jq -r '.version // "unknown"' "$here/../.claude-plugin/plugin.json" 2>/dev/null || cat "$here/../VERSION" 2>/dev/null || echo unknown)" '
  {run_id: $id, agent: $agent, model: $model, skill: $skill, identity: $identity, started_at: $at,
   duration_s: $d, turns: $turns, cost_usd: $cost, tokens: $tokens,
   tokens_input: $types.tokens_input, tokens_cache_read: $types.tokens_cache_read,
   tokens_cache_write: $types.tokens_cache_write, tokens_output: $types.tokens_output,
   assumptions: null, result: $result, standards: $v}' >"$out/trace.json"

# The pull request the skill named, if any: it may have worked outside this checkout's branch.
pr=$(head -n 1 "$AGENTIC_PR_FILE" 2>/dev/null | tr -d '[:space:]' || true)
if [[ "$pr" == none ]]; then
  echo "run-agent.sh: run without a pull request, trace kept in $out/trace.json" >&2
else
  [[ "$pr" =~ ^[0-9]+$ ]] || pr=""
  "$here/trace.sh" --record "$out/trace.json" ${pr:+--pr "$pr"} >/dev/null || echo "run-agent.sh: trace not posted" >&2
fi
exit "$rc"
