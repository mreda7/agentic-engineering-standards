# Planning

How a product need becomes a PRD, then milestones, stories and tickets in the tracker. Applied by
`/discovery` (starts from an idea) and `/plan-prd` (starts from a PRD and screens supplied by a
human).

## Rules

- Never ask the user. Ambiguity → assumption, recorded in the PRD's `## Assumptions` section
  (`autonomy.md`).
- Human review happens on the PRD pull request, or on the file itself for a local PRD (§ Local PRD).
  Tickets are created in `backlog`: nothing is implemented before `/spec` makes them ready, and a
  human can still edit them.
- Never rewrite or reopen a `done` ticket: changes to delivered work become follow-up tickets.

## PRD

1. Pick a short kebab-case slug. The PRD is `docs/prd-<slug>.md`. If the need already has a PRD, on
   the default branch, on the branch of an open pull request or in the user's checkout
   (`docs/prd-*`; use `ls`, since some search tools skip the files Git ignores), keep its slug and
   update that PRD, in its most recent version, instead of creating another.
2. Read the existing product documents, PRDs and the code, and the Linear project's milestones
   (`list_milestones`) and issues (`list_issues`), so that numbering and scope continue the
   existing plan. A PRD that another one declares superseded (`Supersedes:` line), or
   whose status is `superseded`, is history, not a source of scope, unless it is the input of the
   run.
3. Content: problem, users, scope and non-goals, milestones, stories with measurable
   acceptance criteria, and for each story its tickets: one ticket = one pull request within the
   size rule and cut by the splitting rules (`delivery.md` § Size, § Splitting), with testable criteria and expected tests (never a separate
   "tests" ticket), plus one end-to-end acceptance test ticket first for each story with a user
   journey. Mark dependencies between tickets. Separate deterministic logic from any AI component,
   and give AI components their evaluation tests. End with `## Assumptions` (table of
   `autonomy.md`).

   A project that starts from a UI prototype (`existingUi` in `agentic.config.json`) has a first milestone,
   `Foundation`, which brings its code to the standards before any story (`/plan-prd`,
   `references/existing-ui.md`).

   What only the hosted environments or the launch need goes to the **launch milestone**, the last
   one: accounts with a provider, hosted secrets, domain and email sending, production settings,
   live payments, checks on preview, production or real devices. Its name is
   `factory.launchMilestone` of `agentic.config.json`, else `Public launch`. These are `human`
   tickets outside any story, and no ticket of another milestone waits for them: the code calls
   external services through an adapter with a simulated provider, locally and in CI, and its
   tickets say so. Development never waits for a human; the launch waits for this milestone.
4. Before the first commit, switch to the PRD branch:
   - look first for an open pull request among all the branches of this PRD: `docs/prd-<slug>` and
     its numbered variants (`docs/prd-<slug>-2`…). One is open: check out its branch, up to date
     with its remote, and update that pull request; never recreate the branch. Several are open:
     take the most recent;
   - none is open: create `docs/prd-<slug>` from the up-to-date default branch, or the first unused
     numbered variant if that name is taken.

   Never stash, discard or commit the user's other changes: if they prevent switching, work in a
   separate Git worktree.
5. Commit (`docs(prd): add <slug> PRD`, or `update`), push, and open the pull request to the default
   branch, or update its description. The description has the PRD summary and a section titled
   exactly `## Assumptions` (the table of `autonomy.md`, or `None.`), which CI checks. Never merge it.

## Local PRD

A PRD is local when `/plan-prd` writes it, or when Git ignores its path
(`git check-ignore -q docs/prd-<slug>.md`). Items 4 and 5 of § PRD do not apply: write the file in
the user's checkout, with no branch, commit or pull request, and never force-add it. Then:

- Under the title, a line `Status: awaiting validation`. Writing or changing the PRD sets it back to
  that value, except when adding Linear identifiers; the human's explicit validation changes it to
  `Status: validated (<date>)`. Once everything is created in Linear and the identifiers are in the
  file, it becomes `Status: planned (<date>)`: a PRD left at `validated` is an interrupted plan, to
  resume.
- Nothing is created in Linear before that validation. The run ends there, with a report whose first
  line is `AWAITING VALIDATION: <path of the PRD>`; the Linear plan is a later run,
  or the rest of the same conversation.
- The file has no history: when you remove an item that has a Linear identifier, record it in
  `## Assumptions` so that it can be reported as an orphan.

## Linear

1. Match planned items to existing issues by their planning identifier, not by title; reuse and
   update those not `done`; create only what is missing (no duplicates).
2. Create milestones, then stories, then tickets (with `parentId`, milestone, criteria, expected
   tests, one label), all in the `backlog` status; then "blocked by" relations, blocking tickets
   first, using only identifiers Linear returned, never creating a cycle. A ticket of the launch
   milestone (§ PRD) has no `parentId`, and only other tickets of that milestone wait for it.
3. Write each Linear identifier in the PRD file as soon as Linear returns it, before creating the
   next item: an interrupted run then leaves no item the PRD does not know. Commit them together on
   the same pull request at the end, or before stopping if the creation is interrupted; a local PRD
   is not committed.
4. Look for orphans: milestones, stories and tickets that an earlier run created for this PRD (their
   identifiers are in an earlier version of the PRD, or they carry its planning identifiers) and
   that the PRD no longer contains. Never delete, close or move them: list those that are not
   `done` in the pull request, if there is one, and the report, for a human to decide.

## Report

The pull request link (or the path of a local PRD), the Linear project link, the issues created per
milestone, the orphans, the main assumptions, and the next step: `/spec <story>`, then moving the story to `Todo` starts the factory.
