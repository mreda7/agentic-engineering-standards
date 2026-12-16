# Review checklist: UI

Review of any diff that changes a screen: components, pages, styles, or user-facing text files.
Finding format: `format.md`. The visual rules are in the design system file named in the project's
`AGENTS.md` § UI, which prevails.

## Read first

- The design system file, starting with its principles.
- The `AGENTS.md` of the front-end directory.
- The screenshots attached to the pull request (light and dark, desktop and mobile when the
  project supports them), or the preview URL.

## Check

1. **Tokens:** no raw colors or arbitrary values where the design system defines tokens; dark mode
   works through tokens only.
2. **Typography and layout:** the type scale and spacing grid of the design system.
3. **Components:** the project's component library is used as documented; shared components are
   not modified for a single screen.
4. **Responsive:** the screen stays usable from the smallest supported width to desktop, without
   truncated text; only a table may scroll horizontally, never the page.
5. **Accessibility:** a label for each field, an accessible name for each icon button, visible
   focus, status never carried by color alone; the automated accessibility check passes.
6. **Consistency:** the screen looks like the project's reference screens; a new pattern is added
   to the design system in the same pull request.
7. **Existing UI** (`existingUi`): each screen of the head matches its screenshot at the base of the
   pull request, except for what the ticket asks; any other visual change is a finding.

## Out of this checklist

Journeys, states and texts: `ux.md`. Component structure and data fetching: `code.md`.
