"""What a reviewer receives, in a throwaway repository."""
import os
import tempfile
from pathlib import Path

from ..github import git
from ..review import review_inputs


def commit(message, **files):
    for name, text in files.items():
        Path(name).write_text(text)
    git("add", "-A")
    git("-c", "user.email=t@t", "-c", "user.name=t", "-c", "commit.gpgsign=false", "commit", "-qm", message)


def cases(check):
    here = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            git("init", "-q", "-b", "main")
            commit("init", **{"AGENTS.md": "old\n", "a.ts": "a\n", "yarn.lock": "l\n"})
            base = git("rev-parse", "HEAD").strip()
            commit("test(x): add failing tests", **{"a.test.ts": "one\n", 'b"c.test.ts': "one\n"})
            commit("feat(x): y", **{"AGENTS.md": "new\n", "a.ts": "b\n", "yarn.lock": "m\n"})
            commit("test(x): correct b", **{'b"c.test.ts': "one\nthree\n"})
            since = git("rev-parse", "HEAD").strip()
            commit("test(x): correct a", **{"a.test.ts": "one\ntwo\n"})
            out = Path(tmp) / "out"
            review_inputs(out, base, since)

            def read(name):
                return (out / name).read_text()

            check("inputs: lockfile left out", "yarn.lock" in read("diff.patch"), False)
            check("inputs: base rules", read("base-rules/AGENTS.md"), "old\n")
            tests = read("tests-first.txt")
            check("inputs: corrected test", ("correct a" in tests, "\n+two" in tests), (True, True))
            check("inputs: quoted name", "\n+three" in read("tests-first.txt"), True)
            check("inputs: since", ("a.test.ts" in read("since.patch"), "a.ts\n" in read("since.patch")), (True, False))
            Path("x").write_text("dirty")
            try:
                review_inputs(Path(tmp) / "dirty", base)
                check("inputs: dirty tree", "accepted", "refused")
            except SystemExit:
                pass
        finally:
            os.chdir(here)
