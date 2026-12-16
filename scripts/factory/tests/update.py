"""The update of a story branch from the default branch: migrations, and its jobs in the report of a run."""
from datetime import datetime, timezone

from ..report import report
from ..story_rules import step_of
from ..update_rules import after, migration_renames, no_update, update_branch


def cases(check):
    check("update at the start: a story branch is enough", no_update("start", "story/abc-1-x", "tickets left"), None)
    check("update at the start: no branch yet", no_update("start", "", "tickets left") is not None, True)
    check("update at the end: tickets left", no_update("end", "story/abc-1-x", "tickets left") is not None, True)
    check("update at the end: ready", no_update("end", "story/abc-1-x", "ready"), None)
    check("update: unknown moment", no_update("middle", "story/abc-1-x", "ready") is not None, True)
    check("update branch: the head, no identifier", update_branch("9f448e9c0a1b2c3d"), "update/9f448e9")
    m = "supabase/migrations/"
    check("after", [after("20261217120000"), after("20261231235900"), after("0099")],
          ["20261217120100", "20270101000000", "0100"])
    check("migrations in order: no renaming", migration_renames([f"{m}20261218_a.sql"], [f"{m}20261217_b.sql"]), [])
    check("migrations before the last of main", migration_renames(
        [f"{m}20261217130000_grant.sql", f"{m}20261217120000_checkout.sql", f"{m}20261219000000_late.sql"],
        [f"{m}20261216220000_x.sql", f"{m}20261217123000_other.sql"]), [
        (f"{m}20261217120000_checkout.sql", f"{m}20261217123100_checkout.sql")])
    check("migrations, several before the last of main", migration_renames(
        [f"{m}20261217120000_a.sql", f"{m}20261217121000_b.sql"], [f"{m}20261217123000_x.sql"]), [
        (f"{m}20261217120000_a.sql", f"{m}20261217123100_a.sql"),
        (f"{m}20261217121000_b.sql", f"{m}20261217123200_b.sql")])
    check("migrations, none on main", migration_renames([f"{m}1_a.sql"], []), [])
    check("migrations, a file without version", migration_renames(["db/migrations/seed.sql"], [f"{m}2_a.sql"]), [])

    u = "Story B-1 / Updating from main (main)"
    check("update steps", [step_of(f"{u} / {n}") for n in (
        "Merging the default branch", "Opening the pull request", "Round 1 / Running the checks",
        "Round 1 / Fixing the red checks / Writing the fix", "Merging into the story branch")],
          [(u.split(" / ")[1], c, lb) for c, lb in (
              ("Implementation", "merge"), ("Implementation", "pull request"), ("Round 1", "checks"),
              ("Round 1", "fix checks"), ("Merge", "merged"))])

    def job(name, check_run, start, end, prefix=u):
        return {"name": f"{prefix} / {name}", "status": "completed", "conclusion": "success",
                "html_url": f"u{check_run}",
                "check_run_url": f"x/{check_run}", "started_at": f"2026-01-01T10:{start}:00Z",
                "completed_at": f"2026-01-01T10:{end}:00Z"}

    story = {"id": "B-1", "title": "Login", "tickets": []}
    text = report(story, [], [job("Merging the default branch", 1, "00", "05"),
                              job("Merging into the story branch", 2, "10", "11")],
                  {"1": {"cost": 0.5, "tokens": 2000}}, datetime(2026, 1, 1, 10, 20, tzinfo=timezone.utc), "p", "")
    check("report of the update", [line for line in text.splitlines() if line.startswith("| Updating")],
          ["| Updating from main | ✅ merged | 11 min | 0 | 2.0 k | 0.50 |"])
    first = "Story B-1 / Updating from main, first (main)"
    text = report(story, [], [job("Merging the default branch", 3, "00", "02", first),
                              job("Merging into the story branch", 4, "03", "04", first),
                              job("Merging the default branch", 1, "10", "11"),
                              job("Merging into the story branch", 2, "12", "13")],
                  {}, datetime(2026, 1, 1, 10, 20, tzinfo=timezone.utc), "p", "")
    check("report of both updates, the first one first", [line.split(" |")[0] for line in text.splitlines()
                                                          if line.startswith("| Updating")],
          ["| Updating from main, first", "| Updating from main"])
