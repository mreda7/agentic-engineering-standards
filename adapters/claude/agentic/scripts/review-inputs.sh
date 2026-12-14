#!/usr/bin/env bash
# Writes what a reviewer of a branch needs (standards/review/format.md § What the reviewer receives).
# Used by /review and by the CI review, so that both judge the same thing.
#
# Usage: review-inputs.sh <dir> <base-ref> [--since <commit>] [--repo <dir>] [--rule <file>]... [--exclude <glob>]...
#   --since  commit already reviewed: also writes the diff since then
#   --rule   rule file to add to the AGENTS.md, CLAUDE.md and review-*.md files (a design system file)
#   --exclude generated files to leave out of the diffs, for example 'adapters/**'
#
# Writes to <dir>, emptied of an earlier run's files first:
#   diff.patch       diff of the branch, without lockfiles
#   since.patch      the same since <commit>, only with --since
#   base-rules/      rule files that the branch changes, as they are at the base: that version applies
#   tests-first.txt  for each "add failing tests" commit, what happened to its test files since
# Prints {base, head, since, files}: files are those of since.patch if it exists, else of diff.patch.
set -euo pipefail

die() { echo "review-inputs.sh: $*" >&2; exit 1; }

inputs() {
  local dir="$1" ref="$2" since="" repo="." rules="" base head f sha
  local paths=(. ':(exclude,glob)**/package-lock.json' ':(exclude,glob)**/pnpm-lock.yaml'
    ':(exclude,glob)**/*.lock' ':(exclude,glob)**/go.sum')
  shift 2
  while (($#)); do
    case "$1" in
      --since) since="${2:?commit}"; shift 2 ;;
      --repo) repo="${2:?directory}"; shift 2 ;;
      --rule) rules="$rules${2:?file}"$'\n'; shift 2 ;;
      --exclude) paths+=(":(exclude,glob)${2:?glob}"); shift 2 ;;
      *) die "unknown argument $1" ;;
    esac
  done
  mkdir -p "$dir"; dir=$(cd "$dir" && pwd)
  repo=$(git -C "$repo" rev-parse --show-toplevel)
  g() { git -C "$repo" -c core.quotePath=false "$@"; }
  # The review is about commits: an uncommitted change would be judged by nobody.
  [[ -z "$(g status --porcelain)" ]] || die "the working tree is not clean"
  head=$(g rev-parse HEAD)
  base=$(g merge-base "$ref" "$head") || die "no common commit with $ref"
  if [[ -n "$since" ]]; then
    since=$(g rev-parse --verify --quiet "$since^{commit}") || die "unknown commit for --since"
    g merge-base --is-ancestor "$since" "$head" || die "--since is not an ancestor of the head"
  fi
  rm -rf "$dir/base-rules" "$dir/since.patch"; mkdir "$dir/base-rules"

  g diff "$base" "$head" -- "${paths[@]}" >"$dir/diff.patch"
  [[ -z "$since" ]] || g diff "$since" "$head" -- "${paths[@]}" >"$dir/since.patch"

  g diff --no-renames --name-only "$base" "$head" | while IFS= read -r f; do
    case "/$f" in
      */AGENTS.md|*/CLAUDE.md|*/review-*.md) ;;
      *) [[ -n "$rules" ]] && grep -qxF -- "$f" <<<"$rules" || continue ;;
    esac
    g cat-file -e "$base:$f" 2>/dev/null || continue
    mkdir -p "$dir/base-rules/$(dirname "$f")"; g show "$base:$f" >"$dir/base-rules/$f"
  done

  : >"$dir/tests-first.txt"
  for sha in $(g log --reverse --format='%H %s' "$base..$head" | awk '$2 ~ /^test/ && /add failing tests/ {print $1}'); do
    { echo "### Test files of $sha: commits since, then diff to the head"
      # -z: git quotes some names otherwise, and a quoted name finds nothing.
      g diff-tree --no-commit-id --name-only -r -z "$sha" | (cd "$repo" && xargs -0 git log --format='%h %s%n%b' "$sha..$head" --)
      g diff-tree --no-commit-id --name-only -r -z "$sha" | (cd "$repo" && xargs -0 git diff "$sha" "$head" --); } >>"$dir/tests-first.txt"
  done

  g diff --no-renames --name-only "${since:-$base}" "$head" | jq -R . |
    jq -s --arg b "$base" --arg h "$head" --arg s "$since" '{base: $b, head: $h, since: $s, files: .}'
}

self_test() {
  local tmp out fails=0
  tmp=$(mktemp -d "${TMPDIR:-/tmp}/review-inputs.XXXXXX")
  check() { if [[ "$2" != "$3" ]]; then echo "FAIL $1: got $2, expected $3"; fails=$((fails + 1)); fi; }
  has() { if grep -q -- "$2" "$tmp/out/$1" 2>/dev/null; then echo yes; else echo no; fi; }
  commit() { git add -A; git -c user.email=t@t -c user.name=t -c commit.gpgsign=false commit -qm "$1"; }
  (
    mkdir "$tmp/repo"; cd "$tmp/repo"; git init -q -b main
    echo old >AGENTS.md; echo old >design.md; echo a >a.ts; echo l >yarn.lock; commit init
    git switch -q -c t
    echo one >a.test.ts; echo one >'b"c.test.ts'; commit "test(x): add failing tests"
    echo new >AGENTS.md; echo new >design.md; echo b >a.ts; echo m >yarn.lock; commit "feat(x): y"
    echo three >>'b"c.test.ts'; commit "test(x): correct b"
    echo two >>a.test.ts; commit "test(x): correct a"
  )
  out=$(inputs "$tmp/out" main --repo "$tmp/repo" --rule design.md)
  check "files" "$(jq -c .files <<<"$out")" '["AGENTS.md","a.test.ts","a.ts","\"b\\\"c.test.ts\"","design.md","yarn.lock"]'
  check "lockfile left out" "$(has diff.patch yarn.lock)" no
  (inputs "$tmp/ex" main --repo "$tmp/repo" --exclude "**/a.ts") >/dev/null
  check "excluded" "$(grep -c "^diff.* b/a.ts" "$tmp/ex/diff.patch" || true)" 0
  check "base rules" "$(cat "$tmp/out/base-rules/AGENTS.md" "$tmp/out/base-rules/design.md" | tr '\n' ' ')" "old old "
  check "corrected test" "$(has tests-first.txt 'correct a')$(has tests-first.txt '^+two')" yesyes
  check "corrected test, quoted name" "$(has tests-first.txt '^+three')" yes
  check "no since" "$([[ -e "$tmp/out/since.patch" ]] && echo yes || echo no)" no
  out=$(inputs "$tmp/out" main --repo "$tmp/repo" --since t~1)
  check "since" "$(jq -c .files <<<"$out")$(has since.patch '^+b$')" '["a.test.ts"]no'
  check "unknown since" "$( (inputs "$tmp/out" main --repo "$tmp/repo" --since nope) >/dev/null 2>&1 && echo ok || echo refused)" refused
  echo dirty >"$tmp/repo/x"
  check "dirty tree" "$( (inputs "$tmp/out" main --repo "$tmp/repo") >/dev/null 2>&1 && echo ok || echo refused)" refused
  rm -rf "$tmp"
  (( fails == 0 )) || { echo "review-inputs self-test: $fails failure(s)"; exit 1; }
  echo "review-inputs self-test: all cases pass"
}

case "${1:-}" in
  --self-test) self_test ;;
  ""|-h|--help) awk 'NR > 1 { if (!/^#/) exit; print }' "$0"; exit 2 ;;
  *) (($# >= 2)) || die "usage: review-inputs.sh <dir> <base-ref> [options]"; inputs "$@" ;;
esac
