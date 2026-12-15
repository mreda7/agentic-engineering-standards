"""CodeRabbit: how to read its reviews. No call to GitHub here.

What it cannot read counts as "unknown", which blocks: the parser fails closed.
"""
import re

CR_REST, CR_GQL = "coderabbitai[bot]", "coderabbitai"  # one account: REST keeps the suffix, GraphQL drops it
CR_ROUNDS = 2  # rounds of fixes on a final pull request
CR_BRANCH = "coderabbit/"  # branch of a round: coderabbit/<final pull request>-<round>
CR_SEVERITIES = ["Critical", "Major", "Minor", "Trivial", "Nitpick", "Info"]
CR_BLOCKING = ("Critical", "Major", "unknown")
FIXED, DECLINED = "Fixed in #", "Not changing this: "  # how a round of fixes answers a thread

# Layout "### Architecture review (n)": one row per finding, its severity in an image.
ROW = re.compile(r"<!-- actionable-architecture-row:start -->([\s\S]*?)<!-- actionable-architecture-row:end -->")
# Layout "`12-34`: **... Major**", then the title in bold.
REMARK = re.compile(r"`([0-9]+(?:-[0-9]+)?)`: \*\*<picture>(?:(?!</picture>)[\s\S])*</picture> (Critical|Major)\*\*"
                    r"[\s\S]*?\n\*\*([^*\n]+)\*\*")
# Layout v1: the badge that announces a row, or counts threads when a number follows it.
BADGE = r'<img[^>]*alt="(Critical|Major|Minor|Trivial|Nitpick|Info)"[^>]*>\s*</picture>\s*</sub> · '
V1 = "<!-- actionable-findings-layout:v1 -->"
V1_KNOWN = ("Architecture Findings", "Inline Comments")


def plain(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html.replace("&nbsp;", " ").replace("&apos;", "'")).split())


def section(body, title):
    """The text of a "#### <title>" section, up to the next section or rule."""
    m = re.search(rf"(?:^|\n)#### {re.escape(title)}\n([\s\S]*?)(?=\n#### |\n---|$)", body)
    return m[1] if m else ""


def cr_latest(reviews):
    """The last review of CodeRabbit. Its answers in threads also make reviews, empty and COMMENTED: not reviews
    of the code."""
    found = [r for r in reviews
             if r["user"]["login"] == CR_REST and (r["state"] != "COMMENTED" or (r["body"] or "").strip())]
    return found[-1] if found else None


def cr_body_findings(body):
    """Critical, Major and unreadable findings that a review gives only in its body. Three layouts are known:
    - rows of "### Architecture review (n)", the severity in an image;
    - "`12-34`: **... Major**" remarks;
    - "actionable-findings-layout:v1": rows of "#### Architecture Findings", the severity in
      "<!-- severity:major -->", each announced by a badge; its "Inline Comments" only count the threads."""
    b = (body or "").replace("\r", "")
    v1 = V1 in b

    def unknown(title):
        return {"severity": "unknown", "title": title, "text": title}

    found = []
    for row in ROW.findall(b):
        m = re.search(r"<!-- severity:([a-z]+) -->", row) or re.search(r'alt="([A-Za-z]+)"', row)
        severity = m[1].capitalize() if m else "unknown"
        severity = severity if severity in CR_SEVERITIES else "unknown"
        found.append({"severity": severity, "title": plain(row)[:300], "text": plain(row)[:3000]})
    rows = len(found)
    found += [{"severity": s, "title": t, "text": f"Lines {lines}: {t}"} for lines, s, t in REMARK.findall(b)]

    # Every row announced must have been read.
    announced = sum(int(n) for n in re.findall(r"(?:^|\n)### Architecture review \(([0-9]+)\)", b))
    if announced > rows:
        found.append(unknown(f"Architecture review: {announced} findings announced, {rows} read"))
    if v1:
        badges = [s for s in re.findall(BADGE + r"(?![0-9]+</summary>)", section(b, "Architecture Findings"))
                  if s in ("Critical", "Major")]
        read = sum(f["severity"] in ("Critical", "Major") for f in found[:rows])
        if len(badges) > read:
            found.append(unknown(f"Architecture Findings: {len(badges)} Critical or Major announced, {read} read"))

    # What no layout explains. The prompt for agents repeats the findings in a code block; the first line counts
    # threads. In v1, the two known sections go: their badges announce rows (checked above) or count threads.
    rest = REMARK.sub("", ROW.sub("", b))
    if v1:
        rest = re.sub(r"(?:^|\n)#### (?:Architecture Findings|Inline Comments)\n[\s\S]*?(?=\n#### |\n---|$)", "", rest)
    rest = re.sub(r"(`{3,})[\s\S]*?\1", "", rest)
    rest = re.sub(r"\*\*[0-9]+ actionable comments? [^\n]*", "", rest)
    if v1:
        found += [unknown(f"Unrecognized section: {h}") for h in re.findall(r"(?:^|\n)#### ([^\n]+)", rest)
                  if h not in V1_KNOWN]
    found += [unknown(f"Unrecognized section: {h}") for h in re.findall(r"(?:^|\n)### ([^\n]+ \([0-9]+\))", rest)
              if not h.startswith("Architecture review (")]
    if re.search(r'alt="(Critical|Major)"|</picture> (Critical|Major)\*\*', rest):
        found.append(unknown("Critical or Major badge outside the known layouts"))
    return [f for f in found if f["severity"] in CR_BLOCKING]


def thread_finding(thread):
    """An open thread that CodeRabbit started -> its finding, or None. `thread`: a node of THREADS."""
    first = (thread["comments"]["nodes"] or [None])[0]
    if thread["isResolved"] or not first or (first["author"] or {}).get("login") != CR_GQL:
        return None
    b = first["body"] or ""
    severity = re.search(r'alt=""></picture> ([A-Za-z]+)\*\*', b)
    title = re.search(r"\n\*\*([^*<][^\n]*?)\*\*\n", b)
    prompt = re.search(r"ai-agent-prompt:start[\s\S]*?```\n([\s\S]*?)\n```", b)
    text = prompt[1] if prompt else plain(re.sub(r"<details>[\s\S]*?</details>", "", b))
    replies = (thread.get("replies") or {}).get("nodes", [])
    answers = [c for c in replies if (c["body"] or "").startswith((FIXED, DECLINED))]
    answer = answers[-1] if answers else None
    return {"answer": answer and ("declined" if answer["body"].startswith(DECLINED) else "fixed"),
            "answer_url": answer and answer["url"], "id": thread["id"], "path": thread["path"],
            "line": thread["line"] or thread["originalLine"],
            "outdated": thread["isOutdated"], "severity": severity[1] if severity else "unknown",
            "url": first["url"], "title": title[1] if title else plain(b)[:120], "text": text[:4000]}
