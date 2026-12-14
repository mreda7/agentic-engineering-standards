#!/usr/bin/env bash
# Pre-tool guard shared by every agent (standards/guardrails.md).
# Claude Code runs it as a PreToolUse hook (plugin hooks/hooks.json); the Codex adapter installs
# it in .codex/hooks.json. It reads the hook's JSON on stdin and refuses forbidden actions:
# exit 2 with the reason on stderr blocks the tool call; exit 0 lets the normal permission flow
# decide. It stops mistakes; it is not a security boundary (branch protection is).
#
# Usage:
#   guard.sh                 read one hook event on stdin
#   guard.sh --check <cmd>   check a shell command given as arguments (exit 2 if refused)
#   guard.sh --self-test     run the built-in cases
set -uo pipefail

default_branch() {
  local root cfg
  root=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
  cfg="$root/agentic.config.json"
  if [[ -f "$cfg" ]] && command -v jq >/dev/null; then
    jq -r '.defaultBranch // "main"' "$cfg"
  else
    echo main
  fi
}

deny() { echo "Blocked by agentic guard: $1 (standards/guardrails.md)" >&2; exit 2; }

# Secret files: .env and its variants (templates excepted), private keys, credential files.
SECRET_RE='(^|[[:space:]/"'"'"'=])(\.env(\.[A-Za-z0-9_-]+)?|[^[:space:]/]*\.pem|[^[:space:]/]*\.key|id_rsa|id_ed25519|credentials\.json|\.npmrc|\.netrc)([[:space:]"'"'"';|&)]|$)'
SECRET_OK_RE='\.env\.(example|sample|template|dist)([[:space:]"'"'"';|&)]|$)'

is_secret_path() {
  local p="$1"
  [[ "$p" =~ $SECRET_OK_RE ]] && return 1
  [[ " $p " =~ $SECRET_RE ]]
}

# In a shell command, a word ending in .key or .pem is often a jq filter (`.key`, `select(.key|...)`,
# `to_entries[].key`), not a file: a key file needs a name, without a leading dot or ()[]|;
KEY_NAME_RE='[^][:space:]/()[|;.][^][:space:]/()[|;]*\.(pem|key)'
SECRET_WORD_RE='(^|[[:space:]/"'"'"'=])(\.env(\.[A-Za-z0-9_-]+)?|'"$KEY_NAME_RE"'|id_rsa|id_ed25519|credentials\.json|\.npmrc|\.netrc)([[:space:]"'"'"';|&)]|$)'

is_secret_word() {
  local w="$1"
  [[ "$w" =~ $SECRET_OK_RE ]] && return 1
  [[ " $w " =~ $SECRET_WORD_RE ]]
}

check_command() {
  local cmd="$1" main
  main=$(default_branch)
  # One line, single spaces: rules match on words. A newline ends a command like `;` does, unless it
  # is escaped. Redirections such as 2>&1 go, so that their `&` does not look like the end of one.
  cmd="${cmd//\\$'\n'/ }"
  cmd="${cmd//$'\n'/ ; }"
  cmd=$(printf '%s' "$cmd" | sed -E 's/[0-9]*>&[0-9-]+/ /g' | tr '\t' ' ' | tr -s ' ')

  # History rewrite on the remote.
  if [[ "$cmd" =~ git([[:space:]]+-[^[:space:]]+)*[[:space:]]+push ]]; then
    [[ "$cmd" =~ push[^\;\&\|]*([[:space:]](-f|--force|--force-with-lease|--force-if-includes|--mirror)([[:space:]=]|$)) ]] &&
      deny "force push rewrites published history"
    [[ "$cmd" =~ push[^\;\&\|]*[[:space:]]\+[^[:space:]]+ ]] && deny "force push (+refspec) rewrites published history"
    [[ "$cmd" =~ push[^\;\&\|]*([[:space:]](-d|--delete)([[:space:]]|$)) ]] && deny "deleting a remote branch"
    [[ "$cmd" =~ push[^\;\&\|]*[[:space:]]:[^[:space:]]+ ]] && deny "deleting a remote branch"
    # Pushing to the default branch, by name or refspec.
    if [[ "$cmd" =~ push[^\;\&\|]*[[:space:]]([^[:space:]]*:)?(refs/heads/)?($main|master|main)([[:space:]]|$|\;|\&|\|) ]]; then
      deny "pushing to the default branch: open a pull request instead"
    fi
  fi
  [[ "$cmd" =~ git[[:space:]].*(commit|push|merge).*--no-verify ]] && deny "skipping Git hooks (--no-verify)"
  [[ "$cmd" =~ git[[:space:]]+filter-(branch|repo) ]] && deny "rewriting history"

  # Merging into the default branch.
  if [[ "$cmd" =~ gh[[:space:]]+pr[[:space:]]+merge([[:space:]]+([^[:space:]-][^[:space:]]*))? ]]; then
    local target="${BASH_REMATCH[2]:-}" base
    base=$(gh pr view ${target:+"$target"} --json baseRefName --jq .baseRefName 2>/dev/null) ||
      deny "cannot verify the pull request base before merging"
    [[ "$base" == "$main" || "$base" == "master" ]] && deny "merging into the default branch is a human action"
  fi
  [[ "$cmd" =~ gh[[:space:]]+api.*/pulls/[0-9]+/merge ]] && deny "merging through the API: use gh pr merge"
  [[ "$cmd" =~ gh[[:space:]]+pr[[:space:]]+review.*(--approve|-a([[:space:]]|$)) ]] && deny "an agent never approves a pull request"
  [[ "$cmd" =~ gh[[:space:]].*--add-label[[:space:]=]+[\"\']?approved: ]] && deny "approval labels are added by a human"
  [[ "$cmd" =~ gh[[:space:]]+(repo[[:space:]]+delete|release[[:space:]]+delete) ]] && deny "deleting a GitHub resource"

  # Destructive shell and database commands.
  [[ "$cmd" =~ rm[[:space:]]+(-[a-zA-Z]*[rR][a-zA-Z]*[[:space:]]+)+(/|~|\$HOME|\.\.|/\*)([[:space:]]|$) ]] &&
    deny "recursive delete outside the repository"
  if [[ "$cmd" =~ (psql|mysql|sqlite3|pg_|DATABASE_URL) ]] || [[ "$cmd" =~ [Dd][Rr][Oo][Pp][[:space:]]+[Dd][Aa][Tt][Aa][Bb][Aa][Ss][Ee] ]]; then
    local upper
    upper=$(printf '%s' "$cmd" | tr '[:lower:]' '[:upper:]')
    [[ "$upper" =~ DROP[[:space:]]+(DATABASE|SCHEMA) ]] && deny "dropping a database or schema"
  fi
  [[ "$cmd" =~ dropdb[[:space:]] ]] && [[ ! "$cmd" =~ dropdb[^\;\&\|]*(_test|_e2e|_review|_tmp) ]] &&
    deny "dropping a database that is not a disposable test database"

  # Reading secret files from the shell.
  if [[ "$cmd" =~ (^|[[:space:];|&\(])(cat|less|more|head|tail|bat|grep|rg|awk|sed|cp|scp|base64|xxd|od|strings|source|\.)[[:space:]] ]]; then
    local word
    for word in $cmd; do
      word="${word//[\"\']/}"
      is_secret_word "$word" && deny "reading a secret file ($word)"
    done
  fi
  return 0
}

check_event() {
  local input tool path cmd
  input=$(cat)
  command -v jq >/dev/null || { echo "agentic guard: jq is required" >&2; exit 2; }
  tool=$(jq -r '.tool_name // ""' <<<"$input")
  path=$(jq -r '.tool_input.file_path // .tool_input.path // ""' <<<"$input")
  cmd=$(jq -r '(.tool_input.command // .tool_input.cmd // "") | if type == "array" then join(" ") else . end' <<<"$input")
  if [[ -n "$path" ]] && is_secret_path "$path"; then
    deny "$tool on a secret file ($path)"
  fi
  [[ -n "$cmd" ]] && check_command "$cmd"
  exit 0
}

self_test() {
  local fails=0 expect cmd out rc
  while IFS='|' read -r expect cmd; do
    [[ -z "$expect" || "$expect" == \#* ]] && continue
    out=$( ( check_command "$cmd" ) 2>&1 ); rc=$?
    if [[ "$expect" == deny && $rc -ne 2 ]] || [[ "$expect" == allow && $rc -ne 0 ]]; then
      echo "FAIL ($expect, got $rc): $cmd ${out:+-> $out}"; fails=$((fails + 1))
    fi
  done <<'CASES'
deny|git push --force origin feature/abc-1
deny|git push -f
deny|git push origin +feature/abc-1
deny|git push --force-with-lease origin abc
deny|git push origin main
deny|git push origin HEAD:main
deny|git push origin HEAD:refs/heads/main
deny|git push origin --delete feature/abc-1
deny|git push origin :feature/abc-1
deny|git commit -m "x" --no-verify
deny|gh api repos/o/r/pulls/3/merge -X PUT
deny|gh pr review 3 --approve
deny|gh pr edit 3 --add-label approved:destructive-migration
deny|rm -rf /
deny|rm -rf ~
deny|psql -c "DROP DATABASE app"
deny|dropdb app
deny|cat .env
deny|grep KEY apps/api/.env.local
deny|cat ~/.ssh/id_rsa
deny|cat server.key
deny|cat certs/server.key | head
deny|scp host:server.pem .
deny|cat "$HOME/tls/my.server.key"
deny|git push -u origin HEAD 2>&1 --force
deny|git push origin 2>&1 main
deny|cd app && git push origin main
deny|rm -f x; git push -f
allow|cat t.json | jq -c 'with_entries(select(.key|startswith("tokens")))'
allow|cat t.json | jq '.items[0].key'
allow|cat t.json | jq 'to_entries[].key'
allow|cat t.json | jq -r .key
allow|git push -u origin HEAD && rm -f notes.md
allow|git push -u origin HEAD 2>&1 | cut -d : -f 1
allow|git push -u origin HEAD
allow|git push origin feature/abc-1-main-menu
allow|git push origin story/abc-2-invoices
allow|cat .env.example
allow|rm -rf node_modules
allow|dropdb -U app app_review_1a2b3c
allow|pnpm test
allow|git commit -m "fix(api): handle the main branch name"
CASES
  # Commands on several lines.
  while IFS='|' read -r expect cmd; do
    out=$( ( check_command "$(printf '%b' "$cmd")" ) 2>&1 ); rc=$?
    if [[ "$expect" == deny && $rc -ne 2 ]] || [[ "$expect" == allow && $rc -ne 0 ]]; then
      echo "FAIL ($expect, got $rc): $cmd ${out:+-> $out}"; fails=$((fails + 1))
    fi
  done <<'CASES'
allow|git push -u origin HEAD 2>/dev/null\ncat > pr.md <<E\nThe main session is long.\nE
allow|git push -u origin HEAD\nrm -f notes.md
deny|git push origin \\\nmain
deny|git push \\\n  --force
deny|git status\ngit push origin main
deny|echo start\ncat .env
CASES
  # Tool events on files.
  out=$(printf '%s' '{"tool_name":"Read","tool_input":{"file_path":"/repo/.tls.key"}}' | "$0" 2>&1); rc=$?
  [[ $rc -eq 2 ]] || { echo "FAIL (deny, got $rc): Read .tls.key"; fails=$((fails + 1)); }
  out=$(printf '%s' '{"tool_name":"Read","tool_input":{"file_path":"/repo/.env"}}' | "$0" 2>&1); rc=$?
  [[ $rc -eq 2 ]] || { echo "FAIL (deny, got $rc): Read .env"; fails=$((fails + 1)); }
  out=$(printf '%s' '{"tool_name":"Read","tool_input":{"file_path":"/repo/.env.example"}}' | "$0" 2>&1); rc=$?
  [[ $rc -eq 0 ]] || { echo "FAIL (allow, got $rc): Read .env.example $out"; fails=$((fails + 1)); }
  if [[ $fails -eq 0 ]]; then echo "guard self-test: all cases pass"; else echo "guard self-test: $fails failure(s)"; exit 1; fi
}

case "${1:-}" in
  --self-test) self_test ;;
  --check) shift; check_command "$*" ;;
  *) check_event ;;
esac
