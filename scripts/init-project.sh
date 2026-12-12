#!/usr/bin/env bash
# Sets up a project for the agentic workflow (standards/project-contract.md).
# Never overwrites an existing file: it prints what to merge by hand instead.
#
# Usage: init-project.sh <project-dir> [--agent claude|codex|both]   (default: both)
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
dest="${1:?project directory required}"; agent="both"
[[ "${2:-}" == --agent ]] && agent="${3:?claude, codex or both}"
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
