"""Stories and tickets: statuses, manual start, scheduling, final pull request, report of a run."""
from datetime import datetime, timezone

from ..text import annotation
from ..report import duration, report, tokens, usage_of
from ..story_rules import (BLOCKING, FINAL, classify, delivered, final_body, final_of, final_state, has_id, job_title,
                           final_stop, reasons, refusal, run_of, sequence, slug, step_of, ticket_body, work)

NAMES = {"todo": "Todo", "inProgress": "In Progress", "inReview": "In Review"}
PULL = {"number": 1, "merged": False, "closed": False, "stopped": False, "conflict": False}


def ticket(identifier, **more):
    return {"id": identifier, "title": "t", "state": "Todo", "type": "unstarted", "labels": [], "blockers": [],
            "pr": None, "failed": False, "waiting": [], "status": "", "reason": "", **more}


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
    return sequence(list(tickets))


def cases(check):
    stop_cases(check)
    final_cases(check)
    check("slug", slug("M1-US2 : Créer un véhicule, l'éditer et le supprimer"),
          "m1-us2-creer-un-vehicule-l-editer-et-le")
    check("identifier", [has_id(b, "AB-1") for b in ("ab-1-x", "ab-1", "ab-12-x")], [True, True, False])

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

    # Order of the tickets of a run
    ready = {"status": "ready"}
    check("in order", planned(ticket("A", **ready), ticket("B", **ready)), ["A", "B"])
    check("after its blocker", planned(ticket("B", status="blocked", waiting=["A"]), ticket("A", **ready)), ["A", "B"])
    check("blocker not planned", planned(ticket("B", status="blocked", waiting=["H"])), [])
    check("chain", planned(ticket("C", status="blocked", waiting=["B"]), ticket("B", status="blocked", waiting=["A"]),
                           ticket("A", **ready)), ["A", "B", "C"])
    check("pull request open", planned(ticket("A", status="running", pr=PULL)), ["A"])
    check("canceled, pull request open", planned(ticket("A", status="running", type="canceled", pr=PULL)), [])
    many = [ticket(str(i), **ready) for i in range(7)]
    check("too many tickets", (len(planned(*many)), many[6]["status"], many[0]["reason"]),
          (6, "waiting", "ticket 1 of the run"))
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
    check("work", [work([1, 2, 3]), work([1]), work([])],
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
    t = "Story B-1 / B-2 · Login"
    check("steps", [step_of(f"{t} / {n}") for n in (
        "Implementation / Writing tests and code", "Implementation, second attempt / Opening the pull request",
        "Round 1 / Running the checks", "Round 1 / Reviews / Choosing the reviewers", "Round 2 / Reviews / Code review",
        "Round 2 / Reviews / api checklist review", "Round 1 / Fixing the red checks / Pushing the fix",
        "Merging into the story branch")] + [step_of("Story B-1 / Planning the tickets")],
          [("B-2 · Login", c, lb) for c, lb in (
              ("Implementation", "session"), ("Implementation", "retry"), ("Round 1", "checks"))] + [None] +
          [("B-2 · Login", c, lb) for c, lb in (
              ("Round 2", "Code review"), ("Round 2", "api checklist review"), ("Round 1", "fix checks"),
              ("Merge", "merged"))] + [None])

    # The report of a run
    check("usage", (usage_of([{"type": "assistant"}, {"type": "result", "total_cost_usd": 1.5, "usage": {
        "input_tokens": 10, "output_tokens": 20, "cache_creation_input_tokens": 30, "cache_read_input_tokens": 40}}]),
                    usage_of([{"type": "assistant"}])), ({"cost": 1.5, "tokens": 100}, None))
    check("duration", [duration(s) for s in (42, 600, 7500)], ["42 s", "10 min", "2 h 05 min"])
    check("tokens", [tokens(n) for n in (0, 999, 1234, 56789, 1_234_567)], ["—", "999", "1.2 k", "57 k", "1.2 M"])

    def job(name, check_run, start, end, conclusion="success", status="completed"):
        return {"name": f"{t} / {name}", "status": status, "conclusion": conclusion, "html_url": f"u{check_run}",
                "check_run_url": f"https://api/check-runs/{check_run}", "started_at": f"2026-01-01T10:{start}:00Z",
                "completed_at": end and f"2026-01-01T10:{end}:00Z"}

    jobs = [{"name": "Story B-1 / Planning the tickets", "status": "completed", "conclusion": "success",
             "html_url": "u0", "started_at": "2026-01-01T10:00:00Z", "completed_at": "2026-01-01T10:01:00Z"},
            job("Implementation / Writing tests and code", 1, "01", "11"),
            job("Implementation / Opening the pull request", 2, "11", "12", "failure"),
            job("Round 1 / Running the checks", 3, "12", "15"), job("Round 1 / Reviews / Code review", 4, "15", "20"),
            job("Round 2 / Running the checks", 5, "20", "20", "skipped"),
            job("Merging into the story branch", 6, "20", None, status="in_progress", conclusion=None)]
    story = {"id": "B-1", "title": "Login", "tickets": [
        ticket("B-2", title="Login", status="done", pr={"number": 7}),
        ticket("B-3", status="stopped", reason="its sessions failed")]}
    usage = {"1": {"cost": 2.5, "tokens": 1_500_000}, "4": {"cost": 0.5, "tokens": 20_000}}
    text = report(story, ["B-2", "B-3"], jobs, usage, datetime(2026, 1, 1, 10, 30, tzinfo=timezone.utc), "p",
                  "Final pull request: not yet.")
    kept = ("**", "| [", "| B-3 ·", "| **", "<details>")
    check("report", [line for line in text.splitlines() if line.startswith(kept) or "›" in line], [
        "**1 of 2 tickets merged** · 30 min · 2 Claude sessions · 1.5 M tokens · $3.00",
        "| [B-2 · Login](p/7) | ✅ merged | 29 min | 1 | 1.5 M | 3.00 |",
        "| B-3 · t | ⛔ stopped: its sessions failed | — | 0 | — | — |",
        "| **Story** | **1 of 2 merged** | **30 min** | **1** | **1.5 M** | **3.00** |",
        "<details><summary><b>B-2 · Login</b> · ✅ merged · 29 min · 1.5 M tokens · $3.00</summary>",
        "| [Implementation › session](u2) | ❌ | 11 min | 1.5 M | 2.50 |",
        "| [Round 1 › checks](u3) | ✅ | 3 min | — | — |",
        "| [Round 1 › Code review](u4) | ✅ | 5 min | 20 k | 0.50 |",
        "| [Merge › merged](u6) | ⏳ | 10 min | — | — |",
        "<details><summary>Every ticket of the story</summary>"])


def stop_cases(check):
    blocked = ("2026-12-16T16:13:49.27Z factory.py: the agent is blocked: two locked tests\n"
               "2026-12-16T16:13:49.28Z ##[error]Process completed with exit code 1.\n")
    failed = [("B-4 · [M1-US2-T4] Card / Implementation / Opening the pull request", blocked),
              ("B-4 · [M1-US2-T4] Card / Implementation, second attempt / Opening the pull request",
               blocked + "2026-12-16T16:13:50Z ##[error]factory.py: the agent is blocked: two locked tests\n"),
              ("B-5 · [M1-US2-T5] Delete / Implementation / Writing tests and code",
               "x ^[[36;1m../standards/scripts/factory.py ticket-inputs\nx factory.py: B-5 does not start: it waits\n"),
              ("Planning the tickets", "")]
    check("reasons: each once, with the ticket", reasons(failed),
          ["B-4: the agent is blocked: two locked tests", "B-5: B-5 does not start: it waits"])
    check("reasons: at most", reasons(failed, most=1), ["B-4: the agent is blocked: two locked tests"])
    check("reasons: cut", reasons([("B-6 · t / x", "factory.py: " + "a" * 20)], width=10), ["B-6: aaaaaaaaa…"])
    check("annotation: one command", annotation("a\n::warning::b 100%"),
          "::error title=Software factory::a%0A::warning::b 100%25")


def final_cases(check):
    why = "It is in Done, not Todo."
    check("final: story delivered, branch deleted", final_stop(why, None, False), "")
    check("final: story delivered, branch merged", final_stop(why, "story/ab-1-x", True), "")
    check("final: story in Done, branch not merged", final_stop(why, "story/ab-1-x", False),
          "factory.py: no final pull request: It is in Done, not Todo. Its branch story/ab-1-x is not merged.")
