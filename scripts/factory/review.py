"""Review and fix of a pull request to a story branch, in a round of the pipeline: commands `plan`, `inputs`,
`conclude` and `fix-inputs`."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from .config import PLUGIN
from .github import BOT, api, git, label, ours, output, pages, show
from .linear import fetch_ticket
from .review_rules import (LIMITS, OPEN, SCREENS, STOPPED, decide, decode, merge, pending_fix, render, select,
                           title_of)
from .text import prompt
from .tour import base_screens
from .update_rules import UPDATE

LOCKFILES = [":(exclude,glob)**/package-lock.json", ":(exclude,glob)**/pnpm-lock.yaml",
             ":(exclude,glob)**/*.lock", ":(exclude,glob)**/go.sum"]


def checklists_of(base, config):
    """{name: globs} of the project checklists at the base: a branch cannot relax its own review.
    Scope: `paths: ["src/billing/*"]` in the front matter; without it, every change."""
    folder, found = config.get("reviewChecklists", "docs/agents"), {}
    for path in git("ls-tree", "--name-only", base, f"{folder}/").splitlines():
        m = re.fullmatch(r"review-([a-z0-9-]+)\.md", Path(path).name)
        if m and m[1] not in ("code", "security", "ui", "ux"):
            scope = re.match(r"---\n(?:.*\n)*?paths: *(\[.*\])\n(?:.*\n)*?---\n", show(base, path))
            found[m[1]] = json.loads(scope[1]) if scope else ["*"]
    return found


def review_inputs(d, base, since=""):
    """What a reviewer receives (standards/review/format.md), in `d`. The checkout is the head.
    - diff.patch: the diff of the branch, without lockfiles;
    - since.patch: the diff since `since`, when it is set;
    - base-rules/: the rule files that the branch changes, at the base: that version applies;
    - tests-first.txt: what happened since to the files of each "add failing tests" commit."""
    if git("status", "--porcelain").strip():  # an uncommitted change would be judged by nobody
        sys.exit("factory.py: the working tree is not clean")
    d.mkdir(parents=True, exist_ok=True)
    (d / "diff.patch").write_text(git("diff", base, "HEAD", "--", ".", *LOCKFILES))
    if since:
        (d / "since.patch").write_text(git("diff", since, "HEAD", "--", ".", *LOCKFILES))
    (d / "base-rules").mkdir(exist_ok=True)
    for f in git("diff", "--no-renames", "--name-only", base, "HEAD").splitlines():
        if re.search(r"(^|/)(AGENTS\.md|CLAUDE\.md|review-[^/]*\.md)$", f) and (text := show(base, f)) is not None:
            (d / "base-rules" / f).parent.mkdir(parents=True, exist_ok=True)
            (d / "base-rules" / f).write_text(text)
    out = []
    for line in git("log", "--reverse", "--format=%H %s", f"{base}..HEAD").splitlines():
        sha, subject = line.split(" ", 1)
        if subject.startswith("test") and "add failing tests" in subject:
            files = git("diff-tree", "--no-commit-id", "--name-only", "-r", "-z", sha).split("\0")[:-1]
            out += [f"### Test files of {sha}: commits since, then diff to the head",
                    git("log", "--format=%h %s%n%b", f"{sha}..HEAD", "--", *files),
                    git("diff", sha, "HEAD", "--", *files)]
    (d / "tests-first.txt").write_text("\n".join(out))


class Context:
    """The pull request under review. The checkout is at its head."""

    def __init__(self, number):
        self.pr = api(f"pulls/{number}")
        self.number, self.head = number, git("rev-parse", "HEAD").strip()
        self.base = git("merge-base", f"origin/{self.pr['base']['ref']}", "HEAD").strip()
        self.config = json.loads(show(self.base, "agentic.config.json") or "{}")
        self.comment, self.state = decode(pages(f"issues/{number}/comments?per_page=100"))
        trailers = git("log", "--format=%(trailers:key=Factory-Fix,valueonly)", f"{self.base}..HEAD").split()
        self.counts = {reason: trailers.count(reason) for reason in LIMITS}
        # Another base, or rewritten history: everything is reviewed again.
        last = self.state["head"]
        known = last and self.state["base"] == self.base and subprocess.run(
            ["git", "merge-base", "--is-ancestor", last, "HEAD"], capture_output=True).returncode == 0
        self.since = last if known else ""

    def files(self, start):
        return git("diff", "--no-renames", "--name-only", start, "HEAD").splitlines()


def plan():
    """After the checks of a head: fix, review, stop or nothing. HEAD and CONCLUSION come from the job Running the
    checks of the round. Prints GitHub outputs."""
    sha, conclusion = os.environ["HEAD"], os.environ["CONCLUSION"]

    def skip(why):
        print(f"Nothing to do: {why}")
        output(action="none", fix="", pr="", reviewers="[]")

    found = [p for p in pages(f"commits/{sha}/pulls?per_page=100")
             if p["state"] == "open" and p["head"]["sha"] == sha and ours(p)]
    if len(found) != 1:
        return skip("no open pull request of this repository has this commit as its head")
    ctx = Context(found[0]["number"])
    if ctx.pr["draft"] or not ctx.pr["base"]["ref"].startswith(ctx.config.get("storyBranchPrefix", "story/")):
        return skip("not a ticket pull request ready for review")
    reviewed = ctx.state["head"] if ctx.since else ""
    # A run that stopped between the comment and the status: review the head again, which posts the status.
    posted = reviewed != ctx.head or any(s["context"] == "review" and s["creator"]["login"] == BOT
                                         for s in pages(f"commits/{ctx.head}/statuses?per_page=100"))
    action, fix = decide(conclusion, ctx.counts, reviewed, ctx.head, posted, pending_fix(ctx.state["findings"]))
    reviewers = []
    if action == "review" and ctx.pr["head"]["ref"].startswith(UPDATE):
        print("An update from the default branch: no reviewer, the checks judge the merge.")
    elif action == "review":
        lists = checklists_of(ctx.base, ctx.config)
        screens = ctx.config.get("factory", {}).get("screens", SCREENS)
        since_files = ctx.files(ctx.since) if ctx.since else None
        names = select(ctx.files(ctx.base), since_files, ctx.state, screens, lists)
        reviewers = [{"name": n, "model": model_of(n), "title": title_of(n)} for n in names]
    print(f"CI {conclusion}, fixes {ctx.counts}: {action} {fix} {[r['name'] for r in reviewers]}")
    output(action=action, fix=fix, pr=ctx.number, reviewers=json.dumps(reviewers))


def role_of(reviewer):
    """-> (front matter, instructions) of the agent of this reviewer."""
    name = f"{reviewer}-reviewer" if reviewer in ("code", "security", "ui", "ux") else "checklist-reviewer"
    _, head, body = (PLUGIN / f"agents/{name}.md").read_text().split("---\n", 2)
    return head, body.replace("${CLAUDE_PLUGIN_ROOT}", str(PLUGIN))


def model_of(reviewer):
    return re.search(r"^model: (\S+)$", role_of(reviewer)[0], re.M)[1]


def inputs(reviewer, folder):
    """The inputs and the prompt of one reviewer, in `folder`."""
    ctx, d = Context(os.environ["PR"]), Path(folder).resolve()
    review_inputs(d, ctx.base, ctx.since)
    (d / "ticket.md").write_text(fetch_ticket(ctx.pr["head"]["ref"], ctx.config.get("tracker", {}).get("team")))
    mine = [f for f in ctx.state["findings"] if f["reviewer"] == reviewer and f["status"] in OPEN]
    (d / "open.json").write_text(json.dumps(mine, indent=1))
    (d / "answers.md").write_text(git("log", "--grep=^Factory-Fix:", "--format=%h %s%n%b",
                                      f"{ctx.since or ctx.base}..HEAD"))
    lines = [
        role_of(reviewer)[1], "## This review", "",
        f"- Repository, checked out at the head: `{Path.cwd()}`. Head: `{ctx.head}`. Branch base: `{ctx.base}`.",
        f"- Ticket: `{d}/ticket.md`.",
        f"- Diff of the pull request, without lockfiles: `{d}/diff.patch`.",
        f"- Rule files changed by the branch, as they apply (base version): `{d}/base-rules/`. Empty: none changed.",
        "- Project commands: the checks of this commit are green. Do not report their results as unverified points.",
        f"- Earlier findings still open: `{d}/open.json`. Answers of the author: `{d}/answers.md`."]
    if reviewer == "code":
        lines.append(f"- Tests committed first, and what happened to them since: `{d}/tests-first.txt`. "
                     "Empty: no such commit.")
    elif reviewer in ("ui", "ux"):
        lines.append(f"- Screenshots taken by the end-to-end tests: `{d}/screenshots/`. "
                     "Missing or empty: no screenshot.")
        if ctx.config.get("existingUi"):
            lines.append(base_screens(d))
    elif reviewer != "security":
        folder = ctx.config.get("reviewChecklists", "docs/agents")
        (d / "checklist.md").write_text(show(ctx.base, f"{folder}/review-{reviewer}.md"))
        lines.append(f"- Your checklist: `{d}/checklist.md`.")
    lines += ["", "**Earlier findings.** Give one verdict for each entry of `open.json`, after checking the code at "
              "the head: `resolved` (the defect is gone), `withdrawn` (there is no defect) or `maintained`. An answer "
              "is a claim, not a proof: verify it. Never report an earlier finding again as a new one.", ""]
    lines.append(f"**New findings.** Report only defects introduced since the last reviewed commit: `{d}/since.patch`."
                 if ctx.since else "**New findings.** Review the whole diff.")
    if ctx.counts["review"] >= LIMITS["review"]:
        remove = (", or `remove` the part concerned, which a follow-up ticket will redo. Remove what is worse than "
                  "nothing for a user; keep the rest." if ctx.counts["remove"] < LIMITS["remove"]
                  else ". Removing is no longer possible.")
        lines += ["", "**This is the last round: you decide.** For each blocking or must-fix finding, maintained or "
                  "new, give `decision` and `risk` (one sentence for the human who reads the final pull request): "
                  "`keep` the code as it is and accept the risk" + remove]
    lines += ["", "Return the structured output instead of the Markdown report: the fields are those of `format.md` "
              "§ A finding. `file` is relative to the repository."]
    (d / "prompt.md").write_text("\n".join(lines) + "\n")


def conclude(folder):
    """Merge the results of the reviewers, then post the comment and the `review` status."""
    env = os.environ
    ctx, url = Context(env["PR"]), f"{env['GITHUB_SERVER_URL']}/{env['GH_REPO']}/actions/runs/{env['GITHUB_RUN_ID']}"

    def status(state, text):
        api(f"statuses/{ctx.head}", "POST", context="review", state=state, description=text[:140], target_url=url)

    if ctx.pr["state"] != "open" or ctx.pr["head"]["sha"] != ctx.head:
        print("The pull request moved: the next run reviews it.")
        return output(fix="")
    suggestions, unverified, fix = [], [], ""
    if env["ACTION"] == "stop":
        summary = f"stopped. The checks are still red after {LIMITS['ci']} fixes: a human must look."
        label(ctx.number, STOPPED)
        verdict = "failure"
    else:
        names = [r["name"] for r in json.loads(env["REVIEWERS"])]
        missing = [n for n in names if not (Path(folder) / f"{n}.json").exists()]
        if missing:
            status("error", f"No result from {', '.join(missing)}: re-run the failed jobs")
            sys.exit(f"factory.py: no result from {', '.join(missing)}")
        results = {n: json.loads((Path(folder) / f"{n}.json").read_text()) for n in names}
        ctx.state["findings"], suggestions, unverified, fix = merge(ctx.state, results, ctx.counts)
        ctx.state.update(head=ctx.head, base=ctx.base)
        left = sum(f["status"] in OPEN for f in ctx.state["findings"])
        kept = sum(f["status"] == "kept" for f in ctx.state["findings"])
        summary = f"{left} finding(s) to fix" if left else "passed" + (f", {kept} risk(s) accepted" if kept else "")
        verdict = "failure" if left else "success"
        if any(lb["name"] == STOPPED for lb in ctx.pr["labels"]):
            api(f"issues/{ctx.number}/labels/{STOPPED}", "DELETE")
    commit = f"Commit {ctx.head[:7]}."
    body = render(ctx.state, f"{summary} {commit}" if summary.endswith(".") else f"{summary}. {commit}",
                  suggestions, unverified)
    # The comment first: a `review` status says that the decisions are saved. Without the status, `plan` reviews
    # again.
    if ctx.comment:
        api(f"issues/comments/{ctx.comment}", "PATCH", body=body)
    else:
        api(f"issues/{ctx.number}/comments", "POST", body=body)
    status(verdict, summary)
    output(fix=fix)


def fix_inputs(reason, folder):
    """The inputs and the prompt of a fix: ci (red checks), review (open findings) or remove."""
    ctx, d = Context(os.environ["PR"]), Path(folder).resolve()
    if reason == "ci":
        problem = (f"## Problem\n\nThe checks are red. The end of the logs of the failed jobs is in `{d}/ci.log`. "
                   "Reproduce the failure before you fix it. If it does not come from the code (network, runner), "
                   "change nothing and say so: the checks then run again.")
        if os.environ.get("MERGED"):
            problem += ("\n\nThe story branch was merged into this branch first: a ticket merged since may have "
                        "repaired the failure already. Then change nothing and say so.")
        item = "failed check, with its name as `id`"
    else:
        wanted = "removing" if reason == "remove" else "open"
        (d / "findings.json").write_text(json.dumps([f for f in ctx.state["findings"] if f["status"] == wanted],
                                                    indent=1))
        problem = f"## Problem\n\nThe reviewers left findings on this pull request: `{d}/findings.json`."
        if reason == "remove":
            problem += (" They decided to **remove** the part of the code concerned by each: take it out, with what "
                        "only serves it, and leave the rest working. Do not repair it and do not decline.")
        item = "finding, with its `id`"
    (d / "prompt.md").write_text(prompt("fix", plugin=PLUGIN, problem=problem, item=item))
