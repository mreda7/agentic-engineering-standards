"""The screen tour on the base of a pull request, for a project that starts from an existing UI
(docs/spec-existing-ui.md, § 4): command `base-tour`. The UI and UX reviewers compare the screenshots of the head
with those of the base, the screens as they are before the change."""
import json
import re
import subprocess
from pathlib import Path

from .github import git, show

SCREENSHOTS = "test-results/screenshots"  # where the end-to-end tests of a project write them (factory-ci template)


def commands_of(agents_md):
    """The commands of § Commands of an AGENTS.md, `name: command` lines -> {name: command}."""
    m = re.search(r"^## Commands\s*$(.*?)(?=^## |\Z)", agents_md or "", re.M | re.S)
    found = re.findall(r"^([a-z][a-z0-9-]*):[ \t]*(\S.*?)\s*$", m[1] if m else "", re.M)
    return {name: command for name, command in found}


def tour_of(agents_md, config):
    """-> (install, tour) commands of the base, or the reason there is no tour of the base."""
    if not (config or {}).get("existingUi"):
        return "the project does not start from an existing UI"
    commands = commands_of(agents_md)
    if "screen-tour" not in commands:
        return "the base declares no screen-tour command in AGENTS.md § Commands"
    return commands.get("install"), commands["screen-tour"]


def base_screens(d):
    """The line of the prompt of a UI or UX reviewer about the screenshots of the base."""
    return (f"- Screenshots of the base, the screens before this change: `{d}/screenshots-base/`. Compare each screen "
            "of the head with its screen at the base, and report a change that the ticket does not ask for. Never "
            "compare with an older state of the screen. Missing or empty: no reference; judge without it, and say so "
            "in your summary.")


def base_tour(base_ref, folder):
    """Runs the screen tour of the base in a worktree at `folder`; its screenshots go to `folder`/test-results/
    screenshots. The server of the head has stopped with its end-to-end tests: the tour serves the base, built from
    its own worktree. The local stack keeps the migrations of the head, which the base must work with, as a deployed
    version does. Never fails the job: without screenshots of the base, the reviewers judge without them."""
    base = git("merge-base", f"origin/{base_ref}", "HEAD").strip()
    show_json = show(base, "agentic.config.json")
    plan = tour_of(show(base, "AGENTS.md"), json.loads(show_json) if show_json else {})
    if isinstance(plan, str):
        return print(f"No tour of the base: {plan}.")
    install, tour = plan
    git("worktree", "add", "--quiet", "--detach", folder, base)
    print(f"Screen tour of the base {base[:7]}: {tour}")
    for command in filter(None, (install, tour)):
        done = subprocess.run(["bash", "-c", command], cwd=folder)
        if done.returncode != 0:
            return print(f"::warning::The screen tour of the base failed ({command}): the reviewers judge without it.")
    shots = Path(folder) / SCREENSHOTS
    print(f"{len(list(shots.glob('**/*.png'))) if shots.is_dir() else 0} screenshot(s) of the base.")
