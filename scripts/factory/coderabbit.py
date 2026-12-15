"""CodeRabbit on the final pull request of a story: the pipeline waits for its verdict (`coderabbit-wait`), and the
workflow factory-coderabbit.yml runs a round of fixes (commands `coderabbit-inputs` and `coderabbit-pr`)."""
import datetime
import json
import os
import sys
import time
from pathlib import Path

from .coderabbit_rules import (CR_BLOCKING, CR_BRANCH, CR_REST, CR_ROUNDS, DECLINED, FIXED, cr_body_findings,
                               cr_latest, thread_finding)
from .config import PLUGIN, settings
from .github import api, as_app, auto_merge, git, label, ours, output, owner, pages, run
from .text import cell, clean, one_line, prompt, table

THREADS = ("query($owner: String!, $name: String!, $pr: Int!, $endCursor: String) { "
           "repository(owner: $owner, name: $name) { pullRequest(number: $pr) { "
           "reviewThreads(first: 100, after: $endCursor) { pageInfo { hasNextPage endCursor } "
           "nodes { id isResolved isOutdated path line originalLine "
           "comments(first: 1) { nodes { author { login } body url } } "
           "replies: comments(last: 20) { nodes { body url } } } } } } }")
REPLY = ("mutation($t: ID!, $b: String!) { addPullRequestReviewThreadReply(input: "
         "{pullRequestReviewThreadId: $t, body: $b}) { comment { id } } }")
WAIT_FOR_CHECK = datetime.timedelta(minutes=15)  # without a CodeRabbit check after this, ask for a review
WAIT_FOR_VERDICT = datetime.timedelta(minutes=60)  # then the job fails: re-run it


def cr_threads(number):
    """Open threads that CodeRabbit started, with their severity."""
    name = os.environ["GH_REPO"].split("/")[1]
    out = run("gh", "api", "graphql", "--paginate", "--slurp", "-F", f"owner={owner()}", "-F", f"name={name}",
              "-F", f"pr={number}", "-f", f"query={THREADS}")
    nodes = [t for page in json.loads(out) for t in page["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]]
    return [f for f in map(thread_finding, nodes) if f]


def cr_findings(number, head):
    """Critical, Major and unreadable findings of CodeRabbit on `head`, or None when it did not review `head`.
    A review of a commit with the same files counts: CodeRabbit does not review a commit that changes nothing,
    such as a round of fixes that only declined findings."""
    review = cr_latest(pages(f"pulls/{number}/reviews?per_page=100"))
    if review and review["commit_id"] != head and tree(review["commit_id"]) != tree(head):
        review = None
    if not review:
        return None
    found = [{**t, "kind": "thread"} for t in cr_threads(number) if t["severity"] in CR_BLOCKING and not t["outdated"]]
    return found + [{**f, "id": f"review-{i}", "kind": "review", "path": "", "line": None, "url": review["html_url"]}
                    for i, f in enumerate(cr_body_findings(review["body"]), 1)]


def cr_rounds(pr):
    """The rounds of fixes of a final pull request. -> (their pull requests, whatever their state; how many were
    used). A round counts by its branch too: a push whose pull request was never opened spends it."""
    prefix = f"{CR_BRANCH}{pr['number']}-"
    prs = [p for p in pages(f"pulls?state=all&per_page=100&base={pr['head']['ref']}")
           if ours(p) and p["head"]["ref"].startswith(prefix)]
    branches = {r["ref"].removeprefix("refs/heads/") for r in api(f"git/matching-refs/heads/{prefix}")}
    return prs, len(branches | {p["head"]["ref"] for p in prs})


def tree(sha):
    return api(f"commits/{sha}")["commit"]["tree"]["sha"]


def commit_age(sha):
    date = api(f"commits/{sha}")["commit"]["committer"]["date"]
    return datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(date.replace("Z", "+00:00"))


def ask_review(number, head):
    """Ask CodeRabbit to review, once for this commit."""
    mark = f"<!-- factory: coderabbit review asked for {head} -->"
    if not any(mark in (c["body"] or "") for c in pages(f"issues/{number}/comments?per_page=100")):
        api(f"issues/{number}/comments", "POST", body=f"@coderabbitai review\n\n{mark}")


def dismiss_changes_requested(number):
    """Its verdict is in the decisions now: a review of CodeRabbit that requests changes would still block the merge."""
    for r in pages(f"pulls/{number}/reviews?per_page=100"):
        if r["user"]["login"] == CR_REST and r["state"] == "CHANGES_REQUESTED":
            api(f"pulls/{number}/reviews/{r['id']}/dismissals", "PUT", event="DISMISS",
                message="Handled by the factory: fixed, declined in its thread, or listed in the decisions.")


def cr_verdict(pr):
    """Where CodeRabbit is on an open final pull request.
    -> (line of the summary, findings left for the decisions, or None while it has no verdict on the last commit;
    True once CodeRabbit is done, so the pull request may merge). Not done with findings: a round of fixes is due."""
    n, head = pr["number"], pr["head"]["sha"]
    used = cr_rounds(pr)[1]
    checks = api(f"commits/{head}/check-runs?check_name=CodeRabbit")["check_runs"]
    if checks and checks[0]["status"] != "completed":
        return "CodeRabbit: waiting for its review.", None, False
    if not checks and commit_age(head) < WAIT_FOR_CHECK:
        return "CodeRabbit: waiting for its review.", None, False
    findings = cr_findings(n, head) if checks else None
    if findings is None:  # its check also passes when it is rate limited
        ask_review(n, head)
        return "CodeRabbit: it did not review the last commit; asked once more.", None, False
    if not findings:
        dismiss_changes_requested(n)
        return "CodeRabbit: no Critical or Major finding left.", [], True
    if used >= CR_ROUNDS:
        dismiss_changes_requested(n)
        return f"CodeRabbit: {len(findings)} finding(s) left after {CR_ROUNDS} rounds of fixes: in the decisions.", \
            findings, True
    return f"CodeRabbit: {len(findings)} finding(s): round {used + 1} of fixes.", [], False


def wait_verdict(number):
    """Waits until CodeRabbit has a verdict on the last commit of the final pull request. -> cr_verdict"""
    deadline = time.monotonic() + WAIT_FOR_VERDICT.total_seconds()
    while True:
        pr = api(f"pulls/{number}")
        if pr["state"] != "open":
            return f"#{number} is {'merged' if pr['merged_at'] else 'closed'}.", [], True
        verdict = cr_verdict(pr)
        if verdict[1] is not None:
            print(verdict[0])
            return verdict
        if time.monotonic() > deadline:
            sys.exit(f"factory.py: no verdict of CodeRabbit on #{number} after {WAIT_FOR_VERDICT}: {verdict[0]}")
        time.sleep(30)


def coderabbit_wait(number):
    """A job of the pipeline: waits for CodeRabbit. Prints the output `fix`, yes when a round of fixes is due."""
    line, _, done = wait_verdict(number)
    output(fix="" if done else "yes")  # a verdict that is not done leaves a round of fixes to run
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text(line + "\n")


def coderabbit_inputs(number, folder):
    """Inputs and prompt of a round of fixes. The checkout moves to the head of the final pull request."""
    d, pr = Path(folder).resolve(), api(f"pulls/{number}")
    config, _, _, prefix = settings()
    # Only the final pull request of a story, whoever started the workflow.
    final = (pr["base"]["ref"] == config.get("defaultBranch", "main") and pr["head"]["ref"].startswith(prefix)
             and ours(pr))
    rounds, used = cr_rounds(pr)
    running = any(p["state"] == "open" for p in rounds)
    if not final or pr["state"] != "open" or pr["draft"] or used >= CR_ROUNDS or running:
        sys.exit(f"factory.py: no round of fixes to run on #{number}")
    findings = cr_findings(number, pr["head"]["sha"])
    if not findings:
        sys.exit(f"factory.py: CodeRabbit left nothing to fix on the last commit of #{number}")
    git("checkout", "--quiet", pr["head"]["sha"])
    keys = ("id", "kind", "severity", "path", "line", "text")
    (d / "findings.json").write_text(json.dumps([{k: f[k] for k in keys} for f in findings], indent=1))
    problem = (f"## Problem\n\nCodeRabbit left findings on the final pull request of this story: "
               f"`{d}/findings.json`. A finding of kind `thread` is a comment on a line; one of kind `review` is in "
               "the body of its review. CodeRabbit is a tool: check each claim in the code at the head. Fix what is "
               "true; decline what is wrong, with the evidence.")
    (d / "prompt.md").write_text(prompt("fix", plugin=PLUGIN, problem=problem, item="finding, with its `id`"))
    output(head=pr["head"]["sha"], base=pr["head"]["ref"], branch=f"{CR_BRANCH}{number}-{used + 1}")


def reply(thread, body):
    """Answer in a review thread, as the App."""
    as_app(lambda: run("gh", "api", "graphql", "-f", f"query={REPLY}", "-f", f"t={thread}", "-f", f"b={body}"))


def coderabbit_pr(number, path):
    """After the push of a round: its pull request to the story branch, with auto-merge, then an answer in each
    thread."""
    branch, base, head = os.environ["BRANCH"], os.environ["BASE"], os.environ["HEAD"]
    result = json.loads(Path(path).read_text()) if Path(path).exists() else None
    answers = result["answers"] if result else []
    findings = {f["id"]: f for f in cr_findings(number, head) or []}  # read again: never trust ids from the session
    title = f"fix: address the CodeRabbit review of #{number} (round {branch.rsplit('-', 1)[1]})"
    rows = [f"| [{cell(f['title'])}]({f['url']}) | {f['severity']} | {a['action']} | {cell(a['reason'])} |"
            for a in answers if (f := findings.get(a["id"]))]
    body = "\n\n".join([
        f"Round of fixes of the CodeRabbit review of #{number}.",
        "## Summary", clean(result["summary"]) if result else "The session ended before it finished.",
        "## Findings", table(["Finding", "Severity", "Action", "Reason"], rows),
        "## Review", "See the check `review` and its comment.",
        "## Assumptions", "None."]) + "\n"
    found = api(f"pulls?state=open&head={owner()}:{branch}&base={base}")
    fix = found[0] if found else api("pulls", "POST", title=title, head=branch, base=base, body=body)
    label(fix["number"], "agent:claude")
    auto_merge(fix, base, title)
    output(pr=fix["number"])
    if found:  # a re-run does not answer twice
        return
    for a in answers:
        f = findings.get(a["id"])
        if f and f["kind"] == "thread":
            reason = one_line(a["reason"])
            reply(f["id"], f"{FIXED}{fix['number']}, which merges into the story branch once its checks and review "
                  f"pass: {reason}" if a["action"] == "fixed" else f"{DECLINED}{reason}")
