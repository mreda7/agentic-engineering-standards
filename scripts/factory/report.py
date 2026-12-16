"""The report of a story run, in the summary of its last job: time, tokens and cost of the story and of each ticket.
Pure: the jobs come from the GitHub API, the usage from the Claude sessions of the run (usage_of)."""
from datetime import datetime

from .story_rules import ICONS, UPDATE_FIRST, UPDATE_JOB, icon, step_of
from .text import cell, table

RESULTS = {"done": "✅ merged", "stopped": "⛔ stopped", "running": "⏳ not merged"}


def usage_of(messages):
    """The usage of a Claude session, from the messages of its execution file (claude-code-action): the last
    `result` message, or None."""
    result = next((m for m in reversed(messages) if isinstance(m, dict) and m.get("type") == "result"), None)
    if not result:
        return None
    usage = result.get("usage") or {}
    tokens = sum(usage.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                             "cache_read_input_tokens"))
    return {"cost": result.get("total_cost_usd") or 0, "tokens": tokens}


def when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")) if text else None


def duration(seconds):
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{seconds // 60} min"
    return f"{seconds // 3600} h {seconds % 3600 // 60:02d} min"


def tokens(n):
    if not n:
        return "—"
    if n < 1000:
        return str(n)
    if n < 1_000_000:
        return f"{n / 1000:.0f} k" if n >= 10_000 else f"{n / 1000:.1f} k"
    return f"{n / 1_000_000:.1f} M"


def dollars(cost):
    return f"{cost:.2f}" if cost else "—"


def span(jobs, now):
    """Seconds from the first start of `jobs` to their last end (now for one still running)."""
    starts = [when(j["started_at"]) for j in jobs if j.get("started_at")]
    ends = [when(j.get("completed_at")) or now for j in jobs if j.get("started_at")]
    return (max(ends) - min(starts)).total_seconds() if starts else 0


def worst(a, b):
    return a if ICONS.index(a) >= ICONS.index(b) else b


def ticket_steps(jobs, usage, now):
    """The steps of one ticket, in the order of the run: {(column, label): {mark, url, seconds, tokens, cost}}.
    The jobs of a step (a session and its pull request, a fix and its push) add up."""
    steps = {}
    for job, (_, column, label), mark in jobs:
        u = usage.get(job.get("check_run_url", "").rsplit("/", 1)[-1]) or {"cost": 0, "tokens": 0}
        s = steps.setdefault((column, label), {"mark": mark, "url": job["html_url"], "seconds": 0, "tokens": 0,
                                               "cost": 0})
        if worst(mark, s["mark"]) == mark:
            s["mark"], s["url"] = mark, job["html_url"]
        s["seconds"] += span([job], now)
        s["tokens"] += u["tokens"]
        s["cost"] += u["cost"]

    def order(key):
        column = key[0]
        return 0 if column == "Implementation" else 1000 if column == "Merge" else int(column.split()[1])

    return {k: steps[k] for k in sorted(steps, key=order)}


def report(story, planned, jobs, usage, now, pulls_url, final_line):
    """The report of a run. `planned`: its tickets, in order; `usage`: {check run id: usage_of(...)}; `pulls_url`: the
    URL of the pull requests of the project; `final_line`: the state of the final pull request."""
    by_ticket = {}
    for job in jobs:
        step, mark = step_of(job["name"]), icon(job)
        if step and mark:
            key = (UPDATE_FIRST if step[0].startswith(UPDATE_FIRST) else UPDATE_JOB if step[0].startswith(UPDATE_JOB)
                   else step[0].split(" · ")[0])
            by_ticket.setdefault(key, []).append((job, step, mark))
    tickets = {t["id"]: t for t in story["tickets"]}
    rows, details, total_tokens, total_cost, total_rounds = [], [], 0, 0, 0
    updates = [u for u in (UPDATE_FIRST, UPDATE_JOB) if u in by_ticket]
    for identifier in updates[:UPDATE_FIRST in updates] + planned + [u for u in updates if u == UPDATE_JOB]:
        t = tickets.get(identifier, {"id": identifier, "title": "", "status": "", "reason": "", "pr": None})
        mine = by_ticket.get(identifier, [])
        steps = ticket_steps(mine, usage, now)
        if identifier in (UPDATE_FIRST, UPDATE_JOB):  # its result: that of its merge into the story branch
            merge = steps.get(("Merge", "merged"), {}).get("mark")
            t["status"] = {"✅": "done", "⏳": "running"}.get(merge, "stopped")
        seconds = span([job for job, _, _ in mine], now)
        rounds = len({column for column, _ in steps if column.startswith("Round ")})
        spent = sum(s["tokens"] for s in steps.values())
        cost = sum(s["cost"] for s in steps.values())
        total_tokens, total_cost, total_rounds = total_tokens + spent, total_cost + cost, total_rounds + rounds
        name = cell(f"{t['id']} · {t['title']}" if t["title"] else t["id"])
        link = f"[{name}]({pulls_url}/{t['pr']['number']})" if t.get("pr") else name
        result = RESULTS.get(t["status"], t["status"]) + (f": {cell(t['reason'])}" if t["reason"] else "")
        took = duration(seconds) if mine else "—"
        rows.append(f"| {link} | {result} | {took} | {rounds} | {tokens(spent)} | {dollars(cost)} |")
        if steps:
            lines = [f"| [{column} › {label}]({s['url']}) | {s['mark']} | {duration(s['seconds'])} "
                     f"| {tokens(s['tokens'])} | {dollars(s['cost'])} |" for (column, label), s in steps.items()]
            details.append(f"<details><summary><b>{name}</b> · {result} · {took} · {tokens(spent)} tokens · "
                           f"${cost:.2f}</summary>\n\n"
                           + table(["Step", "Result", "Duration", "Tokens", "Cost ($)"], lines) + "\n\n</details>")
    merged = sum(1 for i in planned if tickets.get(i, {}).get("status") == "done")
    took = duration(span(jobs, now))
    sessions = sum(1 for u in usage.values() if u)
    rows.append(f"| **Story** | **{merged} of {len(planned)} merged** | **{took}** | **{total_rounds}** "
                f"| **{tokens(total_tokens)}** | **{dollars(total_cost)}** |")
    head = (f"## {story['id']} · {cell(story['title'])}\n\n"
            f"**{merged} of {len(planned)} tickets merged** · {took} · {sessions} Claude sessions · "
            f"{tokens(total_tokens)} tokens · ${total_cost:.2f}\n\n{final_line}")
    legend = ("✅ passed · ❌ failed · ⛔ canceled · ⏳ running. Tokens: read and written by Claude, cache "
              "included. Each step opens the log of its job.")
    others = "\n".join(f"| {t['id']} | {t['status']} | {cell(t['reason'])} |" for t in story["tickets"])
    tickets_table = table(["Ticket", "Result", "Duration", "Rounds", "Tokens", "Cost ($)"], rows)
    return "\n\n".join([head, tickets_table,
                        *([f"### Steps of each ticket\n\n{legend}", *details] if details else []),
                        "<details><summary>Every ticket of the story</summary>\n\n"
                        + table(["Ticket", "Status", "Reason"], [others] if others else []) + "\n\n</details>"])
