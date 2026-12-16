"""Stories and tickets: statuses, manual start, scheduling, final pull request."""
from ..story_rules import (BLOCKING, FINAL, area, classify, delivered, final_body, final_of, final_state, has_id,
                           job_title, overlap, progress, refusal, run_of, slug, step_of, ticket_body, waves, work)

NAMES = {"todo": "Todo", "inProgress": "In Progress", "inReview": "In Review"}
PULL = {"number": 1, "merged": False, "closed": False, "stopped": False, "conflict": False}


def ticket(identifier, **more):
    return {"id": identifier, "title": "t", "state": "Todo", "type": "unstarted", "labels": [], "blockers": [],
            "area": [identifier], "pr": None, "failed": False, "waiting": [], "status": "", "reason": "", **more}


def relations(blockers):
    return {"nodes": [{"type": "blocks", "issue": {"identifier": b, "state": {"type": k}}} for b, k in blockers],
            "pageInfo": {"hasNextPage": False}}


def issue(state="Todo", story="In Progress", labels=(), blockers=(), more=False, story_blockers=()):
    """A ticket as ELIGIBLE returns it."""
    return {"state": {"name": state},
            "parent": story and {"state": {"name": story}, "inverseRelations": relations(story_blockers)},
            "labels": {"nodes": [{"name": n} for n in labels], "pageInfo": {"hasNextPage": more}},
            "inverseRelations": relations(blockers)}


def planned(*tickets):
    return [w for w in waves(list(tickets)) if w]


def cases(check):
    check("slug", slug("M1-US2 : Créer un véhicule, l'éditer et le supprimer"),
          "m1-us2-creer-un-vehicule-l-editer-et-le")
    check("identifier", [has_id(b, "AB-1") for b in ("ab-1-x", "ab-1", "ab-12-x")], [True, True, False])
    check("area", area("x\n**Area:** `src/a/*`, `src/b.ts`\ny"), ["src/a/", "src/b.ts"])
    check("overlap", (overlap(["src/a/"], ["src/b/"]), overlap(["src/"], ["src/b/"]), overlap([], ["src/b/"])),
          (False, True, True))

    # Status of a ticket
    for name, t, expected in (
        ("ready", ticket("A"), "ready"), ("done", ticket("D", state="Done", type="completed"), "done"),
        ("human ticket", ticket("A", labels=["human"]), "human"),
        ("backlog", ticket("A", state="Backlog"), "unspecified"),
        ("canceled", ticket("A", type="canceled"), "ignored"),
        ("blocked", ticket("A", blockers=["D", "B"]), "blocked"),
        ("blocker done", ticket("A", blockers=["D"]), "ready"),
        ("failed in this run", ticket("A", failed=True), "stopped"),
        ("failed, pull request open", ticket("A", failed=True, pr=PULL), "running"),
        ("open", ticket("A", pr=PULL), "running"),
        ("red", ticket("A", pr={**PULL, "stopped": True}), "stopped"),
        ("conflict", ticket("A", pr={**PULL, "conflict": True}), "stopped"),
        ("closed", ticket("A", pr={**PULL, "closed": True}), "stopped"),
        ("done in Linear, pull request open", ticket("A", state="Done", type="completed", pr=PULL), "running"),
        ("canceled, pull request open", ticket("A", type="canceled", pr=PULL), "running"),
        ("canceled, pull request closed", ticket("A", type="canceled", pr={**PULL, "closed": True}), "ignored")):
        check(name, classify(t, {"D"}, NAMES)[0], expected)

    def done(**more):
        return delivered(ticket("A", type="completed", **more))

    check("delivered", (done(), done(pr={**PULL, "merged": True}), done(pr=PULL), done(pr={**PULL, "closed": True}),
                        delivered(ticket("A", pr={**PULL, "merged": True})), delivered(ticket("A"))),
          (True, True, False, True, True, False))

    # Manual start
    check("manual start", [bool(refusal(i, NAMES)) for i in (
        issue(), issue(story="In Review"), issue(state="Backlog"), issue(story="Spec Review"), issue(story=None),
        issue(labels=["Human"]), issue(blockers=[("B-1", "started")]), issue(blockers=[("B-1", "completed")]),
        issue(more=True), issue(story_blockers=[("S-2", "started")]))],
        [False, False, True, True, True, True, True, False, True, True])

    # Waves
    ready = {"status": "ready"}
    check("parallel", planned(ticket("A", **ready), ticket("B", **ready)), [["A", "B"]])
    check("after its blocker", planned(ticket("A", **ready), ticket("B", status="blocked", waiting=["A"])),
          [["A"], ["B"]])
    check("blocker not planned", planned(ticket("B", status="blocked", waiting=["H"])), [])
    check("chain", planned(ticket("C", status="blocked", waiting=["B"]), ticket("B", status="blocked", waiting=["A"]),
                           ticket("A", **ready)), [["A"], ["B"], ["C"]])
    check("same area", planned(ticket("A", area=["src/"], **ready), ticket("B", area=["src/b"], **ready)),
          [["A"], ["B"]])
    check("no area", planned(ticket("A", area=[], **ready), ticket("B", **ready)), [["A"], ["B"]])
    check("pull request open", planned(ticket("A", status="running", pr=PULL)), [["A"]])
    check("canceled, pull request open", planned(ticket("A", status="running", type="canceled", pr=PULL)), [])
    many = [ticket(str(i), area=[], **ready) for i in range(7)]
    check("too many waves", (len(planned(*many)), many[6]["status"]), (5, "waiting"))
    check("planned waits for the final", final_of([ticket("D", status="done", pr=PULL), ticket("A", status="planned")]),
          None)

    # Final pull request
    def final(*found):
        return final_of([ticket("D", status="done", pr=PULL)] + [ticket("X", status=f) for f in found])

    check("final", (final(), final("ignored"), final("stopped", "blocked"), final("running", "stopped"),
                    final("human", "blocked")),
          ("ready", "ready", "draft", None, None))
    check("final, nothing merged", final_of([ticket("X", status="stopped")]), None)

    def state(**more):
        pr = {"merged_at": None, "state": "open", "mergeable_state": "blocked", "base": {"ref": "main"},
              "auto_merge": {"merge_method": "squash"}, **more}
        return final_state(pr).split(":")[0]

    check("final state", (state(), state(merged_at="2026-12-16T00:00:00Z", state="closed"), state(state="closed"),
                          state(mergeable_state="dirty"), state(auto_merge=None)),
          ("wait", "merged", "closed without a merge", "conflicts with main", "has no auto-merge"))
    story = {"id": "S-1", "tickets": [ticket("D", status="done", pr=PULL), ticket("X", status="stopped", reason="why")]}
    kept = {"title": "t", "severity": "blocking", "status": "kept", "risk": "r", "file": "a", "line": 1}
    body = final_body(story, [(1, kept)])
    removed = final_body(story, [(1, {**kept, "status": "removed"})])
    check("final body", (BLOCKING in body, "- X t: why" in body, BLOCKING in removed), (True, True, False))
    check("final body, marked", (body.startswith(FINAL[0] + "\n"), body.endswith(FINAL[1] + "\n")), (True, True))
    unreviewed = final_body(story, [], [1])
    check("final body, unreviewed", BLOCKING in unreviewed and "commit of #1." in unreviewed, True)
    check("work", [work([[1, 2], [3]]), work([[1], []]), work([])],
          ["build 3 tickets", "build 1 ticket", "final pull request"])
    check("run of a story", [run_of(t, "B-20") for t in (
        "Software factory · B-20", "Software factory · B-20 · build 2 tickets", "Software factory · B-208",
        "Software factory · B-208 · final pull request", "Software factory · launcher · B-20 Done")],
          [True, True, False, False, False])
    body = ticket_body("A-1", {"summary": "s", "tests": "t", "assumptions": []})
    check("ticket body", "\n## Assumptions\n\nNone.\n" in body, True)

    # Names of the jobs, and the table of a run
    check("job title", (job_title({"id": "B-2", "title": "Add  the login form"}),
                        len(job_title({"id": "B-2", "title": "x" * 80}))), ("B-2 · Add the login form", 56))
    t = "Story B-1 / B-2 · Login (wave 1)"
    check("steps", [step_of(f"{t} / {n}") for n in (
        "Implementation / Writing tests and code", "Implementation, second attempt / Opening the pull request",
        "Round 1 / Running the checks", "Round 1 / Reviews / Choosing the reviewers", "Round 2 / Reviews / Code review",
        "Round 2 / Reviews / api checklist review", "Round 1 / Fixing the red checks / Pushing the fix",
        "Merging into the story branch")] + [step_of("Story B-1 / Planning the tickets")],
          [("B-2 · Login (wave 1)", c, lb) for c, lb in (
              ("Implementation", "session"), ("Implementation", "retry"), ("Round 1", "checks"))] + [None] +
          [("B-2 · Login (wave 1)", c, lb) for c, lb in (
              ("Round 2", "Code"), ("Round 2", "api checklist"), ("Round 1", "fix checks"),
              ("Merge", "merged"))] + [None])

    def job(name, conclusion="success", status="completed"):
        return {"name": f"{t} / {name}", "status": status, "conclusion": conclusion, "html_url": "u"}

    table = progress([job("Merging into the story branch", status="in_progress", conclusion=None),
                      job("Implementation / Writing tests and code"), job("Implementation / Opening the pull request",
                                                                          "failure"),
                      job("Round 2 / Running the checks"), job("Round 3 / Running the checks", "skipped"),
                      job("Round 1 / Running the checks")])
    check("progress", table.splitlines()[-3:], [
        "| Ticket | Implementation | Round 1 | Round 2 | Merge |", "| --- | --- | --- | --- | --- |",
        "| B-2 · Login (wave 1) | [❌ session](u) | [✅ checks](u) | [✅ checks](u) | [⏳ merged](u) |"])
    check("progress, no ticket", progress([{"name": "Story B-1 / Planning the tickets", "status": "completed",
                                            "conclusion": "success", "html_url": "u"}]), "")
    plan = [[{"id": "B-2", "job": "B-2 · Login"}], [{"id": "B-3", "job": "B-3 · Logout"}]]
    check("progress, planned", progress([job("Round 1 / Running the checks")], plan).splitlines()[-2:], [
        "| B-2 · Login (wave 1) | [✅ checks](u) |", "| B-3 · Logout (wave 2) | waiting |"])
    check("progress, nothing started", progress([], plan).splitlines()[-1], "| B-3 · Logout (wave 2) | waiting |")

