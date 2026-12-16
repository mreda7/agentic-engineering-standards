"""Stories and tickets: the pure decisions. No call to GitHub or Linear here."""
import re
import unicodedata

from .linear import blockers_of, truncated
from .text import cell, clean, table

MAX_TICKETS = 6  # tickets of a story pipeline, one after the other: the jobs of a run are fixed in advance
RUN = "Software factory · "  # run-name of a story pipeline (templates/github/workflows/factory-story.yml)
BLOCKING = "<!-- factory: blocking decision -->"  # a decision that the developer should read first
# The part of the final description that the factory writes.
FINAL = ("<!-- factory: start -->", "<!-- factory: end -->")


def slug(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40].strip("-")


def has_id(branch, identifier, prefix=""):
    return re.match(rf"{re.escape(prefix + identifier.lower())}(-|$)", branch) is not None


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


def reasons(failed, most=3, width=500):
    """[(job name, log)] of a failed run -> why it stopped: the `factory.py:` messages, each once, with the ticket."""
    found = []
    for name, log in failed:
        who = name.split(" / ")[0].split(" · ")[0]
        for line in log.splitlines():
            m = re.search(r"factory\.py: (.+)", line)
            text = m and " ".join(m.group(1).split())
            if text and (who, text) not in found:
                found.append((who, text))
    return [f"{who}: {text if len(text) <= width else text[:width - 1] + '…'}" for who, text in found[:most]]


def final_stop(why, branch, merged):
    """The job Final pull request found no story to finish (`why`): -> why it must fail, or "" when the story is
    delivered (its branch deleted after its merge, or merged)."""
    if not branch or merged:
        return ""
    return f"factory.py: no final pull request: {why} Its branch {branch} is not merged."


def run_of(title, story):
    """Is this GitHub Actions run, by its name, a pipeline of the story? The name may end with what it does."""
    return title == RUN + story or title.startswith(RUN + story + " · ")


def work(planned):
    """What a pipeline does, for the name of its run: build its tickets, or the final pull request only."""
    n = len(planned)
    return f"build {n} ticket{'s' if n > 1 else ''}" if n else "final pull request"


def sequence(tickets):
    """The tickets of a story pipeline, one after the other, MAX_TICKETS at most: each after the tickets it waits
    for. Sets the status `planned` of each ticket placed."""
    candidates, out = [t for t in tickets if plannable(t) or t["status"] == "blocked"], []
    while len(out) < MAX_TICKETS:
        placed = {t["id"] for t in out}
        ready = next((t for t in candidates if t["id"] not in placed and all(b in placed for b in t["waiting"])), None)
        if not ready:
            break
        out.append(ready)
    for n, t in enumerate(out):
        t["status"], t["reason"] = "planned", f"ticket {n + 1} of the run"
    placed = {t["id"] for t in out}
    for t in candidates:
        if t["id"] not in placed and plannable(t):
            t["status"], t["reason"] = "waiting", f"after ticket {MAX_TICKETS}: the next pipeline"
    return [t["id"] for t in out]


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


def job_title(ticket):
    """The name of the job of a ticket in the graph of a run: its identifier and its title, short."""
    title = " ".join(ticket["title"].split())
    return f"{ticket['id']} · " + (title if len(title) <= 50 else title[:49].rstrip() + "…")


# The jobs of a run, in the report of its summary (report.py). The names are those of .github/workflows/factory*.yml.
TICKET_JOB = re.compile(r"^[A-Z][A-Z0-9]*-\d+ · ")
UPDATE_JOB = "Updating from main"  # the job of templates/github/workflows/factory-story.yml that calls factory-update
UPDATE_FIRST = UPDATE_JOB + ", first"  # its call before the first ticket (when: start)
STEP_LABELS = {"Running the checks": "checks", "Fixing the red checks": "fix checks",
               "Fixing the review findings": "fix findings", "Removing the refused code": "removal",
               "Choosing the reviewers": None, "Review verdict": "verdict"}
ICONS = ("✅", "⏳", "⛔", "❌")  # from the best to the worst


def icon(job):
    if job["status"] != "completed":
        return "⏳"
    return {"success": "✅", "skipped": None, "cancelled": "⛔"}.get(job["conclusion"], "❌")


def step_of(name):
    """A job of a run, by its name "… / BON-2 · title / Round 1 / Reviews / Code review" -> (ticket, column,
    label), or None for a job of no ticket or one left out."""
    parts = name.split(" / ")
    i = next((i for i, p in enumerate(parts) if TICKET_JOB.match(p) or p.startswith(UPDATE_JOB)), None)
    rest = parts[i + 1:] if i is not None else []
    if not rest:
        return None
    if rest[0].startswith("Implementation"):
        return parts[i], "Implementation", "retry" if rest[0] != "Implementation" else "session"
    if rest[0] in ("Merging the default branch", "Opening the pull request"):  # the update from main
        return parts[i], "Implementation", "merge" if rest[0].startswith("Merging") else "pull request"
    if rest[0].startswith("Round ") and len(rest) > 1:
        label = rest[2] if rest[1] == "Reviews" and len(rest) > 2 else rest[1]
        label = STEP_LABELS.get(label, label)
        return (parts[i], rest[0], label) if label else None
    if rest[0].startswith("Merging"):
        return parts[i], "Merge", "merged"
    return None

