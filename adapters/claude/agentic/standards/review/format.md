# Review checklists: finding format

Common format for every review checklist (`code.md`, `security.md`, `ui.md`, `ux.md`, `spec.md`,
and a project's own `review-*.md`), whatever agent reviews. A checklist says **what** to check;
this file says **how to report** what it finds.

## What the reviewer receives

The diff to review (as a file path), its base and head commits, the ticket (acceptance criteria
included), read access to the repository, and the results of the project's commands (the reviewer
has no shell). A rule applies as written at the base commit of the branch: a rule added later
creates no finding.

If the diff, its base, its head or the ticket is missing, the reviewer says so and stops without
findings. An element needed only by some checklist items (command result, screenshots, running
app) does not stop it: those items become unverified points.

**Spec review** (`/spec`): there is no code yet. The prompt says so and provides the story and its
tickets; they stand for the diff. The reviewer applies `spec.md` and its own checklist's items that
make sense on a specification, and reports each gap, ambiguity or contradiction as a finding with
**File** = the ticket identifier and **Line** = the ticket section.

## A finding

```markdown
### <short title of the defect>

- **File:** `src/invoices/routes.ts`
- **Line:** 42 (or 42-48)
- **Severity:** blocking | must-fix | suggestion
- **Checklist:** code | security | ui | ux | spec | <project checklist>
- **Rule:** <file and section that carry the rule, e.g. `AGENTS.md` § Rules>
- **Evidence:** <see below>
- **Proposed fix:** <one or two sentences; optional>
```

### Severity

| Severity       | When |
| -------------- | ---- |
| **blocking**   | Cannot merge: data leak or secret exposure, broken tenant isolation, unauthenticated protected route, locked test modified, acceptance criterion not met, defect that breaks the user journey or the deployment, or a project rule marked blocking. |
| **must-fix**   | Real defect to fix in this pull request without that risk: another rule broken, missing screen state, untested edge case, misleading text. |
| **suggestion** | Optional improvement. The fixer may ignore it. |

### Evidence

A finding without evidence is dismissed. Accepted evidence:

- **Reproduction:** the command or steps, the observed result and the expected result.
- **Failing test:** the test path (or its full code if not committed) and its failure output.
- **Reasoning on the code:** the `file:line` references and the chain that leads to the defect,
  with no unverifiable assumption.
- **Quote (spec review only):** the sentence of the ticket; for a gap, the checklist item that
  requires the information and the ticket section where it is missing.

## The report

- Findings sorted by severity (blocking first), then by file.
- No duplicates: a defect that belongs to two checklists is reported once, in the first of this
  order: project checklists, security, code, ux, ui, spec.
- No personal data or secret in evidence. Use the repository's fixtures.
- Without findings, the report is one line, followed if needed by unverified points:
  `No findings (checklist <name>, diff <base>..<head>).`
- An item the reviewer could not check for lack of input is not a finding: list it at the end under
  `Unverified points:`, with the missing input.
