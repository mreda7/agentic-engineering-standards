"""The wait for the merge of a pull request into its story branch."""
from ..pipeline import STUCK, merge_step
from ..review_rules import STOPPED


def cases(check):
    def pr(**changes):
        return {"number": 7, "title": "Login", "merged_at": None, "state": "open", "labels": [],
                "mergeable_state": "clean", "auto_merge": {"merge_method": "squash"}, **changes}

    green = {"state": "success", "description": "ok"}
    check("merge-wait, merged", merge_step(pr(merged_at="2026-01-01T10:00:00Z"), green, 0), ("done", "#7 merged."))
    check("merge-wait, auto-merge on its way", merge_step(pr(), green, STUCK - 1), ("wait", ""))
    check("merge-wait, auto-merge that never starts", merge_step(pr(), green, STUCK), ("merge", ""))
    check("merge-wait, not clean yet", merge_step(pr(mergeable_state="blocked"), green, STUCK), ("wait", ""))
    check("merge-wait, review red", merge_step(pr(), {"state": "failure", "description": "2 findings"}, STUCK)[0],
          "fail")
    check("merge-wait, no auto-merge", merge_step(pr(auto_merge=None), green, STUCK)[0], "fail")
    check("merge-wait, stopped", merge_step(pr(labels=[{"name": STOPPED}]), green, STUCK)[0], "fail")
    check("merge-wait, conflict", merge_step(pr(mergeable_state="dirty"), green, STUCK)[0], "fail")
