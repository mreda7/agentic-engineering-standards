# Existing UI

Applies when `agentic.config.json` has `existingUi`: the repository is a UI prototype. The project keeps its
screens; the plan brings them to the standards, then wires them.

## Screens (Step 2, Inputs)

- Item 2: the screens are the routes of the app, read from its router. Images in the screens directory, if any, are
  extra references; none is not a gap.
- Item 3: open the files of the screens too. Prototypes hold literal data: a real email, phone or key makes the file
  withheld, as for an image.
- Item 5: each entry adds the route, the file of the screen, the components it uses, the data it shows and where it
  comes from (literal, mock file, API), the states the code has and those it lacks (loading, empty, error).
- Review: the reviewer gets the paths of these files in place of images.

## Plan (Step 2, Writing, and Step 4)

The first milestone, before every story, is `Foundation`. Its tickets, in this order:

1. **Checks:** the commands of `AGENTS.md` (typecheck, lint, format, unit tests) run and pass, with strict types, in
   the CI of the project. Skipped when they already do.
2. **Screen tour:** an end-to-end test that visits every route and takes its screenshots. It reads the routes from
   the router, and the values of route parameters from a fixtures file, so that a new screen joins the tour without
   a change to the test. The ticket declares it in `AGENTS.md` § Locked tests, as a reference case, and its command
   as `screen-tour` in § Commands. It also adds the **Foundation visual check**: outside the locked tests, each
   screen compared with its image at the start of the milestone (pixel comparison; dates, random data and animations
   frozen; a small tolerance for font rendering). Never skipped.
3. **Design tokens:** raw colors, fonts and radii move to the theme file. Criterion: the visual check stays green.
   Skipped when the screens already use tokens only.
4. **Mock data behind adapters:** each literal or mock source becomes an adapter with a simulated implementation, so
   that a story replaces it without touching the screen. Criterion: the visual check stays green. Skipped when there
   is none.
5. **End of the visual check:** its only criterion names the visual check as **planned for removal**, and the ticket
   deletes it. Never skipped. Write this criterion for no other test.
6. **Accessibility:** the screens meet the accessibility rule of `AGENTS.md`. Skipped when they already do.

Each ticket is blocked by the one before it.

## Stories

- A ticket on an existing screen names its file, and its criteria say what changes on screen. The layout and the
  texts of the prototype stay, unless the PRD says otherwise.
- A ticket replaces an adapter of ticket 4 by the real source: it names the adapter.
- A screen the PRD needs and the prototype lacks is built as without this mode. No ticket rebuilds an existing one.
