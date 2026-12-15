"""The scheduler (command `start`): starts the ready tickets of each story and opens the final pull requests."""
import json
import os
import re
from pathlib import Path

from .coderabbit import coderabbit_step
from .config import settings
from .github import api, as_app, auto_merge, label, ours, owner, pages, run
from .linear import STORIES, STORY, blockers_of, linear, truncated
from .review_rules import STOPPED, decode
from .story_rules import (CODERABBIT_ROW, FINAL, area, classify, delivered, final_body, final_of, has_id,
                          schedule, slug)


def find_branch(prefix, identifier):
    refs = api(f"git/matching-refs/heads/{prefix}{identifier.lower()}")
    names = [ref["ref"].removeprefix("refs/heads/") for ref in refs]
    return next((n for n in names if has_id(n, identifier, prefix)), None)


def pull_of(identifier, pulls):
    """The pull request of a ticket: merged, else open, else the last closed one. Its branch may have a folder, as
    `feature/abc-12-...` from Linear, made before the factory."""
    mine = [p for p in pulls if ours(p) and has_id(p["head"]["ref"].rsplit("/", 1)[-1], identifier)]
    p = (next((p for p in mine if p["merged_at"]), None) or next((p for p in mine if p["state"] == "open"), None)
         or next(iter(mine), None))
    if not p:
        return None
    is_open = p["state"] == "open"
    return {"number": p["number"], "head": p["head"]["sha"], "merged": bool(p["merged_at"]),
            "closed": not is_open and not p["merged_at"],
            "stopped": any(lb["name"] == STOPPED for lb in p["labels"]),
            "conflict": is_open and api(f"pulls/{p['number']}")["mergeable_state"] == "dirty"}


def read_story(node, statuses, prefix, runs):
    """A story of Linear, with the status of each ticket."""
    branch = find_branch(prefix, node["identifier"])
    pulls = pages(f"pulls?state=all&per_page=100&base={branch}") if branch else []
    tickets, finished = [], set()
    for c in node["children"]["nodes"]:
        blockers = blockers_of(c)
        finished |= {b for b, kind in blockers.items() if kind in ("completed", "canceled")}
        mine = [r for r in runs if r["display_title"] == c["identifier"]]
        t = {"id": c["identifier"], "title": c["title"], "state": c["state"]["name"], "type": c["state"]["type"],
             "labels": [lb["name"].lower() for lb in c["labels"]["nodes"]], "blockers": list(blockers),
             "area": area(c["description"]), "pr": pull_of(c["identifier"], pulls),
             "active": any(r["status"] != "completed" for r in mine),
             "failures": sum(r["status"] == "completed" and r["conclusion"] != "success" for r in mine)}
        if delivered(t):
            finished.add(t["id"])
        tickets.append(t)
    for t in tickets:
        t["status"], t["reason"] = classify(t, finished, statuses)
    return {"id": node["identifier"], "title": node["title"], "branch": branch, "tickets": tickets}


def decisions_of(story):
    """The decisions of every pull request merged into the story branch, not only those of tickets: a round of fixes
    is reviewed too. -> (findings, merged pull requests whose last commit has no factory review)"""
    findings, unreviewed = [], []
    for p in pages(f"pulls?state=closed&per_page=100&base={story['branch']}"):
        if not p["merged_at"] or not ours(p):
            continue
        comment, state = decode(pages(f"issues/{p['number']}/comments?per_page=100"))
        if not comment or state["head"] != p["head"]["sha"]:
            unreviewed.append(p["number"])
        findings += [(p["number"], f) for f in state["findings"] if f["status"] in ("kept", "removed")]
    findings.sort(key=lambda x: (x[1]["severity"] != "blocking", x[1]["status"] != "kept"))
    return findings, unreviewed


def open_final(story, kind, default):
    """Opens or refreshes the final pull request of a story. -> the line of the summary about CodeRabbit."""
    findings, unreviewed = decisions_of(story)
    found = api(f"pulls?state=all&base={default}&head={owner()}:{story['branch']}")
    if any(p["merged_at"] for p in found):
        return ""
    current = next((p for p in found if p["state"] == "open"), None)
    # Before the body: its findings left are decisions, and one write keeps the label of an unchanged set.
    line, left, done = "", [], False
    if current and not current["draft"]:  # CodeRabbit reviews no draft
        line, left, done = coderabbit_step(current, default)
    # No verdict on the last commit: its findings already published stay, with the blocking marker.
    carried = []
    if left is None:
        carried = [r for r in (current["body"] or "").splitlines() if r.startswith(CODERABBIT_ROW)]
    body = final_body(story, findings, unreviewed, left or [], carried)
    if not current:
        pr = api("pulls", "POST", title=f"feat: {story['title']} ({story['id']})", head=story["branch"], base=default,
                 body=body, draft=kind == "draft")
        label(pr["number"], "agent:claude")
        return line
    # Once ready, the description belongs to the humans: only the part of the factory changes.
    old = current["body"] or ""
    part = re.search(re.escape(FINAL[0]) + r"[\s\S]*?" + re.escape(FINAL[1]) + r"\n?", old)
    new = old[:part.start()] + body + old[part.end():] if part else body if current["draft"] else old
    if new != old:
        api(f"pulls/{current['number']}", "PATCH", body=new)
    if kind == "ready" and current["draft"]:
        as_app(lambda: run("gh", "pr", "ready", str(current["number"]), "-R", os.environ["GH_REPO"]))
    if done:  # no human gate after CodeRabbit: the required checks of the default branch decide
        notify = settings()[0].get("notify", [])
        if notify and not current["assignees"]:  # GitHub mails its assignees when it merges
            api(f"issues/{current['number']}/assignees", "POST", assignees=notify)
        if not current["auto_merge"] and auto_merge(current, default, current["title"], needs=None):
            line += " Auto-merge on."
    return line


def ticket_runs(since):
    """Every session of factory-ticket.yml since this date, however old: two failures stop a ticket for good."""
    if not since:
        return []
    out = run("gh", "api", "--paginate", "--slurp", f"repos/{os.environ['GH_REPO']}/actions/workflows/"
              f"factory-ticket.yml/runs?per_page=100&created=%3E%3D{since}")
    return [r for page in json.loads(out) for r in page["workflow_runs"]]


def report_of(story, kind, line):
    text = f"### {story['id']}" + (f": final pull request {kind}" if kind else "") + (f"\n\n{line}" if line else "")
    rows = "\n".join(f"| {t['id']} | {t['status']} | {t['reason']} |" for t in story["tickets"])
    return text + "\n\n| Ticket | Status | Reason |\n| --- | --- | --- |\n" + rows


def start():
    config, team, statuses, prefix = settings()
    default = config.get("defaultBranch", "main")
    states = [statuses["todo"], statuses["inProgress"], statuses["inReview"]]
    listed = linear(STORIES, team=team, states=states)["issues"]
    found, stories, report = listed["nodes"], [], []
    if truncated(listed):
        report.append(f"More than {len(found)} stories: the others wait for a later run.")
    runs = ticket_runs(min((s["createdAt"][:10] for s in found), default=None))

    # Read the stories.
    for s in sorted(found, key=lambda s: int(s["identifier"].split("-")[1])):
        node = linear(STORY, id=s["identifier"])["issue"]
        if truncated(node):
            report.append(f"### {node['identifier']}\n\nLinear returned it incompletely (too many sub-issues, labels "
                          "or relations): nothing is started.")
            continue
        waiting = [b for b, kind in blockers_of(node).items() if kind not in ("completed", "canceled")]
        if waiting:
            report.append(f"### {node['identifier']}\n\nWaits for {', '.join(waiting)}.")
            continue
        story = read_story(node, statuses, prefix, runs)
        if s["state"]["name"] == statuses["inReview"]:  # its final pull request is open: only finish it
            for t in (t for t in story["tickets"] if t["status"] == "ready"):
                t["status"], t["reason"] = "waiting", f"the story is in {statuses['inReview']}"
        stories.append(story)

    # Start the ready tickets.
    for t in schedule(stories, config.get("factory", {}).get("maxTickets", 3)):
        story = next(s for s in stories if t in s["tickets"])
        if not story["branch"]:
            story["branch"] = f"{prefix}{story['id'].lower()}-{slug(story['title'])}"
            sha = api(f"git/ref/heads/{default}")["object"]["sha"]
            api("git/refs", "POST", ref=f"refs/heads/{story['branch']}", sha=sha)
        api("actions/workflows/factory-ticket.yml/dispatches", "POST", ref=default, inputs={"ticket": t["id"]})
        t["status"], t["reason"] = "running", "started now"

    # Open or refresh the final pull requests.
    for story in stories:
        kind = final_of(story["tickets"])
        report.append(report_of(story, kind, open_final(story, kind, default) if kind else ""))

    text = "\n\n".join(report) or f"No story in {statuses['todo']} or {statuses['inProgress']}."
    print(text)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text(text + "\n")
