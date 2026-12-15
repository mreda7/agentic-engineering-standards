#!/usr/bin/env bash
# Deterministic GitHub plumbing for the /coderabbit command.
# The agent does the judgment (is the finding valid? how to fix it?); this script only
# fetches, waits, replies and resolves, and returns compact JSON instead of raw HTML.
#
# Usage:
#   coderabbit.sh state   <pr>                 PR head, review decision, CodeRabbit check, latest review
#                                              and clean_on_head (the loop's stop and merge criterion)
#   coderabbit.sh threads <pr>                 unresolved CodeRabbit threads, as JSON
#   coderabbit.sh review  <pr>                 findings of the latest review that are not threads
#                                              (architecture, outside the diff range, nitpicks), or
#                                              its whole text when a part of it is not recognized
#   coderabbit.sh wait    <pr> [timeout_min]   block until CodeRabbit has reviewed the PR head
#                                              exit 0: check succeeded, 3: check completed
#                                              without success, 8: timeout, or no check
#                                              on the head after MISSING_MIN minutes
#   coderabbit.sh wait-replies <pr> [timeout_min]  block until CodeRabbit has answered every
#                                              open thread whose last comment is ours (0), or 8
#   coderabbit.sh reply   <thread_id> <body_file>
#   coderabbit.sh resolve <thread_id>
#   coderabbit.sh --self-test                  run the built-in cases of the parser, offline
set -euo pipefail

# The same account has two logins: GraphQL drops the "[bot]" suffix, REST keeps it.
# Both are compared exactly, never by prefix.
BOT_GQL="coderabbitai"
BOT_REST="coderabbitai[bot]"
cmd="${1:-}"; shift || true

repo() { gh repo view --json nameWithOwner --jq .nameWithOwner; }

# CodeRabbit publishes a check run named "CodeRabbit" on each reviewed commit
# (reviews.commit_status: true). status: queued | in_progress | completed, or "missing"
# while CodeRabbit has not started on that commit yet.
status_of() {
  gh api "repos/$(repo)/commits/$1/check-runs?check_name=CodeRabbit" \
    --jq '(.check_runs[0] // {}) | {status: (.status // "missing"), conclusion, summary: .output.title}'
}

# Latest review by CodeRabbit in the pages of the REST API (stdin), or null when it has not
# reviewed yet. Each answer of CodeRabbit in a thread also creates a review, "COMMENTED" and
# without text: it is not a review of the code, and must not hide the findings of the real one.
pick_latest() {
  jq --arg bot "$BOT_REST" \
    '[.[][] | select(.user.login == $bot)
            | select(.state != "COMMENTED" or ((.body // "") | test("\\S")))] | last
     | if . == null then null else {author: .user.login, commit: .commit_id, state, body} end'
}

latest_review() {
  gh api "repos/$(repo)/pulls/$1/reviews" --paginate --slurp | pick_latest
}

# Critical, Major and unrecognized findings that the latest review (stdin, from pick_latest) lists
# only in its body. Three formats are known:
# - rows of "### Architecture review (n)", whose severity is the "alt" of an image;
# - "`12-34`: **<picture>...</picture> Major**" under "Additional comments";
# - layout "actionable-findings-layout:v1": rows of "#### Architecture Findings", whose severity is
#   "<!-- severity:major -->", each announced by a badge "<img alt="Major"> · title". Its "Inline
#   Comments" section only counts the threads.
# The rest fails closed: a Critical or Major badge elsewhere, a section with another name or rows
# that cannot be read give one finding of severity "unknown", to check by hand.
body_findings() {
  jq '
    def row: "<!-- actionable-architecture-row:start -->(?<r>[\\s\\S]*?)<!-- actionable-architecture-row:end -->";
    def remark: "`(?<l>[0-9]+(?:-[0-9]+)?)`: \\*\\*<picture>(?:(?!</picture>)[\\s\\S])*</picture> (?<s>Critical|Major)\\*\\*[\\s\\S]*?\\n\\*\\*(?<t>[^*\\n]+)\\*\\*";
    # Badge of the v1 layout: of one finding ("· title"), or of a group ("· 4</summary>").
    def badge: "<img[^>]*alt=\"(?<s>Critical|Major|Minor|Trivial|Nitpick|Info)\"[^>]*>\\s*</picture>\\s*</sub> · ";
    def severities: ["Critical", "Major", "Minor", "Trivial", "Nitpick", "Info"];
    def blocking: . == "Critical" or . == "Major";
    def text: gsub("<[^>]+>"; "") | gsub("\\s+"; " ") | gsub("^ | $"; "");
    def unknown($title): {lines: null, severity: "unknown", title: $title};
    if . == null then [] else
      .commit as $commit
      | ((.body // "") | gsub("\r"; "")) as $b
      | ($b | test("<!-- actionable-findings-layout:v1 -->")) as $v1
      | [ $b | scan(row) | .[0]
          | {lines: null,
             severity: (((capture("<!-- severity:(?<s>[a-z]+) -->") | .s | (.[0:1] | ascii_upcase) + .[1:])
                         // (capture("alt=\"(?<s>[A-Za-z]+)\"") | .s) // "unknown")
                        | if . as $s | severities | index([$s]) then . else "unknown" end),
             title: (text | .[0:300])} ] as $rows
      | [ $b | scan(remark) | {lines: .[0], severity: .[1], title: .[2]} ] as $remarks
      # What no format above explains. The prompt for agents repeats the findings in a code block,
      # and the first line only counts the threads.
      # In v1, the two known sections go: their badges announce rows (checked below) or count threads.
      | ($b | gsub(row; "") | gsub(remark; "")
            | (if $v1 then gsub("(?:^|\n)#### (?:Architecture Findings|Inline Comments)\n[\\s\\S]*?(?=\n#### |\n---|$)"; "") else . end)
            | gsub("(?<f>`{3,})[\\s\\S]*?\\k<f>"; "")
            | gsub("\\*\\*[0-9]+ actionable comments? [^\n]*"; "")) as $rest
      | ([ $b | scan("(?:^|\n)### Architecture review \\(([0-9]+)\\)") | .[0] | tonumber ] | add // 0) as $announced
      | (if $v1 then ($b | capture("(?:^|\n)#### Architecture Findings\n(?<a>[\\s\\S]*?)(?=\n#### |\n---|$)") | .a) // "" else "" end) as $arch
      | ([ $arch | scan(badge + "(?![0-9]+</summary>)") | .[0] | select(blocking) ] | length) as $announced_v1
      | ([ $rows[] | select(.severity | blocking) ] | length) as $read_v1
      | ($rows
         + $remarks
         + (if $announced > ($rows | length)
            then [unknown("Architecture review: \($announced) findings announced, \($rows | length) read")]
            else [] end)
         + (if $announced_v1 > $read_v1
            then [unknown("Architecture Findings: \($announced_v1) Critical or Major announced, \($read_v1) read")]
            else [] end)
         + [ $rest | scan("(?:^|\n)### ([^\n]+ \\([0-9]+\\))") | .[0]
             | select(startswith("Architecture review (") | not)
             | unknown("Unrecognized section: \(.)") ]
         + (if $v1 then
              [ $rest | scan("(?:^|\n)#### ([^\n]+)") | .[0]
                | select(. != "Architecture Findings" and . != "Inline Comments")
                | unknown("Unrecognized section: \(.)") ]
            else [] end)
         + (if $rest | test("alt=\"(Critical|Major)\"|</picture> (Critical|Major)\\*\\*")
            then [unknown("Critical or Major badge outside the known formats")] else [] end))
      | map(select(.severity == "Critical" or .severity == "Major" or .severity == "unknown")
            | . + {from_commit: $commit})
    end'
}

# Readable text of the latest review (stdin, from pick_latest), severities included.
body_text() {
  local review unread
  review=$(cat)
  unread=$(body_findings <<<"$review" | jq 'any(.[]; .severity == "unknown")')
  jq -r --argjson unread "$unread" '
    if . == null then "(no CodeRabbit review yet)" else
    "author: \(.author)  commit: \(.commit)  state: \(.state)",
    ((.body // "") | gsub("\r"; "") | gsub("<!--[\\s\\S]*?-->"; "")
     | gsub("<img[^>]*alt=\"(?<s>Critical|Major|Minor|Trivial|Nitpick|Info)\"[^>]*>"; "[\(.s)]")
     | gsub("<[^>]+>"; "") | gsub("&nbsp;"; " ") | gsub("&apos;"; "\u0027") | gsub("\n{3,}"; "\n\n")
     | if $unread then "(a part is not recognized: whole text)\n\(.)" else
         [ scan("(?s)((?:(?:Architecture review|Nitpick comments|Additional comments|Outside diff range comments|Duplicate comments) \\([^\n]*|Architecture Findings)\n.*?)(?=\n(?:#{3,4} )?(?:Architecture review|Architecture Findings|Inline Comments|Nitpick comments|Additional comments|Outside diff range comments|Duplicate comments|Review details|---|[^\n]*Prompt to fix all issues|[^\n]*Review info)|$)") | .[0] ]
         | if length == 0 then "(no finding outside threads)" else join("\n\n") end
       end)
    end' <<<"$review"
}

# Runs a command that only reads GitHub. A wait lasts long enough to meet a short network failure:
# only the 5th failure in a row stops it.
read_failures=0
try_read() {
  if READ=$("$@"); then read_failures=0; return 0; fi
  read_failures=$((read_failures + 1))
  if (( read_failures >= 5 )); then echo "GitHub cannot be read: 5 failures in a row" >&2; exit 1; fi
  sleep "${RETRY_SEC:-30}"
  return 1
}

# Head of the pull request and its CodeRabbit check. One read for try_read: if the head and the check
# were read apart, each head read would reset the count of a check that always fails.
head_status() {
  local sha st
  sha=$(gh pr view "$1" --json headRefOid --jq .headRefOid) || return 1
  st=$(status_of "$sha") || return 1
  jq -n --arg sha "$sha" --argjson st "$st" '{head: $sha, coderabbit: $st}'
}

self_test() {
  local fails=0 out
  badge() { printf '<sub><picture><source srcset="x.svg" /><img width="72" alt="%s" src="x.svg" /></picture></sub>' "$1"; }
  row() { printf '<!-- actionable-architecture-row:start -->\n\n%s %s\n\n<!-- actionable-architecture-row:end -->\n\n' "$1" "$2"; }
  remark() { printf '`12-34`: **<picture><img alt=""></picture> %s**\n\n**%s**\n' "$1" "$2"; }
  review() { jq -n --arg b "$1" --arg s "${2:-COMMENTED}" --arg u "${3:-$BOT_REST}" '{user: {login: $u}, commit_id: "abc", state: $s, body: $b}'; }
  # expect <name> <severities, in order> <review>...: the findings of the latest of these reviews.
  expect() {
    local name="$1" want="$2" got; shift 2
    got=$(printf '%s\n' "$@" | jq -s '[.]' | pick_latest | body_findings | jq -r 'map(.severity) | join(",")')
    [[ "$got" == "$want" ]] || { echo "FAIL $name: expected '$want', got '$got'"; fails=$((fails + 1)); }
  }
  # Layout v1: a badge announces each row; a group badge and the inline section only count.
  v1badge() { printf '<sub><picture><source srcset="x.svg" /><img width="36" height="16" alt="%s" src="x.svg" /></picture></sub> · %s' "$1" "$2"; }
  v1row() {
    printf '<details>\n<summary>&nbsp;&nbsp;%s…</summary>\n\n<dl><dd>\n\n<!-- actionable-architecture-row:start -->\n\n' "$(v1badge "$1" "$3")"
    printf '<!-- severity:%s -->\n\n<div>%s</div>\n\n<!-- actionable-architecture-row:end -->\n\n</dd></dl>\n\n</details>\n\n' "$2" "$3"
  }
  v1() { printf '<!-- actionable-findings-layout:v1 -->\n\n## Review comments\n\n%s' "$1"; }
  local arch inline
  arch="#### Architecture Findings

$(v1row Major major "The status comes before the record.")
$(v1row Minor minor "The branch is reused.")"
  inline="#### Inline Comments

<details>
<summary>&nbsp;&nbsp;$(v1badge Major 9)</summary>

<ol>
<li>Do not count an open PR.<!-- actionable-inline:abc --></li>
</ol>

</details>"
  local two prompt header
  two="### Architecture review (2)

$(row "$(badge Major)" "The cache outlives the session.")
$(row "$(badge Minor)" "The name is unclear.")"
  header="**2 actionable comments inline** · $(badge Major) 1 · $(badge Minor) 1"
  prompt='```
- major: </picture> Major** alt="Major" ### Other (1)
```'
  expect "no review" ""
  expect "architecture rows" "Major" "$(review "$two")"
  expect "an empty answer does not hide the review" "Major" "$(review "$two")" "$(review "")"
  expect "another account does not hide the review" "Major" "$(review "$two")" "$(review "Fine" COMMENTED someone)"
  expect "an approval without text replaces the review" "" "$(review "$two")" "$(review "" APPROVED)"
  expect "a newer review replaces the older one" "" "$(review "$two")" "$(review "Nothing found")"
  expect "remark outside the diff" "Critical" "$(review "$(remark Critical "Lost update")")"
  expect "both formats" "Major,Major" "$(review "$two$(remark Major "Lost update")")"
  expect "the header and the prompt count nothing" "" "$(review "$header

$prompt")"
  expect "row without a known severity" "unknown" "$(review "### Architecture review (1)

$(row "$(badge Severe)" "Text")")"
  expect "rows that cannot be read" "unknown" "$(review "### Architecture review (3)

A new format")"
  expect "unknown section" "unknown" "$(review "### Threat review (1)

Text")"
  expect "stray badge" "unknown" "$(review "$(badge Critical) A new format")"
  expect "v1 rows" "Major" "$(review "$(v1 "$arch

$inline")")"
  expect "v1 inline comments are threads" "" "$(review "$(v1 "$inline")")"
  expect "v1 badge without its row" "Major,unknown" "$(review "$(v1 "$arch
<details><summary>&nbsp;&nbsp;$(v1badge Critical "Lost update…")</summary></details>")")"
  expect "v1 badge outside the known sections" "unknown" "$(review "$(v1 "<details><summary>$(v1badge Critical "Lost update…")</summary></details>")")"
  expect "v1 unknown section" "unknown" "$(review "$(v1 "#### Outside Diff Comments

Text")")"
  expect "v1 row without a known severity" "unknown,unknown" "$(review "$(v1 "#### Architecture Findings

$(v1row Major severe "Text")")")"
  out=$(review "$(v1 "$arch")" | jq -s '[.]' | pick_latest | body_text)
  [[ "$out" == *"[Major] · The status comes"* && "$out" != *"&nbsp;"* ]] || { echo "FAIL text of the v1 layout: $out"; fails=$((fails + 1)); }
  out=$(review "$two" | jq -s '[.]' | pick_latest | body_text)
  [[ "$out" == *"[Major] The cache outlives"* ]] || { echo "FAIL text of the known sections: $out"; fails=$((fails + 1)); }
  out=$(review "### Threat review (1)

Text" | jq -s '[.]' | pick_latest | body_text)
  [[ "$out" == *"whole text"*"Threat review"* ]] || { echo "FAIL text of an unknown section: $out"; fails=$((fails + 1)); }

  # A wait outlives a short failure, and stops after 5 in a row.
  local marker; marker=$(mktemp)
  flaky() { echo x >>"$marker"; (( $(wc -l <"$marker") >= 3 )) && echo ok; }
  out=$(RETRY_SEC=0; until try_read flaky; do :; done; echo "$READ")
  [[ "$out" == ok ]] || { echo "FAIL short failure: $out"; fails=$((fails + 1)); }
  if (RETRY_SEC=0; until try_read false; do :; done) 2>/dev/null; then echo "FAIL long failure"; fails=$((fails + 1)); fi
  # The head can be read, its check never: the wait must stop too. The loop is bounded so that a
  # regression fails instead of hanging.
  if (
    gh() { case "$1" in pr) echo abc ;; repo) echo o/r ;; *) return 1 ;; esac; }
    RETRY_SEC=0; for _ in 1 2 3 4 5 6 7 8; do try_read head_status 1 || continue; done
  ) 2>/dev/null; then echo "FAIL check that cannot be read"; fails=$((fails + 1)); fi
  rm -f "$marker"

  if [[ $fails -eq 0 ]]; then echo "coderabbit self-test: all cases pass"; else echo "coderabbit self-test: $fails failure(s)"; exit 1; fi
}

case "$cmd" in
  state)
    pr="$1"
    info=$(gh pr view "$pr" --json headRefOid,headRefName,baseRefName,reviewDecision,state,url)
    sha=$(jq -r .headRefOid <<<"$info")
    # reviewDecision is the PR-level decision (a human approval counts too):
    # coderabbit_review says what CodeRabbit itself decided last, and on which commit.
    # reviewed_on_head: CodeRabbit's check run on the current head completed successfully.
    # It proves the head was reviewed, including an incremental review that posts no new
    # review on that commit.
    # blocking_threads: unresolved CodeRabbit threads rated Critical or Major, or whose
    # severity could not be parsed ("unknown", counted as blocking until checked by hand).
    # blocking_review_findings: Critical or Major findings that CodeRabbit lists only in the
    # body of its latest review ("Architecture review", "Additional comments"), which create
    # no thread, and one "unknown" for each part of it that body_findings cannot read. Taken from the latest review whatever commit it reviewed
    # (from_commit): an incremental review with no new finding posts no review, so an
    # older finding is never dropped silently. They have no thread to reply to or resolve:
    # /coderabbit records an explicit disposition for each (fixed on the head, or a human
    # decision), and its Step 6 says when a finding fixed since then no longer holds the loop.
    # clean_on_head: reviewed_on_head, no blocking thread and no blocking review finding.
    # It is the mechanical part of the /coderabbit stop criterion and of the merge
    # criterion; an approval is not required.
    # approved_on_head: CodeRabbit's latest decision is an approval and the head was
    # reviewed. Informational only.
    rv=$(latest_review "$pr")
    body_blocking=$(body_findings <<<"$rv")
    jq --argjson st "$(status_of "$sha")" --argjson rv "$rv" --argjson body_blocking "$body_blocking" \
       --argjson th "$("$0" threads "$pr")" \
      '($st.status == "completed" and $st.conclusion == "success") as $reviewed
       | [ $th[] | select(.severity == "Critical" or .severity == "Major" or .severity == "unknown")
           | {thread_id, severity, path, line, url} ] as $blocking
       | . + {coderabbit: $st,
              coderabbit_review: ($rv | if . == null then null else del(.body) end),
              reviewed_on_head: $reviewed,
              blocking_threads: $blocking,
              blocking_review_findings: $body_blocking,
              clean_on_head: ($reviewed and ($blocking | length) == 0 and ($body_blocking | length) == 0),
              approved_on_head: (($rv.state // "") == "APPROVED" and $reviewed)}' <<<"$info"
    ;;

  threads)
    pr="$1"
    r=$(repo)
    gh api graphql --paginate --slurp -F owner="${r%/*}" -F name="${r#*/}" -F pr="$pr" -f query='
      query($owner: String!, $name: String!, $pr: Int!, $endCursor: String) {
        repository(owner: $owner, name: $name) {
          pullRequest(number: $pr) {
            reviewThreads(first: 100, after: $endCursor) {
              pageInfo { hasNextPage endCursor }
              nodes {
                id isResolved isOutdated path line originalLine
                comments(first: 50) { nodes { author { login } body createdAt url } }
                lastComment: comments(last: 1) { nodes { author { login } } }
              }
            }
          }
        }
      }' | jq --arg bot "$BOT_GQL" '
      def strip: gsub("<!--[\\s\\S]*?-->"; "") | gsub("<details>[\\s\\S]*?</details>"; "")
                 | gsub("<[^>]+>"; "") | gsub("\n{3,}"; "\n\n") | gsub("^\\s+|\\s+$"; "");
      [ .[].data.repository.pullRequest.reviewThreads.nodes[]
        | select(.isResolved | not)
        | select(.comments.nodes[0].author.login == $bot)
        | .comments.nodes as $c
        | ($c[0].body) as $b
        | {
            thread_id: .id,
            path, line: (.line // .originalLine),
            outdated: .isOutdated,
            last_author: .lastComment.nodes[0].author.login,
            url: $c[0].url,
            severity: (($b | capture("alt=\"\"></picture> (?<s>[A-Za-z]+)\\*\\*") | .s) // "unknown"),
            title: (($b | capture("\n\\*\\*(?<t>[^*<][^\n]*?)\\*\\*\n") | .t) // null),
            agent_prompt: (($b | capture("ai-agent-prompt:start[\\s\\S]*?```\\n(?<p>[\\s\\S]*?)\\n```") | .p) // null),
            comment: ($b | strip),
            replies: [ $c[1:][] | { author: .author.login, body: (.body | strip | .[0:1500]) } ],
            replies_truncated: (($c | length) == 50)
          } ]'
    ;;

  review)
    latest_review "$1" | body_text
    ;;

  wait)
    # Waits until CodeRabbit has reviewed the current head: its check run on the head
    # commit is "completed". The check run is the only signal that also covers a review
    # with no new finding (no review event is submitted then). A completed check is not
    # a successful review: failure, cancelled, timed_out or skipped exit with 3.
    # A check still "missing" MISSING_MIN minutes after the head was first seen means
    # CodeRabbit did not pick the commit up (paused, outage): exit 8 early so the skill
    # can post "@coderabbitai review" instead of waiting for the full timeout.
    pr="$1"; timeout_min="${2:-30}"; missing_min="${MISSING_MIN:-5}"
    deadline=$(( $(date +%s) + timeout_min * 60 ))
    seen_sha=""; seen_at=0
    while :; do
      try_read head_status "$pr" || continue
      sha=$(jq -r .head <<<"$READ"); st=$(jq -c .coderabbit <<<"$READ")
      if [[ "$sha" != "$seen_sha" ]]; then seen_sha="$sha"; seen_at=$(date +%s); fi
      if [[ "$(jq -r .status <<<"$st")" == "missing" ]] &&
         (( $(date +%s) - seen_at >= missing_min * 60 )); then
        jq -n --arg sha "$sha" --argjson st "$st" '{head: $sha, coderabbit: $st, missing: true}'
        exit 8
      fi
      if [[ "$(jq -r .status <<<"$st")" == "completed" ]]; then
        jq -n --arg sha "$sha" --argjson st "$st" '{head: $sha, coderabbit: $st}'
        [[ "$(jq -r .conclusion <<<"$st")" == "success" ]] && exit 0
        exit 3
      fi
      if (( $(date +%s) >= deadline )); then
        jq -n --arg sha "$sha" --argjson st "$st" '{head: $sha, coderabbit: $st, timeout: true}'
        exit 8
      fi
      sleep 30
    done
    ;;

  wait-replies)
    # For rounds with replies but no push: no check run starts, so wait for CodeRabbit's
    # chat answers instead (chat.auto_reply: true). Only blocking threads are awaited: a
    # Minor thread never holds the loop.
    pr="$1"; timeout_min="${2:-15}"
    deadline=$(( $(date +%s) + timeout_min * 60 ))
    while :; do
      try_read "$0" threads "$pr" || continue
      pending=$(jq --arg bot "$BOT_GQL" \
        '[.[] | select(.last_author != $bot)
              | select(.severity == "Critical" or .severity == "Major" or .severity == "unknown")
              | .thread_id]' <<<"$READ")
      if [[ "$(jq length <<<"$pending")" == "0" ]]; then
        echo '{"pending": []}'; exit 0
      fi
      if (( $(date +%s) >= deadline )); then
        jq -n --argjson p "$pending" '{pending: $p, timeout: true}'; exit 8
      fi
      sleep 30
    done
    ;;

  reply)
    thread="$1"; body_file="$2"
    gh api graphql -F thread="$thread" -F body=@"$body_file" -f query='
      mutation($thread: ID!, $body: String!) {
        addPullRequestReviewThreadReply(input: {pullRequestReviewThreadId: $thread, body: $body}) {
          comment { url }
        }
      }' --jq .data.addPullRequestReviewThreadReply.comment.url
    ;;

  resolve)
    thread="$1"
    gh api graphql -F thread="$thread" -f query='
      mutation($thread: ID!) {
        resolveReviewThread(input: {threadId: $thread}) { thread { isResolved } }
      }' --jq .data.resolveReviewThread.thread.isResolved
    ;;

  --self-test) self_test ;;

  *)
    sed -n '2,/^set -euo/p' "$0" | sed '$d'; exit 2
    ;;
esac
