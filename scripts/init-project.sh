#!/usr/bin/env bash
# Sets up a project for the software factory (docs/factory.md, standards/project-contract.md).
# Never overwrites an existing file: it prints what to merge by hand instead.
#
# Usage: init-project.sh <project-dir>
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
dest="${1:?project directory required}"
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
place claude/settings.json .claude/settings.json
for w in agentic-pr-checks factory factory-ticket factory-review factory-coderabbit; do
  place "github/workflows/$w.yml" ".github/workflows/$w.yml"
done
[[ -e "$dest/CLAUDE.md" ]] || { printf '@AGENTS.md\n' >"$dest/CLAUDE.md"; echo "created: CLAUDE.md"; }

cat <<'NEXT'

Next steps:
  1. Fill AGENTS.md (Commands, Rules) and agentic.config.json (tracker team, statuses).
  2. Follow docs/factory.md § Set up a project: GitHub App, variables and secrets, setup action,
     screenshots, branch protection, Linear.
  3. Claude Code, for /spec: claude plugin install agentic@agentic-engineering-standards --scope project
NEXT
