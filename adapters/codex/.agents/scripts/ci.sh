#!/usr/bin/env bash
# Deterministic GitHub plumbing for the /ci command.
# The agent does the judgment (root cause, fix); this script only lists checks, waits,
# extracts failed logs and reruns, and returns compact JSON.
#
# Usage:
#   ci.sh checks     <pr>                   every check on the PR head, as JSON
#   ci.sh wait       <pr> [timeout_min]     block until every CI check on the head is done
#                                           exit 0: all passed, 3: at least one failed or
#                                           was cancelled, 8: timeout
#   ci.sh failed-log <run_id> [lines]       tail of the failed steps of a run, per job
#                                           (default: 80 lines)
#   ci.sh rerun      <run_id>               rerun the failed jobs of a run (infra errors only)
#
# The "CodeRabbit" and "agentic-review" checks are listed by `checks` but ignored by `wait`:
# /coderabbit and /ci-review own them.
# Informative checks (INFO_CHECKS: agentic.config.json ci.informativeChecks, default none)
# are listed too, never required, never waited for.
# "skipping" checks (for example after a failed dependency) never count as failures.
set -euo pipefail

cmd="${1:-}"; shift || true
REVIEW_CHECK="CodeRabbit"
CI_REVIEW_CHECK="agentic-review"
INFO_CHECKS='[]'
root=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
if [[ -f "$root/agentic.config.json" ]]; then
  INFO_CHECKS=$(jq -c '.ci.informativeChecks // []' "$root/agentic.config.json")
fi

# `gh pr checks` as a JSON array. It exits 8 while some checks are pending and 1 when
# some failed: both still print the JSON, so the exit code alone is not an error. An
# empty list is only accepted when gh says there are no checks (yet); any other read
# failure returns 1 so that `wait` reports it instead of timing out.
gh_checks() {
  local out err
  err=$(mktemp)
  out=$(gh pr checks "$@" 2>"$err") || true
  if jq -e 'type == "array"' <<<"$out" >/dev/null 2>&1; then
    echo "$out"
  elif grep -qi 'no .*checks reported' "$err"; then
    echo '[]'
  else
    cat "$err" >&2; rm -f "$err"; return 1
  fi
  rm -f "$err"
  return 0
}

# All checks on the PR head.
# required: when branch protection lists no required check (for example a private repo on
# GitHub Free), every check counts as required. An informative check never
# does.
checks_json() {
  local pr="$1" all req
  all=$(gh_checks "$pr" --json name,bucket,state,workflow,link) || return 1
  req=$(gh_checks "$pr" --required --json name) || return 1
  jq --argjson req "$req" --arg review "$REVIEW_CHECK" --arg cireview "$CI_REVIEW_CHECK" --argjson info "$INFO_CHECKS" '
    ($req | map(.name)) as $names
    | map({name, workflow, bucket, state, link,
           run_id: ((.link | capture("/actions/runs/(?<r>[0-9]+)") | .r) // null),
           job_id: ((.link | capture("/job/(?<j>[0-9]+)") | .j) // null),
           required: (if (.name | IN($info[])) then false
                      elif ($names | length) == 0 then .bucket != "skipping"
                      else (.name | IN($names[])) end),
           owner: (if .name == $review then "coderabbit"
                   elif .name == $cireview then "ci-review"
                   elif (.name | IN($info[])) then "info" else "ci" end)})' <<<"$all"
}

# {head, checks} for one and the same commit: the head is read before and after the
# checks, and the read is retried if a push landed in between.
snapshot() {
  local pr="$1" before after c
  for _ in 1 2 3 4 5; do
    before=$(gh pr view "$pr" --json headRefOid --jq .headRefOid) || return 1
    c=$(checks_json "$pr") || return 1
    after=$(gh pr view "$pr" --json headRefOid --jq .headRefOid) || return 1
    if [[ "$before" == "$after" ]]; then
      jq -n --arg sha "$after" --argjson c "$c" '{head: $sha, checks: $c}'
      return 0
    fi
    sleep 5
  done
  return 1
}

summary() {
  jq '{total: length,
       ci: (map(select(.owner == "ci")) | group_by(.bucket)
            | map({key: .[0].bucket, value: length}) | from_entries),
       failed: [.[] | select(.owner == "ci" and (.bucket == "fail" or .bucket == "cancel"))
                | {name, run_id, job_id}],
       pending: [.[] | select(.owner == "ci" and .bucket == "pending") | .name],
       informative: [.[] | select(.owner == "info") | {name, bucket}],
       # An empty or review-only list proves nothing about CI: never a success.
       all_required_passed: (any(.[]; .owner == "ci" and .bucket != "skipping")
                             and ([.[] | select(.required)] | all(.bucket == "pass")))}'
}

case "$cmd" in
  checks)
    snap=$(snapshot "$1")
    jq --argjson s "$(jq .checks <<<"$snap" | summary)" \
      '{head, summary: $s, checks}' <<<"$snap"
    ;;

  wait)
    # Waits until every CI check of the current head is done. The head is re-read on
    # each poll, so a push made meanwhile (by /coderabbit) is followed. Right after a
    # push GitHub may not have registered the new runs yet: an empty CI list, or no
    # check run on the new head, counts as pending.
    pr="$1"; timeout_min="${2:-30}"
    deadline=$(( $(date +%s) + timeout_min * 60 ))
    read_errors=0
    while :; do
      # Internal errors exit 1, never 3 or 8, so they cannot pass for a CI verdict.
      # GitHub can fail a read right after a push: give up after 3 failures in a row.
      if ! snap=$(snapshot "$pr" 2>"${TMPDIR:-/tmp}/ci-wait-$$.err"); then
        read_errors=$(( read_errors + 1 ))
        if (( read_errors >= 3 )); then
          jq -n --rawfile e "${TMPDIR:-/tmp}/ci-wait-$$.err" '{error: "cannot read checks", gh: $e}'
          rm -f "${TMPDIR:-/tmp}/ci-wait-$$.err"; exit 1
        fi
        sleep 30; continue
      fi
      read_errors=0
      sha=$(jq -r .head <<<"$snap")
      c=$(jq .checks <<<"$snap")
      s=$(summary <<<"$c") || { echo '{"error": "cannot summarize checks"}'; exit 1; }
      ci_count=$(jq '[.[] | select(.owner == "ci")] | length' <<<"$c")
      registered=$(gh api "repos/{owner}/{repo}/commits/$sha/check-runs" --jq .total_count) ||
        { echo '{"error": "cannot read check runs"}'; exit 1; }
      if (( ci_count > 0 && registered > 0 )) && [[ "$(jq '.pending | length' <<<"$s")" == "0" ]]; then
        jq -n --arg sha "$sha" --argjson s "$s" '{head: $sha, summary: $s}'
        [[ "$(jq '.failed | length' <<<"$s")" == "0" ]] && exit 0
        exit 3
      fi
      if (( $(date +%s) >= deadline )); then
        jq -n --arg sha "$sha" --argjson s "$s" '{head: $sha, summary: $s, timeout: true}'
        exit 8
      fi
      sleep 30
    done
    ;;

  failed-log)
    # `gh run view --log-failed` prints "job<TAB>step<TAB>timestamp line". Strip the
    # timestamps and ANSI colours, then keep the last <lines> lines of each failed job:
    # the failing step and its error are at the end.
    run="$1"; lines="${2:-80}"
    gh run view "$run" --log-failed |
      sed -E $'s/\x1b\\[[0-9;]*m//g; s/^\xef\xbb\xbf//' |
      jq -R -s --argjson n "$lines" '
        split("\n") | map(select(length > 0) | split("\t")
          | {job: .[0], step: .[1],
             line: (.[2:] | join("\t") | sub("^\\S+Z ?"; ""))})
        | group_by(.job)
        | map({job: .[0].job,
               failed_step: (last | .step),
               log: (.[-$n:] | map(.line) | join("\n"))})'
    ;;

  rerun)
    gh run rerun "$1" --failed
    ;;

  *)
    sed -n '2,/^set -euo/p' "$0" | sed '$d'; exit 2
    ;;
esac
