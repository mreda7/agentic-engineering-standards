# Review checklist: UX

Review of any diff that changes a screen, and therefore a user journey. Finding format:
`format.md`. The reviewer takes the place of the persona the ticket or the product documents
describe.

## Read first

- The product vision or persona documents the project's `AGENTS.md` points to.
- The ticket and its story: the expected journey.
- The design system's principles, patterns and writing rules.
- The end-to-end test of the journey, and the screenshots or preview of the pull request.

## Check

1. **Journey:** the user reaches the result of the acceptance criteria without unnecessary steps;
   one screen, one task, one obvious primary action; dangerous actions are confirmed.
2. **States:** loading, empty (says what to do), error (useful message and a way to retry) and, for
   a form, validation errors at the right field.
3. **Errors:** every error the API can return for this journey has a translated message the user
   understands without technical jargon.
4. **Texts:** in the project's language and tone, short and concrete, consistent vocabulary; no
   domain term left unexplained where the user must decide.
5. **Trust:** the user knows what was saved and what remains to do (feedback after each action).
6. **Navigation:** the screen is reachable from the planned entry point, and going back does not
   lose input without warning.
7. **Existing UI** (`existingUi`): the journey and the texts of each screen stay as at the base of
   the pull request, except for what the ticket asks.

## Out of this checklist

Visual rendering: `ui.md`.
