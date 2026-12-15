"""Stories and tickets: the pure decisions. No call to GitHub or Linear here."""
import re
import unicodedata

from .coderabbit_rules import CR_ROUNDS
from .linear import blockers_of, truncated
from .text import cell, clean, table

ATTEMPTS = 2  # failed sessions before a ticket stops
BLOCKING = "<!-- factory: blocking decision -->"  # a decision that the developer should read first
# The part of the final description that the factory writes.
FINAL = ("<!-- factory: start -->", "<!-- factory: end -->")
CODERABBIT_ROW = "| CodeRabbit: "  # start of a CodeRabbit row in the final description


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
    if t["active"]:
        return "running", "session in progress"
    if t["failures"] >= ATTEMPTS:  # a failed session starts the factory, which tries again at once
        return "stopped", f"{ATTEMPTS} sessions failed"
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
    """Why a ticket started by hand must not run, or "". Only the limit of failed sessions does not apply."""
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


def schedule(stories, limit):
    """Ready tickets to start now. A ticket shares the limit until its merge, and its area in its story."""
    free = limit - sum(t["status"] == "running" for s in stories for t in s["tickets"])
    chosen = []
    for s in stories:
        busy = [t for t in s["tickets"] if t["status"] == "running"]
        for t in (t for t in s["tickets"] if t["status"] == "ready"):
            rival = next((b for b in busy if overlap(t["area"], b["area"])), None)
            if rival or free <= 0:
                t["status"] = "waiting"
                t["reason"] = f"same area as {rival['id']}" if rival else "limit of parallel tickets"
                continue
            free -= 1
            busy.append(t)
            chosen.append(t)
    return chosen


def final_of(tickets):
    """Final pull request of a story: `ready`, `draft` when a ticket stopped and nothing can go on, or None."""
    found = {t["status"] for t in tickets}
    merged = any(t["status"] == "done" and t["pr"] for t in tickets)
    if not merged or found & {"running", "ready", "waiting", "human", "unspecified"}:
        return None
    return "ready" if found <= {"done", "ignored"} else "draft"


def final_body(story, findings, unreviewed=(), coderabbit=(), carried=()):
    """The part of the final description that the factory writes.
    - findings: (pull request, finding) decided by the reviewers in the merged pull requests;
    - unreviewed: merged pull requests whose last commit has no factory review: their decisions are unknown;
    - coderabbit: its Critical, Major or unreadable findings left after its rounds of fixes;
    - carried: its rows already published, kept while it has no verdict on the last commit."""
    rows = []
    for n, f in findings:
        choice = "kept" if f["status"] == "kept" else "removed, to redo in a new ticket"
        rows.append(f"| #{n} {cell(f['title'])} | {f['severity']} | {choice} | {cell(f['risk'])} "
                    f"| `{cell(f['file'])}:{f['line']}` |")
    for f in coderabbit:
        where = cell(f["path"] or "review") + (f":{f['line']}" if f["line"] else "")
        answer = f.get("answer")
        choice = (f"[{answer} by the agent]({f['answer_url']})" if answer else "not handled") + \
            f", after {CR_ROUNDS} rounds of fixes"
        rows.append(f"{CODERABBIT_ROW}[{cell(f['title'])}]({f['url']}) | {f['severity']} "
                    f"| {choice} | not judged by a reviewer | `{where}` |")
    rows += list(carried)
    notes = []
    if any(f["severity"] == "blocking" and f["status"] == "kept" for _, f in findings):
        notes.append("**A blocking finding was kept.**")
    if unreviewed:
        numbers = ", ".join(f"#{n}" for n in unreviewed)
        notes.append(f"**The factory did not review the last commit of {numbers}.**")
    if any(not f.get("answer") for f in coderabbit):
        notes.append("**CodeRabbit findings were not handled.**")
    elif coderabbit:
        notes.append("**CodeRabbit findings are left, each answered by the agent.**")
    elif carried:
        notes.append("**CodeRabbit findings are left.**")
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
