"""CodeRabbit: its reviews, and the findings it gives only in their body."""
from ..coderabbit_rules import CR_GQL, CR_REST, cr_body_findings, cr_latest, thread_finding
from ..review_rules import message
from ..story_rules import BLOCKING, final_body


def badge(s):
    return f'<sub><picture><source srcset="x.svg" /><img width="72" alt="{s}" src="x.svg" /></picture></sub>'


def row(b, text):
    return f"<!-- actionable-architecture-row:start -->\n\n{b} {text}\n\n<!-- actionable-architecture-row:end -->\n\n"


def remark(s, text):
    return f"`12-34`: **<picture><img alt=\"\"></picture> {s}**\n\n**{text}**\n"


def v1badge(s, text):
    return (f'<sub><picture><source srcset="x.svg" /><img width="36" height="16" alt="{s}" src="x.svg" />'
            f'</picture></sub> · {text}')


def v1row(s, level, text):
    return (f"<details>\n<summary>&nbsp;&nbsp;{v1badge(s, text)}…</summary>\n\n<dl><dd>\n\n"
            f"<!-- actionable-architecture-row:start -->\n\n<!-- severity:{level} -->\n\n<div>{text}</div>\n\n"
            "<!-- actionable-architecture-row:end -->\n\n</dd></dl>\n\n</details>\n\n")


def v1(body):
    return "<!-- actionable-findings-layout:v1 -->\n\n## Review comments\n\n" + body


def review(body, state="COMMENTED", login=CR_REST):
    return {"user": {"login": login}, "state": state, "body": body}


def cases(check):
    arch = ("#### Architecture Findings\n\n" + v1row("Major", "major", "The status comes first.")
            + v1row("Minor", "minor", "Reused."))
    inline = (f"#### Inline Comments\n\n<details>\n<summary>&nbsp;&nbsp;{v1badge('Major', 9)}</summary>\n\n<ol>\n"
              "<li>Do not count an open PR.<!-- actionable-inline:abc --></li>\n</ol>\n\n</details>")
    two = ("### Architecture review (2)\n\n" + row(badge("Major"), "The cache outlives the session.")
           + row(badge("Minor"), "Unclear name."))
    header = f"**2 actionable comments inline** · {badge('Major')} 1\n\n```\n- major: alt=\"Major\" ### Other (1)\n```"
    stray_v1 = f"\n<details><summary>{v1badge('Critical', 'Lost…')}</summary></details>"
    for name, body, expected in (
        ("architecture rows", two, ["Major"]),
        ("remark", remark("Critical", "Lost update"), ["Critical"]),
        ("both layouts", two + remark("Major", "Lost update"), ["Major", "Major"]),
        ("header and prompt count nothing", header, []),
        ("row of unknown severity", "### Architecture review (1)\n\n" + row(badge("Severe"), "Text"), ["unknown"]),
        ("rows not read", "### Architecture review (3)\n\nA new layout", ["unknown"]),
        ("unknown section", "### Threat review (1)\n\nText", ["unknown"]),
        ("stray badge", badge("Critical") + " A new layout", ["unknown"]),
        ("v1 rows", v1(arch + "\n\n" + inline), ["Major"]),
        ("v1 inline comments are threads", v1(inline), []),
        ("v1 badge without its row", v1(arch + stray_v1), ["Major", "unknown"]),
        ("v1 badge outside the known sections", v1(stray_v1), ["unknown"]),
        ("v1 unknown section", v1("#### Outside Diff Comments\n\nText"), ["unknown"])):
        check(f"coderabbit: {name}", [f["severity"] for f in cr_body_findings(body)], expected)

    latest = [cr_latest([review(two), review("")])["body"], cr_latest([review(two), review("x", login="dev")])["body"],
              cr_latest([review(two), review("", "APPROVED")])["state"], cr_latest([])]
    check("coderabbit: latest review", latest, [two, two, "APPROVED", None])
    check("coderabbit: commit message", message("coderabbit", None).startswith("fix: address the CodeRabbit review"),
          True)
    carried = ("| CodeRabbit: [Lost update](u) | Major | kept, after 2 rounds of fixes | not judged by a reviewer "
               "| `a.py:3` |")
    body = final_body({"id": "S-1", "tickets": []}, [], carried=[carried])
    check("coderabbit: carried rows", (BLOCKING in body, carried in body), (True, True))

    def thread(*replies):
        first = {"author": {"login": CR_GQL}, "body": remark("Major", "Lost update"), "url": "u"}
        return thread_finding({"id": "t", "isResolved": False, "isOutdated": False, "path": "a.py", "line": 3,
                                "originalLine": 3, "comments": {"nodes": [first]},
                                "replies": {"nodes": [first] + [{"body": b, "url": f"r{i}"}
                                                                for i, b in enumerate(replies)]}})
    answers = [(f["answer"], f["answer_url"]) for f in (
        thread(), thread("Fixed in #4, which merges"),
        thread("Fixed in #4, x", "Not changing this: y", "@coderabbitai ok"))]
    check("coderabbit: answer of a thread", answers, [(None, None), ("fixed", "r0"), ("declined", "r1")])
    rows = [thread(), thread("Not changing this: y")]
    unhandled = final_body({"id": "S-1", "tickets": []}, [], coderabbit=rows)
    answered = final_body({"id": "S-1", "tickets": []}, [], coderabbit=rows[1:])
    check("coderabbit: handled or not", ("not handled" in unhandled, "were not handled" in unhandled,
                                         "[declined by the agent](r0)" in answered, "each answered" in answered),
          (True, True, True, True))
