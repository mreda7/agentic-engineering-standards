# Agent identity

Autonomous runs act on GitHub as a GitHub App, not as a person.

## Why

- **Short-lived credentials:** an installation token expires after one hour. A leaked token has a
  short life.
- **Small blast radius:** the App is installed on chosen repositories only, with only the
  permissions it needs.
- **Clear provenance:** commits, pull requests and comments by the agent show the App as author,
  distinct from the human who reviews and merges.

## Setup (once per GitHub account or organization)

1. GitHub → Settings → Developer settings → GitHub Apps → New GitHub App.
   - Name: for example `<owner>-agent`. Webhook: inactive.
   - Repository permissions: Contents read and write, Pull requests read and write, Issues read
     and write, Checks read, Metadata read, and Actions read (read and write with the CI review, to run
     it again). Nothing else.
2. Generate a private key and store it outside any repository (for example
   `~/.config/agentic/<app>.pem`, mode `600`).
3. Install the App on the repositories agents work on, and note the installation id.
4. Export, in the shell profile or the CI secrets:

   ```bash
   export AGENTIC_GH_APP_ID=<app id>
   export AGENTIC_GH_APP_INSTALLATION_ID=<installation id>
   export AGENTIC_GH_APP_KEY_FILE=~/.config/agentic/<app>.pem
   ```

## How runs use it

`scripts/run-agent.sh` calls `scripts/gh-app-token.sh` when these variables are set. It mints an
installation token, passes it to the run as `GH_TOKEN` (used by `gh` and by Git through
`gh auth git-credential`), and sets the commit author to the App's bot account. Without these
variables, the run uses the current `gh` login and the trace records `identity: user`.

The App cannot merge into the default branch: `scripts/guard.sh` refuses it locally, and branch
protection, when available, should require a human review.
