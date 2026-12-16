"""The update of a story branch from the default branch: the pure decisions. No call to GitHub or Linear here."""
import posixpath
import re
from datetime import datetime, timedelta

UPDATE = "update/"  # branch of the update of a story, into the story branch: update/<head>


def update_branch(head):
    """The branch of an update, named by the head of the story branch: one per head, never pushed over another. Never
    the story identifier: Linear links a branch or a title that names an issue, and moves it to Done at the merge."""
    return UPDATE + head[:7]


WHEN = ("start", "end")  # the update before the first ticket of a pipeline, or before its final pull request


def no_update(when, branch, final):
    """Why there is no update of a story branch, or None: `when` (start|end), its branch, and `final`, the state of
    its tickets for the final pull request. At the start, a story branch is brought up to date before its tickets, so
    that they build on the default branch of today; at the end, only a story ready for its final pull request."""
    if when not in WHEN:
        return f"unknown moment {when!r}: {' or '.join(WHEN)}"
    if not branch:
        return "the story has no branch yet: it starts from the default branch"
    if when == "end" and final != "ready":
        return "the story is not ready for its final pull request"
    return None


def version(path):
    """The version of a migration: the digits that start its file name (20261217120000_name.sql), or None."""
    m = re.match(r"\d+", posixpath.basename(path))
    return m[0] if m else None


def after(v):
    """The version right after v: one minute later for a timestamp of 14 digits, else v + 1, with as many digits."""
    try:
        return (datetime.strptime(v, "%Y%m%d%H%M%S") + timedelta(minutes=1)).strftime("%Y%m%d%H%M%S")
    except ValueError:
        return str(int(v) + 1).zfill(len(v))


def migration_renames(mine, theirs):
    """The migrations of the story (`mine`) that would run before the last one of the default branch (`theirs`): each
    gets a version after it, in their order. -> [(old path, new path)]"""
    top = max((v for v in map(version, theirs) if v), key=int, default=None)
    if top is None:
        return []
    renames, last = [], top
    for path in sorted((p for p in mine if version(p)), key=lambda p: (int(version(p)), p)):
        v = version(path)
        if int(v) > int(last):
            last = v
            continue
        last = after(last)
        folder, name = posixpath.split(path)
        renames.append((path, posixpath.join(folder, last + name[len(v):])))
    return renames
