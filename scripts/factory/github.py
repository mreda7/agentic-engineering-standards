"""GitHub and git, through the `gh` and `git` commands. GH_REPO names the repository."""
import json
import os
import subprocess
import sys

from .text import annotation

BOT = "github-actions[bot]"  # the account that writes the review comments


def run(*cmd, stdin=None):
    p = subprocess.run(cmd, input=stdin, capture_output=True, text=True)
    if p.returncode:
        sys.exit(f"factory.py: {' '.join(cmd[:4])} failed: {p.stderr.strip()[:500]}")
    return p.stdout


def git(*args):
    return run("git", "-c", "core.quotePath=false", *args)


def show(ref, path):
    """A file at a commit, or None."""
    p = subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, text=True)
    return p.stdout if p.returncode == 0 else None


def repo():
    return os.environ["GH_REPO"]


def owner():
    return repo().split("/")[0]


def ours(pr):
    """Is the branch of this pull request in our repository? A fork can use the same branch name."""
    return (pr["head"]["repo"] or {}).get("full_name") == repo()


def as_app(action):
    """Run it as the GitHub App, if there is its token: what GITHUB_TOKEN does starts no workflow."""
    if not os.environ.get("APP_TOKEN"):
        return action()
    os.environ["GH_TOKEN"], token = os.environ["APP_TOKEN"], os.environ["GH_TOKEN"]
    try:
        return action()
    finally:
        os.environ["GH_TOKEN"] = token


def api(path, method="GET", **fields):
    """A call to the REST API of the repository. Writes go as the App: what GITHUB_TOKEN does starts no workflow,
    such as the CI of a pull request it opens."""
    if method == "GET":
        return call(path, method, fields)
    return as_app(lambda: call(path, method, fields))


def call(path, method, fields):
    args = ["gh", "api", "-X", method, f"repos/{repo()}/{path}"]
    out = run(*args, "--input", "-", stdin=json.dumps(fields)) if fields else run(*args)
    return json.loads(out) if out.strip() else None


def pages(path):
    """Every item of a paginated list."""
    out = run("gh", "api", "--paginate", "--slurp", f"repos/{repo()}/{path}")
    return [item for page in json.loads(out) for item in page]


def stopped(message):
    """Why a command stopped, where a human sees it without opening the logs: an annotation and the job summary."""
    print(annotation(message), flush=True)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(f"**Stopped.** {message}\n")


def failed_logs(run_id):
    """[(job name, log)] of the failed jobs of a run. A log that GitHub no longer serves is empty."""
    out = run("gh", "api", "--paginate", "--slurp",
              f"repos/{repo()}/actions/runs/{run_id}/jobs?filter=latest&per_page=100")
    jobs = [j for page in json.loads(out) for j in page["jobs"] if j["conclusion"] == "failure"]
    return [(j["name"], log_of(j["id"])) for j in jobs]


def log_of(job_id):
    """The log of a job, or "". It holds terminal colors: a recent gh prints them only with --allow-escape-sequences,
    which an older one does not know."""
    for flag in (["--allow-escape-sequences"], []):
        p = subprocess.run(["gh", "api", *flag, f"repos/{repo()}/actions/jobs/{job_id}/logs"],
                           capture_output=True, text=True)
        if p.returncode == 0:
            return p.stdout
    return ""


def output(**values):
    """Outputs of the GitHub Actions step."""
    with open(os.environ.get("GITHUB_OUTPUT", "/dev/stdout"), "a") as f:
        for k, v in values.items():
            f.write(f"{k}={v}\n")


def label(number, name):
    api(f"issues/{number}/labels", "POST", labels=[name])


def auto_merge(pr, base, title, needs="review", method="squash"):
    """Auto-merge, only when `base` requires the check `needs` (any check when None): otherwise it would not wait
    for the reviewers, or for the CI. `method`: squash, or merge to keep the history of the branch."""
    rules = api(f"rules/branches/{base.replace('/', '%2F')}")
    required = [c["context"] for r in rules if r["type"] == "required_status_checks"
                for c in r["parameters"]["required_status_checks"]]
    if needs not in required if needs else not required:
        name = f"The check `{needs}` is not" if needs else "No check is"
        print(f"::warning::{name} required on {base}: no auto-merge of #{pr['number']}.")
        return False
    subject = f"{title} (#{pr['number']})"
    as_app(lambda: run("gh", "pr", "merge", str(pr["number"]), "-R", repo(),
                       "--auto", f"--{method}", "--subject", subject, "--body", ""))
    return True
