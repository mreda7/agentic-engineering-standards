# Review checklist: spec

Review of a story and its tickets, or of a standalone ticket, before implementation (`/spec`). The
goal is a specification that an implementation session can deliver without deciding anything on
its own. Finding format: `format.md` § Spec review.

## Read first

- The story and all its tickets (or the standalone ticket), with their relations and statuses.
- The root `AGENTS.md` and the `AGENTS.md` of the directories the tickets will touch.
- `delivery.md` (units of work, size, splitting, tests first, locked tests) and `autonomy.md`.
- The code the tickets will change or extend: the closest existing feature is the reference.
- The locked tests already in the repository (`delivery.md` § Locked tests), and the specs of the
  stories that wrote them.

## Check

1. **Acceptance criteria:** each ticket has testable criteria, written as Given / When / Then,
   covering the nominal case, edge cases (empty, zero, limits, duplicates) and error cases.
2. **Data contracts:** inputs, outputs, formats, validation rules, and error codes are explicit, and
   consistent with existing contracts.
3. **States and journeys:** for a screen, the loading, empty, error and success states, and where
   the user comes from and goes next.
4. **Non-functional requirements:** authentication, authorization and tenant isolation, personal
   data handling, performance limits, accessibility, as they apply.
5. **Expected tests:** each ticket lists its expected tests (unit, integration, end-to-end), aligned
   with its criteria. A story with a user journey has one end-to-end acceptance test ticket, first,
   which the other tickets do not modify (`delivery.md` § Locked tests).
6. **Split:** each ticket fits the size rule and the splitting rules (`delivery.md` § Size,
   § Splitting); tickets that share files or depend on each other have
   explicit "blocked by" relations; contract and migration tickets come before their consumers; no
   gap (a criterion no ticket delivers) and no overlap (two tickets changing the same behavior).
   A dependency on another story is a relation between the two stories, not between their tickets:
   a ticket is done once merged into its story branch, before its code reaches the default branch.
7. **Out of scope:** what is deliberately excluded is written down.
8. **Consistency:** no contradiction with the `AGENTS.md` rules, the existing code, or another
   ticket. A contradiction that no convention resolves is a blocking case (`autonomy.md`, case 3).
9. **Values from outside:** any value that comes from a regulation, a contract or a third-party
   API has its source (link) and date of verification.
10. **Human-written criteria:** never removed or contradicted. The spec completes, clarifies and
    marks its additions.
11. **Locked tests of earlier stories:** no ticket changes a behavior that a locked test already in
    the repository (or written by a story not yet merged) asserts. When the story does change it on
    purpose, the spec names the ticket that changes the behavior and, in that ticket, the locked
    file, the assertions to update and their new expectation. Only that ticket may update them, in
    its own commit (`delivery.md` § Locked tests). A change left unnamed blocks the ticket at
    implementation (`autonomy.md`, case 4): it is a gap.
12. **Existing UI** (`existingUi` in `agentic.config.json`): a ticket on an existing screen names its
    file, and its criteria say what changes on screen; no ticket builds an existing screen again. A
    criterion that names a test **planned for removal** is allowed only for the Foundation visual
    check (`/plan-prd`, reference `existing-ui.md`); on any other test, it is a blocking finding.

## Out of this checklist

Code quality and security of an implementation: `code.md` and `security.md` (they may also review
the spec on request).
