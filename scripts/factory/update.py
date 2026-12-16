"""The update of a story branch from the default branch, before its first ticket and before its final pull request,
in the workflow factory-update.yml: commands `update-inputs`, `update-merge`, `update-finish` and `update-pr`. Another
story may have merged since the story branch was created: its code and its migrations come in here, and the checks of
the rounds run on both."""
import json
import os
import subprocess
import sys
from pathlib import Path

from .config import PLUGIN
from .github import api, auto_merge, git, label, ours, output, owner, pages
from .story_rules import final_of
from .stories import load
from .text import prompt
from .update_rules import UPDATE, migration_renames, no_update, update_branch

MESSAGE = "merge: bring {default} into the story"
AUTHOR = ["-c", "user.name=factory", "-c", "user.email=factory@users.noreply.github.com"]


def update_inputs(identifier, folder, when="end"):
    """Starts the update of a story branch: merges the default branch into it, on update/<head>. `when`: start
    (before the first ticket of the pipeline) or end (before the final pull request). Prints GitHub outputs: `start`
    (the story head; empty: nothing to do), `branch`, `base`, `conflicts` (1 when the merge waits for an agent), `pr`
    (an update already open: its rounds go on)."""
    story, why, _, _, default = load(identifier)
    nothing = dict(start="", branch="", base="", conflicts="", pr="")
    why = why if not story else no_update(when, story["branch"], final_of(story["tickets"]))
    if why:
        print(f"No update: {why}")
        return output(**nothing)
    base = story["branch"]
    found = [p for p in pages(f"pulls?state=open&per_page=100&base={base}")
             if ours(p) and p["head"]["ref"].startswith(UPDATE)]
    if found:
        print(f"The update is already open: #{found[0]['number']}.")
        return output(**{**nothing, "pr": found[0]["number"]})
    if subprocess.run(["git", "merge-base", "--is-ancestor", f"origin/{default}", f"origin/{base}"]).returncode == 0:
        print(f"{base} already has every commit of {default}: no update.")
        return output(**nothing)
    start = git("rev-parse", f"origin/{base}").strip()
    branch = update_branch(start)
    git("checkout", "--quiet", "-B", branch, start)
    conflicts = merge_default(default)
    if conflicts:
        # The setup of the project runs next, on the story head: a file with conflict markers, such as a
        # configuration, would make it fail. `update-merge` merges again once it has run.
        git("merge", "--abort")
    d = Path(folder).resolve()
    d.mkdir(parents=True, exist_ok=True)
    (d / "prompt.md").write_text(prompt("update", default=default, base=base, files="\n".join(
        f"- `{f}`" for f in conflicts), standards=PLUGIN / "standards"))
    print(f"Merge of {default} into {base}: " + (f"{len(conflicts)} conflict(s): {', '.join(conflicts)}"
                                                 if conflicts else "no conflict"))
    output(start=start, branch=branch, base=base, conflicts="1" if conflicts else "", pr="")


def merge_default(default):
    """Merges the default branch into the checked-out branch: -> the paths in conflict, [] when it merged."""
    merged = subprocess.run(["git", *AUTHOR, "merge", "--quiet", "--no-ff", "-m", MESSAGE.format(default=default),
                             f"origin/{default}"], capture_output=True, text=True).returncode == 0
    conflicts = [] if merged else git("diff", "--name-only", "--diff-filter=U").splitlines()
    if not merged and not conflicts:
        sys.exit(f"factory.py: the merge of {default} failed without a conflict")
    return conflicts


def update_merge():
    """After the setup of the project: merges the default branch again, and leaves its conflicts to the agent."""
    default = json.loads(Path("agentic.config.json").read_text()).get("defaultBranch", "main")
    conflicts = merge_default(default)
    print(f"Merge of {default}: " + (f"{len(conflicts)} conflict(s) for the agent: {', '.join(conflicts)}"
                                     if conflicts else "no conflict left"))


def update_finish():
    """After the session, if any: ends the merge, then gives the migrations of the story a version after those of the
    default branch, so that they apply in order. Fails on a conflict left."""
    config = json.loads(Path("agentic.config.json").read_text())
    default = config.get("defaultBranch", "main")
    git("add", "--all")
    if Path(git("rev-parse", "--git-path", "MERGE_HEAD").strip()).exists():
        changed = git("diff", "--cached", "--name-only", "HEAD").splitlines()
        marked = subprocess.run(["git", "grep", "--cached", "-l", "-E", "^(<<<<<<<|>>>>>>>)( |$)", "--", *changed],
                                capture_output=True, text=True).stdout.split() if changed else []
        if marked:
            sys.exit(f"factory.py: conflict markers left in {', '.join(marked)}")
        git(*AUTHOR, "commit", "--quiet", "--no-edit")
    globs = [f":(glob){g}" for g in config.get("migrations", {}).get("paths", [])]
    if not globs:
        return print("No migration paths in agentic.config.json: no renaming.")
    mine = git("diff", "--name-only", "--diff-filter=A", f"origin/{default}...HEAD^1", "--", *globs).splitlines()
    empty = git("hash-object", "-t", "tree", "/dev/null").strip()  # ls-tree takes no glob: a diff from nothing does
    theirs = git("diff", "--name-only", empty, f"origin/{default}", "--", *globs).splitlines()
    renames = migration_renames(mine, theirs)
    for old, new in renames:
        git("mv", old, new)
        print(f"{old} -> {new}")
    if renames:
        git(*AUTHOR, "commit", "--quiet", "-m", f"chore: version the migrations of the story after those of {default}")


def update_pr(identifier):
    """Opens the pull request of the update into the story branch, with an auto-merge that keeps the merge commit:
    squashed, the default branch would not be an ancestor of the story branch."""
    branch, base = os.environ["BRANCH"], os.environ["BASE"]
    found = api(f"pulls?state=open&head={owner()}:{branch}&base={base}")
    # No identifier in the title, nor in the branch: Linear would move the story to Done at the merge.
    title = "merge: bring the default branch into the story"
    body = ("The default branch moved since this story started: its changes come in here, so that the checks run on "
            "both. No review by agents: the code of the default branch is already reviewed, and the checks judge the "
            "merge. Conflicts, if any, were resolved by an agent; migrations of the story, if any, got a later "
            "version.")
    pr = found[0] if found else api("pulls", "POST", title=title, head=branch, base=base, body=body)
    label(pr["number"], "agent:claude")
    output(pr=pr["number"])
    auto_merge(pr, base, title, method="merge")
