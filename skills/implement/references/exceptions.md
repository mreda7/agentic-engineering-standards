# /implement: exceptions of Step 6

Read only the section of the script that surprised you.

## `deliver.sh wait`

- **Exit 8, checks still pending:** in a headless run (`AGENTIC_DEADLINE` is set), block (case 6).
  In an interactive one, go to the report without merging, and list the pending checks.
- **Exit 1, GitHub cannot be read:** it already tried twice: block (case 5).

## `deliver.sh session`

- **Exit 6, could not start:** it left no report, commit or edit. The state of both skills is on the pull
  request, so starting again is safe. Apply the skill ({{INVOKE:ci}} or {{INVOKE:coderabbit}}) in
  this session instead. For `coderabbit`, drive {{INVOKE:ci}} with it, and conclude only when both have
  finished on the same head.
- **Exit 4, budget exhausted:** block (case 6). Never start another session to go on.
- **Exit 3, blocked:** block with its question (`report`).
- **Exit 1, failed:** read its report and the `ci` field. If what it had to fix is fixed, go on as for exit 0.
  Otherwise block (case 5).
- **`head_after` is null:** GitHub could not be read, so the session may have pushed. Read the head before going
  on; if it moved, go on as for a session that pushed.
- **Exit 2, refused:** the checkout is dirty, or is not the head of the pull request. Commit, push or pull,
  then run it again.

What is still red after the rounds of `/ci` is a spent budget: block (case 6).

## `deliver.sh gate`

`reasons` says what is missing.

- **Conflict with the base:** merge `origin/<base>` into the ticket branch (a merge commit, never a
  rebase of pushed commits), then start again at Step 4.
- **CI or the CI review is not done on this head:** back to point 1 of Step 6.
- **The branch changes a workflow**, and nothing else is missing: block (case 2).
- **The checkout is not the head:** `git pull --ff-only`, then run it again.

## `/review`, when the gate is ready

- **A blocking finding is left open:** block (case 5).
- **The last review is incomplete** because of the time limit or another budget: block (case 6).
