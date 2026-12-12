#!/usr/bin/env bash
# Deterministic GitHub plumbing for the /coderabbit command.
# The agent does the judgment (is the finding valid? how to fix it?); this script only
# fetches, waits, replies and resolves, and returns compact JSON instead of raw HTML.
#
# Usage:
#   coderabbit.sh state   <pr>                 PR head, review decision, CodeRabbit check, latest review
#                                              and clean_on_head (the loop's stop and merge criterion)
#   coderabbit.sh threads <pr>                 unresolved CodeRabbit threads, as JSON
#   coderabbit.sh review  <pr>                 nitpick / outside-diff sections of the latest review
#   coderabbit.sh wait    <pr> [timeout_min]   block until CodeRabbit has reviewed the PR head
#                                              exit 0: check succeeded, 3: check completed
#                                              without success, 8: timeout, or no check
#                                              on the head after MISSING_MIN minutes
#   coderabbit.sh wait-replies <pr> [timeout_min]  block until CodeRabbit has answered every
#                                              open thread whose last comment is ours (0), or 8
#   coderabbit.sh reply   <thread_id> <body_file>
#   coderabbit.sh resolve <thread_id>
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

# Latest review by CodeRabbit across all pages, or null when it has not reviewed yet.
latest_review() {
  gh api "repos/$(repo)/pulls/$1/reviews" --paginate --slurp |
    jq --arg bot "$BOT_REST" \
      '[.[][] | select(.user.login == $bot)] | last
       | if . == null then null else {author: .user.login, commit: .commit_id, state, body} end'
}

case "$cmd" in
  state)
    pr="$1"
    info=$(gh pr view "$pr" --json headRefOid,reviewDecision,state,url)
    sha=$(jq -r .headRefOid <<<"$info")
    # reviewDecision is the PR-level decision (a human approval counts too):
    # coderabbit_review says what CodeRabbit itself decided last, and on which commit.
    # reviewed_on_head: CodeRabbit's check run on the current head completed successfully.
    # It proves the head was reviewed, including an incremental review that posts no new
    # review on that commit.
    # blocking_threads: unresolved CodeRabbit threads rated Critical or Major, or whose
    # severity could not be parsed ("unknown", counted as blocking until checked by hand).
    # blocking_review_findings: Critical or Major findings that CodeRabbit lists only in the
    # body of its latest review ("Additional comments", formerly "Outside diff range"),
    # which create no thread. Taken from the latest review whatever commit it reviewed
    # (from_commit): an incremental review with no new finding posts no review, so an
    # older finding is never dropped silently. They have no thread to reply to or resolve:
    # /coderabbit records an explicit disposition for each (fixed on the head, or a human
    # decision).
    # clean_on_head: reviewed_on_head, no blocking thread and no blocking review finding.
    # It is the mechanical part of the /coderabbit stop criterion and of the merge
    # criterion; an approval is not required.
    # approved_on_head: CodeRabbit's latest decision is an approval and the head was
    # reviewed. Informational only.
    jq --argjson st "$(status_of "$sha")" --argjson rv "$(latest_review "$pr")" \
       --argjson th "$("$0" threads "$pr")" \
      '($st.status == "completed" and $st.conclusion == "success") as $reviewed
       | [ $th[] | select(.severity == "Critical" or .severity == "Major" or .severity == "unknown")
           | {thread_id, severity, path, line, url} ] as $blocking
       | (if $rv != null then
            [ ($rv.body // "")
              | scan("`(?<l>[0-9]+(?:-[0-9]+)?)`: \\*\\*<picture>(?:(?!</picture>)[\\s\\S])*</picture> (?<s>Critical|Major)\\*\\*[\\s\\S]*?\\n\\*\\*(?<t>[^*\\n]+)\\*\\*")
              | {lines: .[0], severity: .[1], title: .[2], from_commit: $rv.commit} ]
          else [] end) as $body_blocking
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
    # Findings that are not threads: nitpicks, additional comments (outside the diff
    # range) and duplicates, listed in the body of the latest CodeRabbit review.
    pr="$1"
    latest_review "$pr" |
      jq -r '
        if . == null then "(no CodeRabbit review yet)" else
        "author: \(.author)  commit: \(.commit)  state: \(.state)",
        ((.body // "") | gsub("<!--[\\s\\S]*?-->"; "") | gsub("<[^>]+>"; "")
         | [ scan("(?s)((?:Nitpick comments|Additional comments|Outside diff range comments|Duplicate comments)[^\n]*\n.*?)(?=\n(?:Nitpick comments|Additional comments|Outside diff range comments|Duplicate comments|Review details)|$)") | .[0] ]
         | if length == 0 then "(no nitpick / outside-diff sections)" else join("\n\n") end)
        end'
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
      sha=$(gh pr view "$pr" --json headRefOid --jq .headRefOid)
      st=$(status_of "$sha")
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
      pending=$("$0" threads "$pr" | jq --arg bot "$BOT_GQL" \
        '[.[] | select(.last_author != $bot)
              | select(.severity == "Critical" or .severity == "Major" or .severity == "unknown")
              | .thread_id]')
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

  *)
    sed -n '2,/^set -euo/p' "$0" | sed '$d'; exit 2
    ;;
esac
