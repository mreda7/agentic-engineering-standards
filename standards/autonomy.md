# Autonomy

Agents run to completion without interrupting a human. They never wait for an answer in the middle
of a task: they decide, record the decision, and keep going. They stop only for a blocking case of
the closed list below. One stop is planned: a local PRD is validated by a human before it becomes
tickets (`planning.md` § Local PRD). The run ends there; it is not a blocking case.

## Default rule: decide, record, continue

When a specification is ambiguous, incomplete or contradictory, pick the most idiomatic option for
the repository and continue. "Most idiomatic" means, in this order:

1. what the project's `AGENTS.md` files and these standards say;
2. what the existing code already does in the same situation (the closest similar file wins);
3. the documented convention of the framework or library in use;
4. the smallest, most reversible option.

Record every such decision as an assumption (below). An assumption is never a reason to stop.

## Assumptions

Each assumption goes in the `## Assumptions` section of the ticket (written by `/spec`) and of the
pull request (written by the factory), as one table row:

| Ambiguity | Choice | Why it is idiomatic (file or rule) | How to reverse it |
| --------- | ------ | ---------------------------------- | ----------------- |

- **Ambiguity:** the question, in one sentence.
- **Choice:** what the agent did.
- **Why:** the file, rule or existing code that makes this choice the conventional one.
- **How to reverse it:** the change a reviewer would make to pick the other option.

A pull request without assumptions keeps the section with the line `None.` The CI template
(`templates/github/workflows/agentic-pr-checks.yml`) fails an agent pull request that lacks it.

## Blocking cases (closed list)

An agent stops only in these cases. Anything not on this list is decided by an assumption.

1. **Missing access:** a secret, a credential, or a permission on a service is missing.
2. **Irreversible or high-risk action:**
   - a destructive database migration (data loss: dropping a table or column, truncating, a type
     change that loses data);
   - rewriting published history (`git push --force`, rebasing a pushed branch);
   - merging into the default branch, or deploying to production;
   - deleting a resource (repository, branch with unmerged work, cloud resource, tracker issue);
   - spending money or sending a message outside the team (email, customer, public post).
3. **Missing or contradictory input:** the ticket does not exist, or two sources of truth disagree
   and no convention breaks the tie.
4. **Locked artifact that looks wrong:** a locked acceptance test or a reference case appears
   incorrect. The agent never edits the test that judges its own work (`delivery.md` § Locked
   tests). A reviewer reports it as blocking; in the factory, it is listed in the decisions of the final
   pull request, which merges anyway (`docs/factory.md` § Final pull request).
5. **Broken environment:** a tool or service is still unavailable after the retries a skill allows, or a
   check is still red after the fix attempts it allows. A blocking finding still there after its fixes is not a
   block: the reviewer keeps or removes it, and a kept one is listed in the decisions of the final pull request
   (`docs/factory.md` § Limits).

A project may add cases to this list in its `AGENTS.md` (section `Extra blocking cases`), never
remove one.

## How to block

Blocking ends the run cleanly; it never waits for an answer.

1. Leave a resumable state: commit work in progress on the ticket branch and push it (never to the
   default branch); open the pull request as a draft if one is due.
2. Leave the ticket status unchanged, or as it was before the run.
3. End with a report whose first line is `BLOCKED: <case number and name>`, followed by the precise
   question, the options considered, and the recommended option.
4. Post the same report as a comment on the ticket and, if it exists, on the pull request.

## What is not a blocking case

- Choosing between two reasonable designs, names, or libraries already used in the repository.
- A ticket larger than the size rule: split it or justify the size in the pull request.
- A review finding that asks for a product, architecture or security choice: take the most
  conservative option compatible with the rules and record it as an assumption.
- Visual validation of a screen: attach the screenshots to the pull request.
- A flaky or failing check that the skill's retry rules cover.

Human review happens on what the agent delivers (the pull request), not during the run. An agent never merges
into the default branch: a human does, or, for a factory story, GitHub once its required checks pass.
