"""Steps of the pipelines that read or wait for GitHub: commands `pr-head` and `merge-wait`, and the wait for the
final pull request."""
import sys
import time

from .github import api, output, pages
from .review_rules import STOPPED
from .story_rules import final_state

POLL = 20  # seconds between two reads


def pr_head(number):
    """The first step of a round: the head of a pull request, whose checks run next in the same job. Prints the outputs
    head, empty when the pull request is no longer open, and base, its base branch."""
    pr = api(f"pulls/{number}")
    if pr["state"] != "open":
        print(f"#{number} is {'merged' if pr['merged_at'] else 'closed'}: no round.")
        return output(head="", base="")
    print(f"Head of #{number}: {pr['head']['sha'][:7]}")
    output(head=pr["head"]["sha"], base=pr["base"]["ref"])


STUCK = 120  # seconds: an auto-merge that has not started by then will not start


def merge_step(pr, review, green_for):
    """What `merge-wait` does next with a pull request into its story branch: ("done", text), ("fail", text),
    ("wait", "") or ("merge", ""). `green_for`: seconds since it was first seen mergeable, with its review green and
    its auto-merge on. GitHub sometimes never starts an auto-merge (seen in a project, with no event on the pull
    request): after STUCK seconds, the factory merges it itself, the way its auto-merge would."""
    number = pr["number"]
    if pr["merged_at"]:
        return "done", f"#{number} merged."
    if pr["state"] != "open":
        return "fail", f"#{number} was closed without a merge"
    if any(lb["name"] == STOPPED for lb in pr["labels"]):
        return "fail", f"#{number} stopped: its checks are still red after its fixes. A human must look."
    if pr["mergeable_state"] == "dirty":
        return "fail", (f"#{number} conflicts with the story branch: resolve it on its branch, then start the "
                        "pipeline of the story again, so that the new head gets its CI and its review")
    if not review or review["state"] != "success":
        why = review["description"] if review else "none"
        return "fail", f"the review of the head of #{number} is not green: {why}"
    if not pr["auto_merge"]:
        return "fail", f"#{number} has no auto-merge: is the check `review` required on its base?"
    if pr["mergeable_state"] == "clean" and green_for >= STUCK:
        return "merge", ""
    return "wait", ""


def merge_wait(number):
    """The last job of a pull request to the story branch: waits for its auto-merge, once its review is green, and
    merges it itself if the auto-merge does not start (merge_step)."""
    deadline = time.monotonic() + 15 * 60
    green_since = None
    while time.monotonic() < deadline:
        pr = api(f"pulls/{number}")
        review = next((s for s in pages(f"commits/{pr['head']['sha']}/statuses?per_page=100")
                       if s["context"] == "review"), None)  # the newest first
        ready = pr["mergeable_state"] == "clean" and review and review["state"] == "success"
        green_since = (green_since or time.monotonic()) if ready else None
        step, text = merge_step(pr, review, time.monotonic() - green_since if green_since else 0)
        if step == "done":
            return print(text)
        if step == "fail":
            sys.exit(f"factory.py: {text}")
        if step == "merge":
            print(f"::warning::The auto-merge of #{number} did not start in {STUCK} s: the factory merges it.")
            auto = pr["auto_merge"]
            api(f"pulls/{number}/merge", "PUT", merge_method=auto["merge_method"], sha=pr["head"]["sha"],
                commit_title=auto.get("commit_title") or f"{pr['title']} (#{number})",
                commit_message=auto.get("commit_message") or "")
            continue
        time.sleep(POLL)
    sys.exit(f"factory.py: #{number} did not merge in 15 minutes: see its checks")


def final_wait(number, minutes=20):
    """The end of a story pipeline: waits for the auto-merge of its final pull request into the default branch. A red
    check is seen only at the deadline: reading the checks would need a permission that the projects do not give."""
    deadline = time.monotonic() + minutes * 60
    while time.monotonic() < deadline:
        state = final_state(api(f"pulls/{number}"))
        if state == "merged":
            return print(f"#{number} merged.")
        if state != "wait":
            sys.exit(f"factory.py: the final pull request #{number} {state}")
        time.sleep(POLL)
    sys.exit(f"factory.py: the final pull request #{number} did not merge in {minutes} minutes: see its checks")
