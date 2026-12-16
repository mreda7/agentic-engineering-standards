# Review checklist: PRD

Review of a PRD written by a human, with the screens of the app to build, before it becomes a plan
(`/plan-prd`). The goal is a PRD that can be split into stories and tickets without guessing the
product intent. The reviewer takes the place of a Staff Product Manager and architect. Finding
format: `format.md` § PRD review.

## Read first

- The PRD in full, and every screen.
- The root `AGENTS.md`, and the existing product documents and PRDs.
- `planning.md` § PRD (what the final PRD contains), `delivery.md` and `autonomy.md`.
- The code and existing milestones and issues the PRD extends, if any.

## Check

Product:

1. **Problem and users:** the problem, who has it and the expected result are explicit; success is
   measurable.
2. **Scope:** what is in, what is out, and what the first usable version contains; each feature
   serves the stated problem; nothing essential to the journey is missing (sign-up, recovery,
   administration, deletion), as it applies.
3. **Requirements:** each one is testable and unambiguous, with its edge and error cases; no two
   requirements contradict each other.
4. **Business rules:** calculations, limits, roles and permissions are explicit; a value that comes
   from a regulation, a contract or a third-party API has its source.

PRD against screens:

5. **Coverage:** each screen maps to a requirement, and each requirement with an interface maps to a
   screen; list both kinds of gap.
6. **Agreement:** fields, actions, labels, roles and flow are the same in the text and the screens.
   When they disagree, the text wins on behavior, rules and scope, and the screens win on layout
   and displayed content; report the disagreement in every case.
7. **Journey and states:** every screen has an entry point and an exit; the loading, empty, error
   and success states the screens do not show are listed.

Architecture:

8. **Data and integrations:** the main entities, their relations and life cycle can be deduced;
   external services and their failure modes are named.
9. **Non-functional requirements:** authentication, authorization and tenant isolation, personal
   data, performance, accessibility, languages, as they apply.
10. **Feasibility:** consistent with the project's stack, rules and existing code; risky or unknown
    points are named; deterministic logic is separate from any AI component.
11. **Split:** the scope can be delivered in milestones that are each usable, foundations first.
    What only the hosted environments or the launch need is in the launch milestone, last
    (`planning.md` § PRD), and no other ticket waits for it.

## Out of this checklist

The specification of each ticket: `spec.md`, applied later by `/spec`. The visual quality of the
screens: `ui.md`.
