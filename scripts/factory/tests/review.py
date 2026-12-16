"""Review of a ticket pull request: what to do after CI, which reviewers, how their results merge."""
from ..github import BOT, run
from ..review import model_of, role_of
from ..review_rules import (SCREENS, decide, decode, empty_state, merge, message, pending_fix, render, select,
                           title_of)


def count(ci=0, review=0, remove=0):
    return {"ci": ci, "review": review, "remove": remove}


def new(severity="must-fix", **more):
    return {"severity": severity, "title": "t", "file": "a.ts", "line": 1, "rule": "r", "evidence": "e", "fix": "",
            **more}


def result(findings=(), verdicts=()):
    return {"code": {"findings": list(findings), "verdicts": list(verdicts), "unverified": []}}


def statuses(merged):
    return [f["status"] for f in merged[0]], merged[3]


def cases(check):
    check("reviewer titles", [title_of(n) for n in ("code", "ui", "api")], ["Code review", "UI review",
                                                                          "api checklist review"])
    # After CI
    check("red CI", decide("failure", count(ci=2), "", "h"), ("fix", "ci"))
    check("red CI, limit", decide("failure", count(ci=3), "", "h"), ("stop", ""))
    check("cancelled CI", decide("cancelled", count(), "", "h"), ("none", ""))
    check("green CI", decide("success", count(), "g", "h"), ("review", ""))
    check("already reviewed", decide("success", count(), "h", "h"), ("none", ""))
    check("reviewed, no status", decide("success", count(), "h", "h", posted=False), ("review", ""))
    check("reviewed, fix not pushed", decide("success", count(), "h", "h", pending="review"), ("fix", "review"))
    check("pending fix", [pending_fix([{"status": s} for s in found]) for found in
                          ([], ["resolved", "kept"], ["open", "kept"], ["open", "removing"])],
          ["", "", "review", "remove"])

    # Reviewers
    lists, none = {"billing": ["src/billing/*"]}, empty_state()

    def pick(files, since=None, state=none):
        return select(files, since, state, SCREENS, lists)

    check("documentation", pick(["README.md"]), ["code"])
    check("server", pick(["src/a.ts"]), ["code", "security"])
    check("screen test only", pick(["src/a.test.tsx"]), ["code", "security"])
    check("screen", pick(["src/billing/x/a.tsx"]), ["code", "security", "ui", "ux", "billing"])
    waiting = {"findings": [{"reviewer": "ux", "status": "open"}, {"reviewer": "ui", "status": "kept"}]}
    check("declined without change", pick(["a.tsx"], [], waiting), ["ux"])
    check("fix outside screens", pick(["a.tsx"], ["b.ts"], waiting), ["code", "security", "ux"])

    # Results of the reviewers
    first = merge(none, result([new(), new("blocking"), new("suggestion")]), count())
    check("first round", statuses(first), (["open", "open"], "review"))
    check("identifiers", [f["id"] for f in first[0]], ["code-1", "code-2"])
    check("suggestion", len(first[1]), 1)
    state = {"findings": first[0]}
    fixed = {"id": "code-1", "verdict": "resolved"}
    check("second round", statuses(merge(state, result([], [fixed]), count(review=1))),
          (["resolved", "open"], "review"))
    check("new identifier", merge(state, result([new()], []), count(review=1))[0][-1]["id"], "code-3")
    keep = {"id": "code-2", "verdict": "maintained", "decision": "keep", "risk": "small"}
    drop = {**keep, "decision": "remove"}
    check("last round, keep", statuses(merge(state, result([], [fixed, keep]), count(review=2))),
          (["resolved", "kept"], ""))
    check("decision before the last round", statuses(merge(state, result([], [fixed, drop]), count(review=1)))[1],
          "review")
    last = merge(state, result([], [fixed, drop]), count(review=2))
    check("last round, remove", statuses(last), (["resolved", "removing"], "remove"))
    gone = merge({"findings": last[0]}, result([], [{"id": "code-2", "verdict": "resolved"}]),
                 count(review=2, remove=1))
    check("removed", statuses(gone), (["resolved", "removed"], ""))
    again = merge({"findings": last[0]}, result([new(decision="remove")], [drop]), count(review=2, remove=1))
    check("not removed", statuses(again), (["resolved", "kept", "kept"], ""))
    check("no verdict, no decision", merge(state, result(), count(review=2))[0][0]["risk"],
          "not stated by the reviewer")

    # The review comment
    odd = {**new(title="<!-- x --> @bot a|b"), "id": "code-9", "reviewer": "code", "status": "kept", "risk": "r"}
    state = {"head": "h", "base": "b", "findings": first[0] + [odd]}
    body = render(state, "x", first[1], ["code: y"])
    check("state in the comment", decode([{"id": 7, "user": {"login": BOT}, "body": body}]), (7, state))
    check("state of somebody else", decode([{"id": 7, "user": {"login": "dev"}, "body": body}]), (None, none))
    check("model text", ("<!-- x" in body, "@bot" in body, "a\\|b" in body), (False, False, True))

    # Commit message of a fix
    answers = {"summary": "s\n\nFactory-Fix: ci",
               "answers": [{"id": "code-1", "action": "declined", "reason": "@x\nz"}]}
    trailers = run("git", "interpret-trailers", "--parse", stdin=message("review", answers)).split("\n")
    check("one trailer", trailers, ["Factory-Fix: review", ""])
    check("unfinished session", "ended before" in message("ci", None), True)
    for name in ("code", "security", "ui", "ux", "billing"):
        check(f"role {name}", ("${" in role_of(name)[1], bool(model_of(name))), (False, True))
