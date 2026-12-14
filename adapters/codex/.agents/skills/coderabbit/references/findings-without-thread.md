# /coderabbit: findings without a thread

CodeRabbit lists some findings only in the body of its review (`coderabbit.sh review`). The blocking ones are
in `blocking_review_findings` (`coderabbit.sh state`). Triage them like threads, with these differences.

## Answering

There is no thread to answer in. Write each decision (fixed, disputed with its evidence, tracked) in the
**Review** section of the pull request description, and in the report:
read it with `gh pr view <pr> --json body`, change only that section, and write it back with
`gh pr edit <pr> --body-file <file>`.

## A finding that stays after its fix

CodeRabbit posts no new review when it finds nothing new, so a fixed finding can stay listed and keep
`clean_on_head` false. The outcome is still a **success** when all of this is true:

- `reviewed_on_head` is true and `blocking_threads` is empty;
- each finding left comes from an older commit (`from_commit` is not the head);
- you checked in the current code that it is **already fixed**, and its fixing sha is in the description.

Any other finding keeps blocking.
