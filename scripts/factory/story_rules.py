"""Stories and tickets: the pure decisions. No call to GitHub or Linear here."""
import re
import unicodedata

from .linear import blockers_of, truncated
from .text import cell, clean, table

MAX_WAVES = 5  # waves of a story pipeline: the jobs of a run are fixed in advance
RUN = "Software factory · "  # run-name of a story pipeline (templates/github/workflows/factory-story.yml)
BLOCKING = "<!-- factory: blocking decision -->"  # a decision that the developer should read first
# The part of the final description that the factory writes.
FINAL = ("<!-- factory: start -->", "<!-- factory: end -->")


def slug(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40].strip("-")


def has_id(branch, identifier, prefix=""):
    return re.match(rf"{re.escape(prefix + identifier.lower())}(-|$)", branch) is not None


def area(description):
    """`**Area:** `src/billing/*`, `src/a.ts`` in the spec -> the fixed start of each path."""
    m = re.search(r"^\**Area:?\**:?(.*)$", description or "", re.M)
    return [g.split("*")[0] for g in re.findall(r"`([^`]+)`", m[1])] if m else []


def overlap(a, b):
    """Without a declared area, a ticket may touch everything."""
    return not a or not b or any(x.startswith(y) or y.startswith(x) for x in a for y in b)


def classify(t, done, statuses):
    """-> (status of a ticket, reason). `done`: identifiers merged into the story or finished in Linear."""
    pr = t["pr"]
    if t["id"] in done:
        return "done", ""
    if t["type"] == "canceled":  # its open pull request can still merge: close it first
        if pr and not pr["merged"] and not pr["closed"]:
            return "running", "canceled, but its pull request is open"
        return "ignored", "canceled"
    if "human" in t["labels"]:
        return "human", "to do by a human"
    if pr:
        if pr["closed"]:
            return "stopped", "its pull request was closed"
        if pr["stopped"]:
            return "stopped", "checks still red"
        if pr["conflict"]:
            return "stopped", "conflict with the story branch"
        return "running", "pull request open"
    if t["state"] not in (statuses["todo"], statuses["inProgress"], statuses["inReview"]):
        return "unspecified", f"still in {t['state']}"
    if t.get("failed"):  # its sessions failed in the pipeline that reads it
        return "stopped", "its sessions failed: see the jobs of this run"
    waiting = [b for b in t["blockers"] if b not in done]
    if waiting:
        return "blocked", "waits for " + ", ".join(waiting)
    return "ready", ""


def delivered(t):
    """Merged into the story, or finished in Linear (a human ticket, for example) without an open pull request."""
    pr = t["pr"]
    if pr and pr["merged"]:
        return True
    return t["type"] == "completed" and not (pr and not pr["closed"])


def refusal(issue, statuses):
    """Why a ticket must not start its session, or "": checked again by the session itself."""
    allowed = (statuses["todo"], statuses["inProgress"], statuses["inReview"])
    labels = [label["name"].lower() for label in issue["labels"]["nodes"]]
    waiting = [b for node in (issue, issue["parent"] or {}) if "inverseRelations" in node
               for b, kind in blockers_of(node).items() if kind not in ("completed", "canceled")]
    if truncated(issue):
        return "Linear returned it incompletely"
    if "human" in labels:
        return "it is for a human"
    if issue["state"]["name"] not in allowed:
        return f"it is still in {issue['state']['name']}"
    if not issue["parent"]:
        return "it is not in a story"
    if issue["parent"]["state"]["name"] not in allowed:
        return "its story is not in " + statuses["todo"]
    return "it waits for " + ", ".join(waiting) if waiting else ""


def plannable(t):
    """A ticket that a pipeline can carry: ready, or with its pull request open."""
    return t["status"] == "ready" or (t["status"] == "running" and bool(t["pr"]) and t["type"] != "canceled")


def run_of(title, story):
    """Is this GitHub Actions run, by its name, a pipeline of the story? The name may end with what it does."""
    return title == RUN + story or title.startswith(RUN + story + " · ")


def work(planned):
    """What a pipeline does, for the name of its run: build its tickets, or the final pull request only."""
    n = sum(len(w) for w in planned)
    return f"build {n} ticket{'s' if n > 1 else ''}" if n else "final pull request"


def waves(tickets):
    """The waves of a story pipeline: lists of tickets, MAX_WAVES at most. A ticket runs after the tickets it waits
    for, and never in the same wave as one of its area. Sets the status `planned` of each ticket placed."""
    out, wave_of = [[] for _ in range(MAX_WAVES)], {}
    candidates = [t for t in tickets if plannable(t) or t["status"] == "blocked"]
    placed = True
    while placed:
        placed = False
        for t in (t for t in candidates if t["id"] not in wave_of):
            if not all(b in wave_of for b in t["waiting"]):
                continue
            n = max((wave_of[b] + 1 for b in t["waiting"]), default=0)
            while n < MAX_WAVES and any(overlap(t["area"], o["area"]) for o in out[n]):
                n += 1
            if n < MAX_WAVES:
                out[n].append(t)
                wave_of[t["id"]], placed = n, True
    for n, wave in enumerate(out):
        for t in wave:
            t["status"], t["reason"] = "planned", f"wave {n + 1}"
    for t in candidates:
        if t["id"] not in wave_of and plannable(t):
            t["status"], t["reason"] = "waiting", f"after wave {MAX_WAVES}: the next pipeline"
    return [[t["id"] for t in wave] for wave in out]


def final_of(tickets):
    """Final pull request of a story: `ready`, `draft` when a ticket stopped and nothing can go on, or None."""
    found = {t["status"] for t in tickets}
    merged = any(t["status"] == "done" and t["pr"] for t in tickets)
    if not merged or found & {"running", "ready", "planned", "waiting", "human", "unspecified"}:
        return None
    return "ready" if found <= {"done", "ignored"} else "draft"


def final_state(pr):
    """While the pipeline waits for its final pull request: "merged", "wait", or why it stops waiting."""
    if pr["merged_at"]:
        return "merged"
    if pr["state"] != "open":
        return "closed without a merge"
    if pr["mergeable_state"] == "dirty":
        return (f"conflicts with {pr['base']['ref']}: resolve it on the story branch; its auto-merge merges it once "
                "its CI is green")
    if not pr["auto_merge"]:
        return f"has no auto-merge: is a check required on {pr['base']['ref']}? Merge it by hand"
    return "wait"


def final_body(story, findings, unreviewed=()):
    """The part of the final description that the factory writes.
    - findings: (pull request, finding) decided by the reviewers in the merged pull requests;
    - unreviewed: merged pull requests whose last commit has no factory review: their decisions are unknown."""
    rows = []
    for n, f in findings:
        choice = "kept" if f["status"] == "kept" else "removed, to redo in a new ticket"
        rows.append(f"| #{n} {cell(f['title'])} | {f['severity']} | {choice} | {cell(f['risk'])} "
                    f"| `{cell(f['file'])}:{f['line']}` |")
    notes = []
    if any(f["severity"] == "blocking" and f["status"] == "kept" for _, f in findings):
        notes.append("**A blocking finding was kept.**")
    if unreviewed:
        numbers = ", ".join(f"#{n}" for n in unreviewed)
        notes.append(f"**The factory did not review the last commit of {numbers}.**")
    out = [f"Closes {story['id']}", "## Decisions"]
    if notes:
        out.append(f"{BLOCKING}\n" + " ".join(notes) + " It does not stop the merge: read it first.")
    out.append(table(["Problem", "Severity", "Choice", "Risk", "Where"], rows))
    stopped = [t for t in story["tickets"] if t["status"] not in ("done", "ignored")]
    if stopped:
        out += ["## Not delivered", "\n".join(f"- {t['id']} {clean(t['title'])}: {t['reason']}" for t in stopped)]
    delivered_tickets = [f"- {t['id']} {clean(t['title'])}" + (f" (#{t['pr']['number']})" if t["pr"] else "")
                         for t in story["tickets"] if t["status"] == "done"]
    out += ["## Tickets", "\n".join(delivered_tickets), "## Assumptions", "In the pull request of each ticket."]
    return f"{FINAL[0]}\n" + "\n\n".join(out) + f"\n{FINAL[1]}\n"


def ticket_body(identifier, result):
    """Description of the pull request of a ticket."""
    rows = ["| " + " | ".join(cell(a[k]) for k in ("ambiguity", "choice", "why", "reverse")) + " |"
            for a in result["assumptions"]]
    assumptions = table(["Ambiguity", "Choice", "Why it is idiomatic (file or rule)", "How to reverse it"], rows)
    return "\n\n".join([f"Closes {identifier}", "## Summary", clean(result["summary"]), "## Tests",
                        clean(result["tests"]), "## Review", "See the check `review` and its comment.",
                        "## Assumptions", assumptions]) + "\n"
