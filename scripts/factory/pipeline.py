"""Steps of the pipelines that wait for GitHub: commands `ci-wait` and `merge-wait`, and the wait for the final
pull request."""
import os
import sys
import time

from .github import api, output, pages
from .review_rules import STOPPED
from .story_rules import final_state

POLL = 20  # seconds between two reads


def ci_wait(number):
    """Waits for the CI of the head of a pull request (its workflow is named in CI). A newer head replaces it.
    Prints the outputs head, conclusion and run, all empty when the pull request is no longer open."""
    name, deadline, seen = os.environ["CI"], time.monotonic() + 120 * 60, time.monotonic()
    while time.monotonic() < deadline:
        pr = api(f"pulls/{number}")
        if pr["state"] != "open":
            print(f"#{number} is {'merged' if pr['merged_at'] else 'closed'}: no round.")
            return output(head="", conclusion="", run="")
        head = pr["head"]["sha"]
        runs = [r for r in api(f"actions/runs?head_sha={head}&event=pull_request&per_page=50")["workflow_runs"]
                if r["name"] == name]
        last = max(runs, key=lambda r: r["id"], default=None)
        if last and last["status"] == "completed" and api(f"pulls/{number}")["head"]["sha"] == head:
            print(f"CI of {head[:7]}: {last['conclusion']} ({last['html_url']})")
            return output(head=head, conclusion=last["conclusion"], run=last["id"])
        if last:
            seen = time.monotonic()
        elif time.monotonic() - seen > 15 * 60:
            sys.exit(f"factory.py: no run of the workflow {name} for {head[:7]} in 15 minutes: is it the name of the "
                     "CI, and does it run on pull requests?")
        time.sleep(POLL)
    sys.exit("factory.py: the CI did not end in 2 hours")


def merge_wait(number):
    """The last job of a pull request to the story branch: waits for its auto-merge, once its review is green."""
    deadline = time.monotonic() + 15 * 60
    while time.monotonic() < deadline:
        pr = api(f"pulls/{number}")
        if pr["merged_at"]:
            return print(f"#{number} merged.")
        if pr["state"] != "open":
            sys.exit(f"factory.py: #{number} was closed without a merge")
        if any(lb["name"] == STOPPED for lb in pr["labels"]):
            sys.exit(f"factory.py: #{number} stopped: its checks are still red after its fixes. A human must look.")
        if pr["mergeable_state"] == "dirty":
            sys.exit(f"factory.py: #{number} conflicts with the story branch: resolve it on its branch, then start "
                     "the pipeline of the story again, so that the new head gets its CI and its review")
        review = next((s for s in pages(f"commits/{pr['head']['sha']}/statuses?per_page=100")
                       if s["context"] == "review"), None)  # the newest first
        if not review or review["state"] != "success":
            sys.exit(f"factory.py: the review of the head of #{number} is not green: "
                     f"{review['description'] if review else 'none'}")
        if not pr["auto_merge"]:
            sys.exit(f"factory.py: #{number} has no auto-merge: is the check `review` required on its base?")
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
