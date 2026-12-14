#!/usr/bin/env bash
# The mechanical part of the delivery of a pull request by /implement: waiting for CI, starting a
# delivery session, checking what allows a merge. It never merges: the agent does, so that the guard
# (guard.sh) sees the command.
#
# Usage:
#   deliver.sh wait <pr>      wait for CI: 60 minutes, or until 10 minutes before AGENTIC_DEADLINE
#                             exit 0: passed, 3: a check failed, 8: still pending, 1: cannot read
#   deliver.sh session --agent <claude|codex> --skill <ci|coderabbit> --pr <pr> --ticket <id>
#                      --out <new dir> [--e2e-lock <file>]
#                             run the skill in a fresh headless session with the `delivery` budget, from
#                             this checkout. It is the only writer until it ends. Prints {result,
#                             head_before, head_after, pushed, report, ci, coderabbit}; `report` is its last
#                             message. `coderabbit`, only for that skill: {reviewed_on_head, clean_on_head,
#                             outcome}; outcome (success, deferred, not ready) comes from the report, and is
#                             null if it is not about the head. head_after is null if GitHub cannot be read
#                             exit 0: finished, 3: blocked, 4: budget exhausted, 1: failed,
#                             6: no report, no commit and no edit: the skill can be applied again
#   deliver.sh gate <pr>      what allows a merge, on one head: {ready, head, base, story, reasons}
#                             exit 0: ready, 3: not ready. The result of /review is not known here
#   deliver.sh --self-test    offline cases
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
CI="${DELIVER_CI:-$here/ci.sh}" RUN="${DELIVER_RUN:-$here/run-agent.sh}" REVIEW="${DELIVER_REVIEW:-$here/ci-review.sh}"
RABBIT="${DELIVER_RABBIT:-$here/coderabbit.sh}"
die() { echo "deliver.sh: $*" >&2; exit 2; }

wait_ci() {
  local end left rc=1 errors=0
  end=$(( $(date +%s) + 3600 ))
  if [[ "${AGENTIC_DEADLINE:-}" =~ ^[0-9]+$ ]]; then end=$(( AGENTIC_DEADLINE - 600 )); fi
  while :; do
    left=$(( (end - $(date +%s)) / 60 )); (( left > 0 )) || left=0
    rc=0; "$CI" wait "$1" "$left" || rc=$?
    case $rc in
      0|3|8) return $rc ;;
      *) errors=$((errors + 1)); (( errors < 2 )) || return 1 ;;
    esac
  done
}

# <head>, report of /coderabbit (stdin) -> its outcome if it is about this head
outcome_of() {
  local line
  line=$(grep -E '^CodeRabbit: (success|deferred|not ready) on [0-9a-f]{7,40}' | tail -n 1) || return 0
  if [[ -n "$1" && "$1" == "$(sed -E 's/.* on ([0-9a-f]+).*/\1/' <<<"$line")"* ]]; then
    sed -E 's/^CodeRabbit: (success|deferred|not ready) on .*/\1/' <<<"$line"
  fi
}

head_of() { gh pr view "$1" --json headRefOid --jq .headRefOid; }

session() {
  local agent="" skill="" pr="" ticket="" out="" lock="" before after result ci rabbit=null rc
  while (($#)); do
    case "$1" in
      --agent) agent="$2" ;; --skill) skill="$2" ;; --pr) pr="$2" ;; --ticket) ticket="$2" ;;
      --out) out="$2" ;; --e2e-lock) lock="$2" ;; *) die "unknown argument $1" ;;
    esac
    shift 2
  done
  [[ "$agent" == claude || "$agent" == codex ]] || die "--agent claude|codex"
  [[ "$skill" == ci || "$skill" == coderabbit ]] || die "--skill ci|coderabbit"
  [[ -n "$pr" && -n "$ticket" && -n "$out" ]] || die "--pr, --ticket and --out are required"
  [[ ! -e "$out" ]] || die "$out exists: each session keeps its own trace"
  [[ -z "$(git status --porcelain)" ]] || die "the working tree is not clean"
  before=$(head_of "$pr")
  [[ "$(git rev-parse HEAD)" == "$before" ]] || die "the checkout is not the head of the pull request: push or pull first"
  mkdir -p "$out"

  {
    echo "You work on pull request $pr, for the ticket $ticket."
    [[ -z "$lock" ]] || echo "Run the end-to-end tests through lock.sh with the lock file $lock."
    if [[ "$skill" == coderabbit ]]; then
      echo "Drive CI in this same session with the skill $([[ "$agent" == claude ]] && echo /agentic:ci || echo "\$ci"), as its One writer section describes, and conclude only when both loops have finished on the same head."
    fi
  } >"$out/context.md"
  "$RUN" --agent "$agent" --budget delivery --skill "$skill" --args "$pr" --context-file "$out/context.md" --out "$out" >&2 || true

  # The result of the session must reach the caller even if GitHub cannot be read now.
  after=$(head_of "$pr") || after=""
  result=$(jq -r '.result // "failed"' "$out/result.json" 2>/dev/null || true); result=${result:-failed}
  # No report, no commit, pushed or not, and no edit: the session never worked. A spent budget is not that case.
  if [[ "$result" == failed && ! -s "$out/last-message.txt" && "$before" == "$after" &&
        "$(git rev-parse HEAD)" == "$before" && -z "$(git status --porcelain)" ]]; then result=not_started; fi
  ci=$("$CI" checks "$pr" | jq .summary || echo null)
  # A session that ends well can still report that CodeRabbit has not finished.
  if [[ "$skill" == coderabbit ]]; then
    rabbit=$("$RABBIT" state "$pr" | jq --arg o "$(outcome_of "$after" <"$out/last-message.txt")" \
      '{reviewed_on_head, clean_on_head, outcome: (if $o == "" then null else $o end)}' || echo null)
  fi
  jq -n --argjson cr "${rabbit:-null}" --arg r "$result" --arg b "$before" --arg a "$after" --arg f "$out/last-message.txt" --argjson ci "${ci:-null}" \
    '(if $a == "" then null else $a end) as $a
     | {result: $r, head_before: $b, head_after: $a, pushed: (if $a == null then null else $a != $b end), report: $f, ci: $ci, coderabbit: $cr}'
  case "$result" in
    success) rc=0 ;; blocked) rc=3 ;; budget_exhausted) rc=4 ;; not_started) rc=6 ;; *) rc=1 ;;
  esac
  return $rc
}

gate() {
  local pr="$1" root base compared info ci review=null prefix out
  root=$(git rev-parse --show-toplevel)
  prefix=$(jq -r '.storyBranchPrefix // "story/"' "$root/agentic.config.json" 2>/dev/null || true)
  ci=$("$CI" checks "$pr")
  # The base decides whether the CI review is on: a branch cannot turn it off.
  base=$(gh pr view "$pr" --json baseRefName --jq .baseRefName)
  git fetch --quiet origin "$base"
  compared=$(git merge-base FETCH_HEAD HEAD)
  if git cat-file -e "FETCH_HEAD:.github/workflows/agentic-review.yml" 2>/dev/null; then review=$("$REVIEW" state "$pr"); fi
  # Read last: a push during the reads shows as a different head.
  info=$(gh pr view "$pr" --json state,baseRefName,headRefOid,mergeable)
  out=$(gate_of "$info" "$ci" "$review" "$(git rev-parse HEAD)" "${prefix:-story/}" "$base" "$compared")
  echo "$out"
  jq -e .ready <<<"$out" >/dev/null || return 3
}

# <pull request> <ci.sh checks> <ci-review.sh state, or null> <local head> <story prefix> <base read first>
# <its merge base with the head>
gate_of() {
  jq -n --argjson i "$1" --argjson ci "$2" --argjson rv "$3" --arg local "$4" --arg p "$5" --arg base "$6" --arg mb "$7" '
    {head: $i.headRefOid, base: $i.baseRefName, story: ($i.baseRefName | startswith($p)),
     reasons: [
       (if $i.state != "OPEN" then "the pull request is \($i.state)" else empty end),
       (if $i.baseRefName != $base then "the target branch changed while reading" else empty end),
       (if $i.mergeable == "CONFLICTING" then "conflict with the base" else empty end),
       (if $local != $i.headRefOid then "the checkout is not the head of the pull request" else empty end),
       (if $ci.head != $i.headRefOid then "the head changed while reading CI" else empty end),
       (if $ci.summary.all_required_passed then empty else "CI is not green" end),
       (if $rv != null and $rv.base != $mb then "the CI review compared with another base" else empty end),
       (if $rv == null or ($rv.clean_on_head and $rv.head == $i.headRefOid) then empty
        elif $rv.workflow_changed and $rv.complete and ($rv.open | length) == 0 and $rv.head == $i.headRefOid
        then "the branch changes a workflow: a human must look"
        else "the CI review is not clean on the head" end)]}
    | {ready: (.reasons | length == 0)} + .'
}

self_test() {
  local fails=0 tmp rc out pr='{"state":"OPEN","baseRefName":"story/a-1","headRefOid":"h","mergeable":"MERGEABLE"}'
  local ok='{"head":"h","summary":{"all_required_passed":true}}'
  check() { if [[ "$2" != "$3" ]]; then echo "FAIL $1: got $2, expected $3"; fails=$((fails + 1)); fi; }
  ready() { gate_of "$1" "$2" "$3" "$4" story/ "${5:-$(jq -r .baseRefName <<<"$1")}" mb | jq -c '[.ready, .story]'; }
  check "ready" "$(ready "$pr" "$ok" null h)" '[true,true]'
  check "default branch" "$(ready "$(jq '.baseRefName = "main"' <<<"$pr")" "$ok" null h)" '[true,false]'
  check "conflict" "$(ready "$(jq '.mergeable = "CONFLICTING"' <<<"$pr")" "$ok" null h)" '[false,true]'
  check "another target" "$(ready "$pr" "$ok" null h story/b-2)" '[false,true]'
  check "merged" "$(ready "$(jq '.state = "MERGED"' <<<"$pr")" "$ok" null h)" '[false,true]'
  check "local head" "$(ready "$pr" "$ok" null other)" '[false,true]'
  check "red CI" "$(ready "$pr" '{"head":"h","summary":{"all_required_passed":false}}' null h)" '[false,true]'
  check "CI of another head" "$(ready "$pr" "$(jq '.head = "g"' <<<"$ok")" null h)" '[false,true]'
  check "clean review" "$(ready "$pr" "$ok" '{"head":"h","base":"mb","clean_on_head":true}' h)" '[true,true]'
  check "review of another base" "$(ready "$pr" "$ok" '{"head":"h","base":"other","clean_on_head":true}' h)" '[false,true]'
  check "open review" "$(ready "$pr" "$ok" '{"head":"h","base":"mb","clean_on_head":false}' h)" '[false,true]'

  check "workflow changed" "$(gate_of "$pr" "$ok" '{"head":"h","base":"mb","clean_on_head":false,"complete":true,"open":[],"workflow_changed":true}' h story/ story/a-1 mb |
    jq -c .reasons)" '["the branch changes a workflow: a human must look"]'

  tmp=$(mktemp -d "${TMPDIR:-/tmp}/deliver.XXXXXX")
  # A fake ci.sh: `wait` ends with the next code of $tmp/codes, and writes its minutes.
  cat >"$tmp/ci" <<'FAKE'
#!/usr/bin/env bash
d=$(dirname "$0")
if [[ "$1" == checks ]]; then echo '{"head":"h","summary":{"all_required_passed":true}}'; exit 0; fi
echo "$3" >"$d/minutes"; code=$(head -n 1 "$d/codes"); sed 1d "$d/codes" >"$d/rest"; mv "$d/rest" "$d/codes"; exit "$code"
FAKE
  # A fake run-agent.sh: writes the result and the report of $tmp/result and $tmp/report.
  cat >"$tmp/run" <<'FAKE'
#!/usr/bin/env bash
d=$(dirname "$0"); while (($#)); do [[ "$1" == --out ]] && out="$2"; shift; done
cp "$d/report" "$out/last-message.txt"; [[ ! -s "$d/result" ]] || cp "$d/result" "$out/result.json"
FAKE
  printf '#!/usr/bin/env bash\necho %s\n' "'{\"headRefOid\":\"h\",\"reviewed_on_head\":false,\"clean_on_head\":false}'" >"$tmp/rabbit"
  chmod +x "$tmp/ci" "$tmp/run" "$tmp/rabbit"; CI="$tmp/ci" RUN="$tmp/run" RABBIT="$tmp/rabbit"
  waits() { tr ' ' '\n' <<<"$1" >"$tmp/codes"; rc=0; wait_ci 1 || rc=$?; echo $rc; }
  unset AGENTIC_DEADLINE
  check "wait passed" "$(waits 0)" 0
  check "wait failed" "$(waits 3)" 3
  check "wait pending" "$(waits 8)" 8
  check "wait one read error" "$(waits "1 0")" 0
  check "wait two read errors" "$(waits "1 1 0")" 1
  AGENTIC_DEADLINE=$(( $(date +%s) + 1230 )); check "deadline" "$(waits 0; cat "$tmp/minutes")" $'0\n10'
  AGENTIC_DEADLINE=$(( $(date +%s) + 60 )); check "deadline passed" "$(waits 8; cat "$tmp/minutes")" $'8\n0'

  local edit="" gone=""
  # <result> <report> -> exit code and result of a session. Git and GitHub are functions here.
  run_session() {
    printf '%s' "$1" >"$tmp/result"; printf '%s' "$2" >"$tmp/report"; rm -rf "$tmp/out"; rc=0
    # An edit left by the session shows once its directory exists.
    out=$(git() { if [[ "$1" != status ]]; then echo h; elif [[ -n "$edit" && -e "$tmp/out" ]]; then echo M; fi; }; head_of() { [[ -z "$gone" || ! -e "$tmp/out" ]] && echo h; }
      session --agent codex --skill coderabbit --pr 1 --ticket A-1 --out "$tmp/out" --e2e-lock L) || rc=$?
    echo "$rc $(jq -r .result <<<"$out")"
  }
  check "session done" "$(run_session '{"result":"success"}' report)" "0 success"
  check "session context" "$(grep -c -e 'lock file L' -e '\$ci' "$tmp/out/context.md")" 2
  check "session blocked" "$(run_session '{"result":"blocked"}' x)" "3 blocked"
  check "session over budget, silent" "$(run_session '{"result":"budget_exhausted"}' '')" "4 budget_exhausted"
  check "session not started" "$(run_session '' '')" "6 not_started"
  edit=1; check "session failed after an edit" "$(run_session '' '')" "1 failed"; edit=""
  check "CodeRabbit state" "$(run_session '{"result":"success"}' x >/dev/null; jq -c .coderabbit <<<"$out")" '{"reviewed_on_head":false,"clean_on_head":false,"outcome":null}'
  check "outcome" "$(outcome_of abcdef0123 <<<$'CodeRabbit: not ready on abcdef0\nmore')" "not ready"
  check "outcome of another head" "$(outcome_of abcdef0123 <<<'CodeRabbit: success on 1234567')" ""
  check "GitHub unreadable" "$(gone=1; run_session '{"result":"success"}' x; jq -c '[.head_after, .pushed]' <<<"$out")" $'0 success\n[null,null]'
  check "session failed with a report" "$(run_session '{"result":"failed"}' x)" "1 failed"
  rm -rf "$tmp"
  (( fails == 0 )) || { echo "deliver self-test: $fails failure(s)"; exit 1; }
  echo "deliver self-test: all cases pass"
}

case "${1:-}" in
  wait) wait_ci "${2:?pr}" ;;
  session) shift; session "$@" ;;
  gate) gate "${2:?pr}" ;;
  --self-test) self_test ;;
  *) awk 'NR > 1 { if (!/^#/) exit; print }' "$0"; exit 2 ;;
esac
