"""Stories: the launcher (command `start`) and the steps of a story pipeline (`story-plan`, `story-final`,
`story-merge`), which carries the story from its tickets to the merge of its final pull request."""
import json
import os
import re

from .coderabbit import wait_verdict
from .config import settings
from .github import api, as_app, auto_merge, label, output, ours, owner, pages, run
from .linear import STORIES, STORY, blockers_of, linear, truncated
from .review_rules import STOPPED, decode
from .story_rules import (CODERABBIT_ROW, FINAL, MAX_WAVES, area, classify, delivered, final_body, final_of, has_id,
                          slug, waves)

PIPELINE = "factory-story.yml"
TITLE = "Software factory · "  # run-name of the pipeline of a story, in templates/github/workflows/factory-story.yml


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


def read_story(node, statuses, prefix, failed=()):
    """A story of Linear, with the status of each ticket. `failed`: tickets whose sessions failed in this run."""
    branch = find_branch(prefix, node["identifier"])
    pulls = pages(f"pulls?state=all&per_page=100&base={branch}") if branch else []
    tickets, finished = [], set()
    for c in node["children"]["nodes"]:
        blockers = blockers_of(c)
        finished |= {b for b, kind in blockers.items() if kind in ("completed", "canceled")}
        t = {"id": c["identifier"], "title": c["title"], "state": c["state"]["name"], "type": c["state"]["type"],
             "labels": [lb["name"].lower() for lb in c["labels"]["nodes"]], "blockers": list(blockers),
             "area": area(c["description"]), "pr": pull_of(c["identifier"], pulls), "failed": c["identifier"] in failed}
        if delivered(t):
            finished.add(t["id"])
        tickets.append(t)
    for t in tickets:
        t["waiting"] = [b for b in t["blockers"] if b not in finished]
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


def final_pull(story, default):
    """The final pull request of a story, merged or open, or None."""
    found = api(f"pulls?state=all&base={default}&head={owner()}:{story['branch']}") if story["branch"] else []
    return next((p for p in found if p["merged_at"]), None) or next((p for p in found if p["state"] == "open"), None)


def open_final(story, kind, default, verdict=None):
    """Opens or refreshes the final pull request of a story. `verdict`: that of CodeRabbit (cr_verdict), once its
    rounds are over; it turns on the auto-merge when CodeRabbit is done. -> (the pull request, a line about
    CodeRabbit)"""
    findings, unreviewed = decisions_of(story)
    current = final_pull(story, default)
    if current and current["merged_at"]:
        return current, ""
    line, left, done = verdict or ("", None, False)
    # No verdict on the last commit: its findings already published stay, with the blocking marker.
    carried = []
    if current and left is None:
        carried = [r for r in (current["body"] or "").splitlines() if r.startswith(CODERABBIT_ROW)]
    body = final_body(story, findings, unreviewed, left or [], carried)
    if not current:
        pr = api("pulls", "POST", title=f"feat: {story['title']} ({story['id']})", head=story["branch"], base=default,
                 body=body, draft=kind == "draft")
        label(pr["number"], "agent:claude")
        return pr, line
    # Once ready, the description belongs to the humans: only the part of the factory changes.
    old = current["body"] or ""
    part = re.search(re.escape(FINAL[0]) + r"[\s\S]*?" + re.escape(FINAL[1]) + r"\n?", old)
    new = old[:part.start()] + body + old[part.end():] if part else body if current["draft"] else old
    if new != old:
        api(f"pulls/{current['number']}", "PATCH", body=new)
    if kind == "ready" and current["draft"]:
        as_app(lambda: run("gh", "pr", "ready", str(current["number"]), "-R", os.environ["GH_REPO"]))
        current["draft"] = False
    if done:  # no human gate after CodeRabbit: the required checks of the default branch decide
        notify = settings()[0].get("notify", [])
        if notify and not current["assignees"]:  # GitHub mails its assignees when it merges
            api(f"issues/{current['number']}/assignees", "POST", assignees=notify)
        if not current["auto_merge"] and auto_merge(current, default, current["title"], needs=None):
            line += " Auto-merge on."
    return current, line


def report_of(story, line=""):
    rows = "\n".join(f"| {t['id']} | {t['status']} | {t['reason']} |" for t in story["tickets"])
    return (f"### {story['id']}: {story['title']}" + (f"\n\n{line}" if line else "")
            + "\n\n| Ticket | Status | Reason |\n| --- | --- | --- |\n" + rows)


def summary(text):
    print(text)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(text + "\n")


def load(identifier, failed=()):
    """-> (story or None, why not, config, statuses, default branch)."""
    config, team, statuses, prefix = settings()
    default = config.get("defaultBranch", "main")
    node = linear(STORY, id=identifier.upper())["issue"]
    if not node or not node["identifier"].upper().startswith(team.upper() + "-"):
        return None, f"{identifier} is not a story of team {team}.", config, statuses, default
    if truncated(node):
        return None, "Linear returned it incompletely (too many sub-issues, labels or relations).", config, statuses, \
            default
    waiting = [b for b, kind in blockers_of(node).items() if kind not in ("completed", "canceled")]
    if waiting:
        return None, f"It waits for {', '.join(waiting)}.", config, statuses, default
    story = read_story(node, statuses, prefix, failed)
    if node["state"]["name"] == statuses["inReview"]:  # its final pull request is open: only finish it
        for t in (t for t in story["tickets"] if t["status"] == "ready"):
            t["status"], t["reason"] = "waiting", f"the story is in {statuses['inReview']}"
    elif node["state"]["name"] not in (statuses["todo"], statuses["inProgress"]):
        return None, f"It is in {node['state']['name']}, not {statuses['todo']}.", config, statuses, default
    return story, "", config, statuses, default


def story_plan(identifier):
    """First job of a pipeline: the waves of tickets. Creates the story branch. Prints GitHub outputs."""
    story, why, config, _, default = load(identifier)
    planned = waves(story["tickets"]) if story else [[] for _ in range(MAX_WAVES)]
    if story and any(planned) and not story["branch"]:
        story["branch"] = f"{settings()[3]}{story['id'].lower()}-{slug(story['title'])}"
        sha = api(f"git/ref/heads/{default}")["object"]["sha"]
        api("git/refs", "POST", ref=f"refs/heads/{story['branch']}", sha=sha)
    output(**{f"wave{n + 1}": json.dumps(w) for n, w in enumerate(planned)},
           planned=json.dumps([i for w in planned for i in w]),
           parallel=config.get("factory", {}).get("maxTickets", 3))
    summary(report_of(story) if story else f"### {identifier}\n\n{why} Nothing to do.")


def story_final(identifier, planned):
    """After the waves: opens or refreshes the final pull request. Prints the output `pr` when it is ready for
    CodeRabbit. `planned`: the tickets of this run; one that did not merge is stopped."""
    planned = json.loads(planned or "[]")
    # A ticket of this run without a pull request: its sessions failed, or it was refused.
    story, why, _, _, default = load(identifier, failed=planned)
    if not story:
        output(pr="")
        return summary(f"### Final pull request\n\n{why}")
    for t in story["tickets"]:
        if t["id"] in planned and t["status"] == "running":  # its pull request did not merge in this run
            t["status"], t["reason"] = "stopped", "its pull request did not merge: see the jobs of this run"
    kind = final_of(story["tickets"])
    pr = open_final(story, kind, default)[0] if kind else None
    ready = pr and not pr.get("merged_at") and not pr["draft"]
    output(pr=pr["number"] if ready else "")
    where = f" #{pr['number']}" if pr else ""
    summary(report_of(story, f"Final pull request{where}: {kind or 'not yet'}."))


def story_merge(identifier):
    """Last job: once CodeRabbit is done, the decisions in the final description, then the auto-merge."""
    story, why, _, _, default = load(identifier)
    if not story:
        return summary(why)
    current = final_pull(story, default)
    if not current or current["merged_at"]:
        return summary("No final pull request to merge.")
    verdict = wait_verdict(current["number"])
    pr, line = open_final(story, final_of(story["tickets"]) or "ready", default, verdict)
    summary(f"### Final pull request #{pr['number']}\n\n{line}")
    if not verdict[2]:
        raise SystemExit(f"factory.py: CodeRabbit still has findings to fix on #{pr['number']}: "
                         "start the pipeline again")


def to_do(story, default):
    """Does the story need a pipeline? Tickets to carry, or a final pull request to open or to finish."""
    if any(waves([dict(t) for t in story["tickets"]])):
        return True
    kind = final_of(story["tickets"])
    current = final_pull(story, default) if kind else None
    if not kind or (current and current["merged_at"]):
        return False
    return not current if kind == "draft" else not (current and current["auto_merge"])


def start():
    """The launcher: starts the pipeline of each story that has something to do and none running."""
    config, team, statuses, _ = settings()
    states = [statuses["todo"], statuses["inProgress"], statuses["inReview"]]
    listed = linear(STORIES, team=team, states=states)["issues"]
    found, report = listed["nodes"], []
    if truncated(listed):
        report.append(f"More than {len(found)} stories: the others wait for a later run.")
    runs = api(f"actions/workflows/{PIPELINE}/runs?per_page=100")["workflow_runs"]
    default = config.get("defaultBranch", "main")
    for s in sorted(found, key=lambda s: int(s["identifier"].split("-")[1])):
        mine = [r for r in runs if r["display_title"] == TITLE + s["identifier"]]  # the newest first
        if any(r["status"] != "completed" for r in mine):
            report.append(f"- {s['identifier']}: its pipeline is running.")
            continue
        if mine and mine[0]["conclusion"] != "success":  # never again on its own: a human looks first
            report.append(f"- {s['identifier']}: its last pipeline ended in {mine[0]['conclusion']}: re-run its "
                          f"failed jobs, or start it again ({mine[0]['html_url']}).")
            continue
        story, why, *_ = load(s["identifier"])
        if not story or not to_do(story, default):
            report.append(f"- {s['identifier']}: {why or 'nothing to do.'}")
            continue
        api(f"actions/workflows/{PIPELINE}/dispatches", "POST", ref=default, inputs={"story": s["identifier"]})
        report.append(f"- {s['identifier']}: pipeline started.")
    summary("\n".join(report) or f"No story in {statuses['todo']} or {statuses['inProgress']}.")
