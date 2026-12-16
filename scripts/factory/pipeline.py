"""Steps of the pipelines that read or wait for GitHub: commands `pr-head` and `merge-wait`, and the wait for the
final pull request."""
import sys
import time

from .github import api, output, pages
from .review_rules import STOPPED
from .story_rules import final_state

POLL = 20  # seconds between two reads


def pr_head(number):
    """The first step of a round: the head of a pull request, whose checks run next in the same job. Prints the output
    head, empty when the pull request is no longer open."""
    pr = api(f"pulls/{number}")
    if pr["state"] != "open":
        print(f"#{number} is {'merged' if pr['merged_at'] else 'closed'}: no round.")
        return output(head="")
    print(f"Head of #{number}: {pr['head']['sha'][:7]}")
    output(head=pr["head"]["sha"])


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
