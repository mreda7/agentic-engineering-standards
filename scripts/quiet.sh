#!/usr/bin/env bash
# Runs a command and prints only what an agent needs (standards/delivery.md § Context size):
# one line when it succeeds, the end of its output when it fails. The full output goes to a log file.
#
# Usage: quiet.sh [-n <lines>] <command> [args...]     (default: the last 80 lines on failure)
#   e.g. quiet.sh npm run lint
#        quiet.sh bash -c 'npm run typecheck && npm run lint'
# Exit code: the command's own. Only the program's name is printed: its arguments may hold a secret.
set -uo pipefail

lines=80
if [[ "${1:-}" == -n ]]; then lines="${2:?number of lines required}"; shift 2; fi
(( $# > 0 )) || { echo "usage: $0 [-n <lines>] <command> [args...]" >&2; exit 2; }

log=$(mktemp "${TMPDIR:-/tmp}/agentic-quiet.XXXXXX") || exit 1
start=$(date +%s)
"$@" >"$log" 2>&1
code=$?
took=$(( $(date +%s) - start ))
if (( code == 0 )); then
  echo "ok (${took}s): $1 [log: $log]"
else
  echo "FAILED, exit $code (${took}s): $1 [log: $log, $(wc -l <"$log" | tr -d ' ') lines, last $lines below]"
  # Colour codes cost tokens and carry nothing.
  tail -n "$lines" "$log" | sed -E $'s/\x1b\\[[0-9;]*m//g'
fi
exit "$code"
