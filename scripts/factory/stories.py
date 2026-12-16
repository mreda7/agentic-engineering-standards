"""Stories: the launcher (command `start`) and the steps of a story pipeline (`story-plan`, `story-final`), which
carries the story from its tickets to the merge of its final pull request."""
import json
import os
import re
import time

from .config import settings
from .github import api, as_app, auto_merge, label, output, ours, owner, pages, run
from .pipeline import final_wait
from .linear import STORIES, STORY, blockers_of, comment, linear, truncated
from .review_rules import STOPPED, decode
from .story_rules import (FINAL, MAX_WAVES, area, classify, delivered, final_body, final_of, has_id, job_title,
                          progress, run_of, slug, waves, work)

PIPELINE = "factory-story.yml"
LAUNCHER = "factory.yml"
STARTED = "Pipelines started"  # the job of a launcher run that started a pipeline (.github/workflows/factory.yml)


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


def open_final(story, kind, default):
    """Opens or refreshes the final pull request of a story. Ready, it gets its auto-merge, with no human: the required
    checks of the default branch decide. -> (the pull request, a line for the summary)"""
    findings, unreviewed = decisions_of(story)
    current = final_pull(story, default)
    if current and current["merged_at"]:
        return current, "merged"
    body = final_body(story, findings, unreviewed)
    if not current:
        current = api("pulls", "POST", title=f"feat: {story['title']} ({story['id']})", head=story["branch"],
                      base=default, body=body, draft=kind == "draft")
        label(current["number"], "agent:claude")
        current.setdefault("assignees", [])
    else:
        # Once ready, the description belongs to the humans: only the part of the factory changes.
        old = current["body"] or ""
        part = re.search(re.escape(FINAL[0]) + r"[\s\S]*?" + re.escape(FINAL[1]) + r"\n?", old)
        new = old[:part.start()] + body + old[part.end():] if part else body if current["draft"] else old
        if new != old:
            api(f"pulls/{current['number']}", "PATCH", body=new)
        if kind == "ready" and current["draft"]:
            as_app(lambda: run("gh", "pr", "ready", str(current["number"]), "-R", os.environ["GH_REPO"]))
            current["draft"] = False
    if kind != "ready":
        return current, "draft: a ticket stopped"
    notify = settings()[0].get("notify", [])
    if notify and not current["assignees"]:  # GitHub mails its assignees when it merges
        api(f"issues/{current['number']}/assignees", "POST", assignees=notify)
    if not current.get("auto_merge") and auto_merge(current, default, current["title"], needs=None):
        return current, "auto-merge on"
    return current, "ready"


def report_of(story, line=""):
    rows = "\n".join(f"| {t['id']} | {t['status']} | {t['reason']} |" for t in story["tickets"])
    return (f"### {story['id']}: {story['title']}" + (f"\n\n{line}" if line else "")
            + "\n\n| Ticket | Status | Reason |\n| --- | --- | --- |\n" + rows)


def run_jobs():
    """The jobs of this run, of its latest attempt."""
    out = run("gh", "api", "--paginate", "--slurp",
              f"repos/{os.environ['GH_REPO']}/actions/runs/{os.environ['GITHUB_RUN_ID']}/jobs?per_page=100")
    return [job for page in json.loads(out) for job in page["jobs"]]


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
    titles = {t["id"]: job_title(t) for t in story["tickets"]} if story else {}
    # Each ticket with the name of its job, for the graph of the run.
    output(**{f"wave{n + 1}": json.dumps([{"id": i, "job": titles[i]} for i in w]) for n, w in enumerate(planned)},
           plan=json.dumps([[{"id": i, "job": titles[i]} for i in w] for w in planned if w]),
           planned=json.dumps([i for w in planned for i in w]),
           parallel=config.get("factory", {}).get("maxTickets", 3))
    summary(report_of(story) if story else f"### {identifier}\n\n{why} Nothing to do.")


def story_final(identifier, planned):
    """After the waves: opens or refreshes the final pull request, with its auto-merge when every ticket is done, then
    waits for its merge. `planned`: the tickets of this run; one that did not merge is stopped."""
    planned = json.loads(planned or "[]")
    # A ticket of this run without a pull request: its sessions failed, or it was refused.
    story, why, _, _, default = load(identifier, failed=planned)
    if not story:
        return summary(f"### Final pull request\n\n{why}")
    for t in story["tickets"]:
        if t["id"] in planned and t["status"] == "running":  # its pull request did not merge in this run
            t["status"], t["reason"] = "stopped", "its pull request did not merge: see the jobs of this run"
    kind = final_of(story["tickets"])
    pr, line = open_final(story, kind, default) if kind else (None, "not yet")
    where = f" #{pr['number']}" if pr else ""
    summary(report_of(story, f"Final pull request{where}: {line}."))
    table = progress(run_jobs())
    if table:
        summary(table)
    if kind == "ready" and not pr["merged_at"]:
        final_wait(pr["number"])


FINAL_JOB = "Final pull request"  # .github/workflows/factory-story.yml


def story_progress(identifier, plan):
    """Beside the tickets of a pipeline: the table of its progress, in one comment of the story in Linear, written again
    every 30 seconds until the job Final pull request ends. `plan`: the waves of the run (output `plan`)."""
    if not os.environ.get("LINEAR_API_KEY"):
        return print("No LINEAR_PROGRESS_KEY: no live progress in Linear.")
    plan, deadline = json.loads(plan or "[]"), time.monotonic() + 350 * 60
    url = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GH_REPO']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    known, last = None, ""
    while True:
        jobs = run_jobs()
        done = any(j["name"].endswith(FINAL_JOB) and j["status"] == "completed" for j in jobs)
        body = (f"**Software factory**: [this run]({url}) {'has ended' if done else 'is running'}.\n\n"
                + progress(jobs, plan))
        if body != last:
            known, last = comment(identifier, url, body, known), body
        if done or time.monotonic() > deadline:
            return print(body)
        time.sleep(30)


def idle(story):
    """Why a story has nothing to do: its tickets that are not done, with their reason."""
    left = [f"{t['id']} {t['reason'] or t['status']}" for t in story["tickets"]
            if t["status"] not in ("done", "ignored")]
    return "nothing to do: " + "; ".join(left) + "." if left else "nothing to do."


def to_do(story, default):
    """What a pipeline of the story would do (`work`), or "": tickets to carry, or a final pull request to open or to
    finish."""
    planned = waves([dict(t) for t in story["tickets"]])
    if any(planned):
        return work(planned)
    kind = final_of(story["tickets"])
    current = final_pull(story, default) if kind else None
    if not kind or (current and current["merged_at"]):
        return ""
    needed = not current if kind == "draft" else not (current and current["auto_merge"])
    return work([]) if needed else ""


def start():
    """The launcher: starts the pipeline of each story that has something to do and none running."""
    config, team, statuses, _ = settings()
    states = [statuses["todo"], statuses["inProgress"], statuses["inReview"]]
    listed = linear(STORIES, team=team, states=states)["issues"]
    found, report = listed["nodes"], []
    if truncated(listed):
        report.append(f"More than {len(found)} stories: the others wait for a later run.")
    runs = api(f"actions/workflows/{PIPELINE}/runs?per_page=100")["workflow_runs"]
    default, started = config.get("defaultBranch", "main"), 0
    for s in sorted(found, key=lambda s: int(s["identifier"].split("-")[1])):
        mine = [r for r in runs if run_of(r["display_title"], s["identifier"])]  # the newest first
        if any(r["status"] != "completed" for r in mine):
            report.append(f"- {s['identifier']}: its pipeline is running.")
            continue
        if mine and mine[0]["conclusion"] != "success":  # never again on its own: a human looks first
            report.append(f"- {s['identifier']}: its last pipeline ended in {mine[0]['conclusion']}: re-run its "
                          f"failed jobs, or start it again ({mine[0]['html_url']}).")
            continue
        story, why, *_ = load(s["identifier"])
        what = to_do(story, default) if story else ""
        if not what:
            report.append(f"- {s['identifier']}: {why or idle(story)}")
            continue
        api(f"actions/workflows/{PIPELINE}/dispatches", "POST", ref=default,
            inputs={"story": s["identifier"], "what": what})
        report.append(f"- {s['identifier']}: pipeline started ({what}).")
        started += 1
    summary("\n".join(report) or f"No story in {statuses['todo']} or {statuses['inProgress']}.")
    output(started=started)
    tidy()


def tidy():
    """Deletes the earlier runs of the launcher that ended well and started nothing: only those that started a
    pipeline stay in the list of runs. A failed run stays, for a human."""
    current = os.environ.get("GITHUB_RUN_ID", "")
    for r in api(f"actions/workflows/{LAUNCHER}/runs?status=success&per_page=30")["workflow_runs"]:
        jobs = [] if str(r["id"]) == current else api(f"actions/runs/{r['id']}/jobs?per_page=100")["jobs"]
        if jobs and not any(j["name"].endswith(STARTED) and j["conclusion"] == "success" for j in jobs):
            api(f"actions/runs/{r['id']}", "DELETE")
