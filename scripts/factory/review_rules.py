"""Review of a ticket pull request: the pure decisions. No call to GitHub here.

The state of a review is on its pull request: the fixes are counted from the commits (trailer Factory-Fix), the
findings are in one comment, which counts only if github-actions[bot] wrote it.
"""
import base64
import fnmatch
import json
import re
import zlib

from .github import BOT
from .text import cell, clean, one_line, table

LIMITS = {"ci": 3, "review": 2, "remove": 1}  # fixes of each kind, per pull request
STOPPED = "factory:stopped"  # label: the checks are still red after the fixes
SCREENS = ["*.tsx", "*.jsx", "*.vue", "*.svelte", "*.css", "*.scss", "*.html"]
TESTS = ["*.test.*", "*.spec.*"]
MARK = re.compile(r"<!-- factory-review state=(\S+) -->")
OPEN = ("open", "removing")  # findings that wait for a fix


def decide(conclusion, counts, reviewed_head, head, posted=True, pending=""):
    """What to do after a CI run. -> (action, fix), with action none|fix|stop|review.
    `posted`: the head has its `review` status. `pending`: the fix that its review asked for, when that review is
    saved: a run stopped before the fix runs it again, instead of waiting for a commit that never comes."""
    if conclusion in ("failure", "timed_out"):
        return ("fix", "ci") if counts["ci"] < LIMITS["ci"] else ("stop", "")
    if conclusion != "success":
        return "none", ""
    if reviewed_head == head and posted:
        return ("fix", pending) if pending else ("none", "")
    return "review", ""


def pending_fix(findings):
    """The fix that saved findings still wait for: remove, review or nothing."""
    statuses = {f["status"] for f in findings}
    return "remove" if "removing" in statuses else "review" if "open" in statuses else ""


def matches(files, globs):
    return any(fnmatch.fnmatch(f, g) for f in files for g in globs)


def in_scope(reviewer, files, screens, checklists):
    """Is one of these changed files for this reviewer? In a glob, `*` also crosses directories."""
    if reviewer == "code":
        return bool(files)
    if reviewer == "security":
        return any(not f.endswith(".md") for f in files)
    if reviewer in ("ui", "ux"):
        return matches([f for f in files if not matches([f], TESTS)], screens)
    return matches(files, checklists[reviewer])


def select(files, since_files, state, screens, checklists):
    """All reviewers concerned the first time; then those with an open finding or a new change to read."""
    names = ["code", "security", "ui", "ux", *checklists]
    waiting = {f["reviewer"] for f in state["findings"] if f["status"] in OPEN}
    if since_files is None:
        return [n for n in names if in_scope(n, files, screens, checklists)]
    return [n for n in names if n in waiting or in_scope(n, since_files, screens, checklists)]


def title_of(reviewer):
    """The name of the job of a reviewer: Code review, UI review, or `name` checklist review."""
    known = {"code": "Code", "security": "Security", "ui": "UI", "ux": "UX"}
    return f"{known[reviewer]} review" if reviewer in known else f"{reviewer} checklist review"


def settle(finding, judged, final, can_remove):
    """Status of a blocking or must-fix finding that is still there."""
    if not final:
        finding["status"] = "open"
        return
    remove = judged.get("decision") == "remove" and can_remove
    finding["status"] = "removing" if remove else "kept"
    finding["risk"] = judged.get("risk") or "not stated by the reviewer"


def merge(state, results, counts):
    """Apply the results of the reviewers to the findings. -> (findings, suggestions, unverified, fix)"""
    final = counts["review"] >= LIMITS["review"]
    can_remove = counts["remove"] < LIMITS["remove"]
    findings = [dict(f) for f in state["findings"]]
    suggestions, unverified = [], []
    for name, result in results.items():
        # Verdicts on the earlier findings.
        verdicts = {v["id"]: v for v in result["verdicts"]}
        for f in findings:
            if f["reviewer"] != name or f["status"] not in OPEN:
                continue
            v = verdicts.get(f["id"], {"verdict": "maintained"})
            if v["verdict"] == "maintained":
                settle(f, v, final, can_remove)
            elif f["status"] == "removing":
                f["status"] = "removed"
            else:
                f["status"] = v["verdict"]
        # New findings.
        number = sum(f["reviewer"] == name for f in findings)
        for new in result["findings"]:
            f = {k: new[k] for k in ("severity", "title", "file", "line", "rule", "evidence", "fix")}
            f["evidence"], f["reviewer"] = f["evidence"][:1500], name
            if f["severity"] == "suggestion":
                suggestions.append(f)
                continue
            number += 1
            f["id"] = f"{name}-{number}"
            settle(f, new, final, can_remove)
            findings.append(f)
        unverified += [f"{name}: {u}" for u in result["unverified"]]
    statuses = {f["status"] for f in findings}
    fix = "remove" if "removing" in statuses else "review" if "open" in statuses else ""
    return findings, suggestions, unverified, fix


def encode(state):
    return base64.b64encode(zlib.compress(json.dumps(state).encode(), 9)).decode()


def empty_state():
    return {"head": "", "base": "", "findings": []}


def decode(comments):
    """Comments of the pull request -> (id of ours, or None, its state)."""
    for c in reversed(comments):
        m = MARK.search(c["body"] or "")
        if m and c["user"]["login"] == BOT:
            return c["id"], json.loads(zlib.decompress(base64.b64decode(m[1])))
    return None, empty_state()


def render(state, summary, suggestions, unverified):
    """The review comment: its state, the open findings, the decisions, the suggestions."""
    out = [f"<!-- factory-review state={encode(state)} -->", f"**Factory review:** {summary}"]
    for f in (f for f in state["findings"] if f["status"] in OPEN):
        text = (f"**{f['id']} · {f['severity']}: {clean(f['title'])}**\n\n"
                f"`{clean(f['file'])}:{f['line']}` · {clean(f['rule'])}\n\n{clean(f['evidence'])}")
        out.append(text + (f"\n\n**Proposed fix:** {clean(f['fix'])}" if f["fix"] else ""))
    decided = [f for f in state["findings"] if f["status"] in ("kept", "removing", "removed")]
    if decided:
        rows = [f"| {f['id']}: {cell(f['title'])} | {f['severity']} | "
                f"{'keep' if f['status'] == 'kept' else 'remove'} | {cell(f['risk'])} |" for f in decided]
        out.append("**Decisions of the reviewers**\n\n" + table(["Finding", "Severity", "Choice", "Risk"], rows))
    for title, lines in (
        ("Suggestions", [f"- `{clean(f['file'])}:{f['line']}` {clean(f['title'])}" for f in suggestions[:30]]),
        ("Not checked", [f"- {clean(u)}" for u in unverified[:30]]),
    ):
        if lines:
            out.append(f"<details><summary>{title} ({len(lines)})</summary>\n\n" + "\n".join(lines)
                       + "\n\n</details>")
    return "\n\n".join(out)


def message(reason, answers):
    """Commit message of a fix: the reviewers read the answers there, and `plan` counts the trailer."""
    title = {"ci": "fix(ci): repair the checks", "review": "fix(review): address the findings",
             "remove": "fix(review): remove what the reviewers refused"}[reason]
    if answers is None:
        body = ["The session ended before it finished."]
    else:
        body = [one_line(answers["summary"])]
        body += [f"- {one_line(a['id'])} {a['action']}: {one_line(a['reason'])}" for a in answers["answers"]]
    return "\n\n".join([title, "\n".join(body), f"Factory-Fix: {reason}"]) + "\n"
