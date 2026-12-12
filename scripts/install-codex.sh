#!/usr/bin/env bash
# Installs the Codex adapter (adapters/codex) into a project: skills, standards and scripts in
# .agents/, reviewer agents, hooks and rules in .codex/. Codex has no documented plugin
# marketplace for agents and hooks, so the files are copied and committed in the project.
#
# Usage: install-codex.sh <project-dir> [--force]
#   Existing files that differ are kept unless --force is given; .codex/hooks.json is never
#   overwritten (merge the guard entry by hand if the project already has hooks).
set -euo pipefail

src="$(cd "$(dirname "$0")/.." && pwd)/adapters/codex"
dest="${1:?project directory required}"; force="${2:-}"
[[ -d "$src/.agents" ]] || { echo "install-codex.sh: run scripts/build_adapters.py first" >&2; exit 1; }
[[ -d "$dest" ]] || { echo "install-codex.sh: $dest is not a directory" >&2; exit 1; }

kept=0
while IFS= read -r -d '' file; do
  rel="${file#"$src"/}"; target="$dest/$rel"
  mkdir -p "$(dirname "$target")"
  if [[ -e "$target" ]] && ! cmp -s "$file" "$target"; then
    if [[ "$rel" == .codex/hooks.json || "$force" != --force ]]; then
      echo "kept (differs): $rel"; kept=$((kept + 1)); continue
    fi
  fi
  cp -p "$file" "$target"
done < <(find "$src" -type f -print0)

# Generated skills are replaced as a whole: remove skills that no longer exist in the adapter.
for dir in "$dest/.agents/skills"/*/; do
  name=$(basename "$dir")
  [[ -d "$src/.agents/skills/$name" ]] || [[ ! -f "$dir/.agentic" ]] || rm -rf "$dir"
done
for dir in "$src/.agents/skills"/*/; do touch "$dest/.agents/skills/$(basename "$dir")/.agentic"; done

echo "Codex adapter $(cat "$src/.agents/VERSION") installed in $dest ($kept file(s) kept)."
echo "Trust the project's .codex/ layer in Codex so that its agents, hooks and rules load."
