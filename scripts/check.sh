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

echo "== CodeRabbit parser"
scripts/coderabbit.sh --self-test

echo "== CI review"
scripts/ci-review.sh --self-test

echo "== review inputs, delivery"
scripts/review-inputs.sh --self-test
scripts/deliver.sh --self-test

echo "== JSON files"
find . -name '*.json' -not -path './.git/*' -print0 | xargs -0 -n1 jq empty

echo "== adapters match the sources"
python3 scripts/build_adapters.py --check

echo "== relative links in Markdown"
python3 - <<'PY'
import re, sys
from pathlib import Path
bad = []
for md in Path(".").rglob("*.md"):
    if ".git" in md.parts or "adapters" in md.parts or "templates" in md.parts:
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
