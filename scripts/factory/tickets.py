"""The session of one ticket, in the workflow factory-ticket.yml: commands `ticket-inputs` and `ticket-pr`."""
import json
import os
import subprocess
import sys
from pathlib import Path

from .config import PLUGIN, settings
from .github import api, auto_merge, git, label, output, owner, pages
from .linear import ELIGIBLE, fetch_issue, linear, ticket_text
from .stories import find_branch, pull_of
from .story_rules import refusal, slug, ticket_body
from .text import clean, prompt


def ticket_inputs(identifier, folder):
    """Checks that the ticket may start, checks out its branch, and writes its prompt."""
    _, team, statuses, prefix = settings()
    d, identifier = Path(folder).resolve(), identifier.upper()
    issue = fetch_issue(identifier, team)
    # Again here: the story or a blocker may have changed since the plan, or a ticket it waits for failed.
    why = refusal(linear(ELIGIBLE, id=identifier)["issue"], statuses)
    if why:
        sys.exit(f"factory.py: {identifier} does not start: {why}")
    base = find_branch(prefix, issue["parent"]["identifier"])
    if not base:
        sys.exit("factory.py: the story has no branch yet: the job Plan of the pipeline creates it")
    existing = pull_of(identifier, pages(f"pulls?state=all&per_page=100&base={base}"))
    if existing and existing["merged"]:
        sys.exit(f"factory.py: {identifier} is already merged, in #{existing['number']}")
    if existing and not existing["closed"]:  # a pipeline started again: its rounds go on from the pull request
        print(f"{identifier} already has the pull request #{existing['number']}: no session.")
        return output(pr=existing["number"], start="")
    branch = find_branch("", identifier) or f"{identifier.lower()}-{slug(issue['title'])}"
    remote = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"origin/{branch}"],
                            capture_output=True).returncode == 0
    git("checkout", "--quiet", "-B", branch, f"origin/{branch if remote else base}")
    # The setup action runs from this checkout, before the session: an earlier session must not have changed it.
    if git("diff", "--name-only", f"origin/{base}...HEAD", "--", ".github/actions", ".github/workflows").strip():
        sys.exit(f"factory.py: the branch {branch} changes .github/actions or .github/workflows: a human must look")
    (d / "ticket.md").write_text(ticket_text(issue))
    (d / "prompt.md").write_text(prompt("ticket", d=d, base=f"origin/{base}", standards=PLUGIN / "standards"))
    output(branch=branch, base=base, start=git("rev-parse", "HEAD").strip())


def ticket_pr(identifier, path):
    """Opens the pull request of a ticket, with auto-merge."""
    identifier, branch, base = identifier.upper(), os.environ["BRANCH"], os.environ["BASE"]
    result = json.loads(Path(path).read_text())
    if result["blocked"].strip():
        sys.exit(f"factory.py: the agent is blocked: {clean(result['blocked'])}")
    title = " ".join(result["title"].split())
    title = title if identifier in title else f"{title} ({identifier})"
    why = refusal(linear(ELIGIBLE, id=identifier)["issue"], settings()[2])  # Linear may have changed meanwhile
    if why:
        sys.exit(f"factory.py: the pull request of {identifier} is not opened: {why}. The work stays on {branch}.")
    # A run that stopped after opening it: finish its setup.
    found = api(f"pulls?state=open&head={owner()}:{branch}&base={base}")
    pr = found[0] if found else api("pulls", "POST", title=title, head=branch, base=base,
                                    body=ticket_body(identifier, result))
    label(pr["number"], "agent:claude")
    output(pr=pr["number"])
    # A new pull request on a commit that another one already had reviewed, for another story: review it first.
    sha = pr["head"]["sha"]
    if not found and any(s["context"] == "review" for s in pages(f"commits/{sha}/statuses?per_page=100")):
        return print(f"::warning::{sha[:7]} already has a `review` status: no auto-merge of #{pr['number']}.")
    auto_merge(pr, base, title)
