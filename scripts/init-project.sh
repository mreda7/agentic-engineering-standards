#!/usr/bin/env bash
# Sets up a project for the agentic workflow (standards/project-contract.md).
# Never overwrites an existing file: it prints what to merge by hand instead.
#
# Usage: init-project.sh <project-dir> [--agent claude|codex|both] [--ci-review]
#   --agent      default: both
#   --ci-review  also place the workflow of the CI review (standards/delivery.md § CI review)
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
dest="${1:?project directory required}"; agent="both"; ci_review=""; shift
while (($#)); do
  case "$1" in
    --agent) agent="${2:?claude, codex or both}"; shift 2 ;;
    --ci-review) ci_review=1; shift ;;
    *) echo "init-project.sh: unknown argument $1" >&2; exit 2 ;;
  esac
done
[[ -d "$dest" ]] || { echo "init-project.sh: $dest is not a directory" >&2; exit 1; }

place() { # <template> <target relative to the project>
  local target="$dest/$2"
  if [[ -e "$target" ]]; then
    echo "exists, merge by hand: $2 (template: templates/$1)"
  else
    mkdir -p "$(dirname "$target")"; cp "$root/templates/$1" "$target"; echo "created: $2"
  fi
}

place AGENTS.md AGENTS.md
place agentic.config.json agentic.config.json
place coderabbit.yaml .coderabbit.yaml
place pull_request_template.md .github/pull_request_template.md
place github/workflows/agentic-pr-checks.yml .github/workflows/agentic-pr-checks.yml
if [[ -n "$ci_review" ]]; then
  place github/workflows/agentic-review.yml .github/workflows/agentic-review.yml
  echo "CI review: add the repository secrets LINEAR_API_KEY, and ANTHROPIC_API_KEY or CLAUDE_CODE_OAUTH_TOKEN"
  echo "CI review: keep the same version in agentic-review.yml and in .claude/settings.json (v0.5.0 or later)"
fi
if [[ "$agent" == claude || "$agent" == both ]]; then
  place claude/settings.json .claude/settings.json
  [[ -e "$dest/CLAUDE.md" ]] || { printf '@AGENTS.md\n' >"$dest/CLAUDE.md"; echo "created: CLAUDE.md"; }
fi
if [[ "$agent" == codex || "$agent" == both ]]; then
  "$root/scripts/install-codex.sh" "$dest"
fi

cat <<'NEXT'

Next steps:
  1. Fill AGENTS.md (Commands, Rules) and agentic.config.json (tracker team, statuses).
  2. Claude Code: claude plugin install agentic@agentic-engineering-standards --scope project
  3. Optional: set up the GitHub App identity (standards/identity.md).
  4. Commit the files, then: /agentic:spec <story> and /agentic:implement-story <story>
     (Codex: $spec <story>, $implement-story <story>).
NEXT
