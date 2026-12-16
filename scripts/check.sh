#!/usr/bin/env bash
# Checks of this repository, run by CI (.github/workflows/check.yml) and before each commit.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== shell syntax"
for f in scripts/*.sh; do bash -n "$f"; done
if command -v shellcheck >/dev/null; then
  echo "== shellcheck"; shellcheck -S warning scripts/*.sh
else
  echo "== shellcheck not installed: skipped (CI runs it)"
fi

echo "== guard rules"
scripts/guard.sh --self-test

echo "== factory"
scripts/factory.py --self-test
long=$(awk 'length > 120 { print FILENAME ":" FNR }' scripts/factory.py scripts/factory/*.py scripts/factory/tests/*.py)
[[ -z "$long" ]] || { echo "lines over 120 characters:"; echo "$long"; exit 1; }

echo "== init-project.sh"
fixture=$(mktemp -d)
trap 'rm -rf "$fixture"' EXIT
mkdir "$fixture/plain" "$fixture/ui"
git -C "$fixture/ui" init -q
git -C "$fixture/ui" -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m init
if scripts/init-project.sh --existing-ui lovable "$fixture/ui" >/dev/null 2>&1; then
  echo "init-project.sh: accepted an existing UI without package.json"; exit 1
fi
echo '{}' >"$fixture/ui/package.json"
scripts/init-project.sh --existing-ui lovable "$fixture/ui" >/dev/null
jq -e --arg head "$(git -C "$fixture/ui" rev-parse HEAD)" \
  '.existingUi == {origin: "lovable", baseline: $head} and .defaultBranch == "main"' "$fixture/ui/agentic.config.json" \
  >/dev/null || { echo "init-project.sh: existingUi not recorded"; exit 1; }
again=$(scripts/init-project.sh --existing-ui other "$fixture/ui")
[[ "$again" == *"kept: existingUi"* ]] && jq -e '.existingUi.origin == "lovable"' "$fixture/ui/agentic.config.json" \
  >/dev/null || { echo "init-project.sh: overwrote existingUi"; exit 1; }
scripts/init-project.sh "$fixture/plain" >/dev/null
jq -e 'has("existingUi") | not' "$fixture/plain/agentic.config.json" >/dev/null \
  || { echo "init-project.sh: existingUi without the option"; exit 1; }
echo "init-project.sh: all cases pass"

echo "== Linear relay"
if command -v node >/dev/null; then
  node templates/supabase/functions/linear-to-factory/relay.test.ts
else
  echo "node not installed: skipped"
fi

echo "== JSON files"
find . -name '*.json' -not -path './.git/*' -print0 | xargs -0 -n1 jq empty

echo "== size of the skills"
# In words, not lines: lines can be made longer. Above the limit, cut a rule, or move a mechanical step to
# a script or a rare case to references/. Raise a limit only with the reason in the pull request.
too_long=0
for f in skills/*/SKILL.md skills/*/references/*.md; do
  [ -f "$f" ] || continue  # a glob that matches nothing
  case "$f" in
    */references/*) max=500 ;;
    skills/plan-prd/SKILL.md) max=1550 ;;  # already longer when the limit was added
    *) max=1300 ;;
  esac
  words=$(wc -w <"$f" | tr -d ' ')
  if (( words > max )); then echo "$f: $words words, limit $max"; too_long=1; fi
done
(( too_long == 0 )) || exit 1
echo "all skills are within their limit"

echo "== relative links in Markdown"
python3 - <<'PY'
import re, sys
from pathlib import Path
bad = []
for md in Path(".").rglob("*.md"):
    if ".git" in md.parts or "templates" in md.parts:
        continue
    for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", md.read_text()):
        if "://" in target or target.startswith("mailto:"):
            continue
        if not (md.parent / target).exists():
            bad.append(f"{md}: {target}")
print("\n".join(bad) or "all links resolve")
sys.exit(1 if bad else 0)
PY
echo "== all checks passed"
