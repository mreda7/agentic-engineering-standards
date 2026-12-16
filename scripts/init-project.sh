#!/usr/bin/env bash
# Sets up a project for the software factory (docs/factory.md, standards/project-contract.md).
# Never overwrites an existing file: it prints what to merge by hand instead.
#
# Usage: init-project.sh [--existing-ui <origin>] <project-dir>
#   --existing-ui <origin>  the project starts from a UI prototype already in the repository, made with <origin>
#                           (lovable…): records it in agentic.config.json, and scans the history for secrets.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
origin=""
if [[ "${1:-}" == "--existing-ui" ]]; then
  origin="${2:?--existing-ui needs the tool the prototype comes from (lovable…)}"
  shift 2
fi
dest="${1:?project directory required}"
[[ -d "$dest" ]] || { echo "init-project.sh: $dest is not a directory" >&2; exit 1; }

if [[ -n "$origin" ]]; then
  # The prototype is the project: its repository, with its code.
  git -C "$dest" rev-parse --verify --quiet HEAD >/dev/null \
    || { echo "init-project.sh: --existing-ui needs a Git repository with a commit in $dest" >&2; exit 1; }
  [[ -f "$dest/package.json" ]] \
    || { echo "init-project.sh: --existing-ui needs the code of the prototype: no package.json in $dest" >&2; exit 1; }
  command -v jq >/dev/null || { echo "init-project.sh: --existing-ui needs jq" >&2; exit 1; }
fi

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
place pull_request_template.md .github/pull_request_template.md
place claude/settings.json .claude/settings.json
for w in agentic-pr-checks factory factory-story; do
  place "github/workflows/$w.yml" ".github/workflows/$w.yml"
done
[[ -e "$dest/CLAUDE.md" ]] || { printf '@AGENTS.md\n' >"$dest/CLAUDE.md"; echo "created: CLAUDE.md"; }

if [[ -n "$origin" ]]; then
  config="$dest/agentic.config.json"
  if jq -e 'has("existingUi")' "$config" >/dev/null; then
    echo "kept: existingUi of agentic.config.json"
  else
    # An addition, not an overwrite: the other keys stay as they are.
    baseline=$(git -C "$dest" rev-parse HEAD)
    tmp=$(mktemp)
    jq --arg origin "$origin" --arg baseline "$baseline" '. + {existingUi: {origin: $origin, baseline: $baseline}}' \
      "$config" >"$tmp" && mv "$tmp" "$config"
    echo "added: existingUi to agentic.config.json (origin $origin, baseline ${baseline:0:7})"
  fi

  # Prototypes often commit environment files with keys. The values stay redacted in this output.
  echo
  if command -v gitleaks >/dev/null; then
    echo "Secret scan of the whole history (gitleaks):"
    if report=$(gitleaks git --redact --no-banner "$dest" 2>&1); then
      echo "no leak found"
    else
      printf '%s\n' "$report" | tail -n 30
      echo "LEAKS FOUND: rotate each server key above, and rewrite the history before the repository is public."
    fi
  else
    echo "WARNING: gitleaks is not installed: scan the whole history before the repository is public"
    echo "  (gitleaks git --redact <project-dir>)."
  fi
fi

cat <<'NEXT'

Next steps:
  1. Fill AGENTS.md (Commands, Rules) and agentic.config.json (tracker team, statuses).
  2. Follow docs/factory.md § Set up a project: GitHub App, variables and secrets, setup action,
     screenshots, branch protection, Linear.
  3. Claude Code, for /spec: claude plugin install agentic@agentic-engineering-standards --scope project
NEXT
if [[ -n "$origin" ]]; then
  cat <<'NEXT'
  Existing UI:
  4. Turn off the sync of the prototyping tool with this repository: from now on, the factory writes here, through
     reviewed pull requests.
  5. Keep the repository private until the secret scan is clean.
  6. Run /agentic:plan-prd: it reads the screens from the code, and plans the Foundation milestone first.
NEXT
fi
