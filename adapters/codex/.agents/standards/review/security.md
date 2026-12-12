# Review checklist: security

Review of any diff that touches an API, authentication or sessions, data storage, logging or error
reporting, server-side actions, or configuration (CI, environment variables, dependencies). Finding
format: `format.md`. A finding that exposes data, a secret or another tenant is **blocking**.

## Read first

- The root `AGENTS.md` § Rules and the `AGENTS.md` of each touched directory.
- `guardrails.md` § Untrusted content and § Secrets.

## Check

1. **Authentication:** every protected route or action checks the session; no new route is public
   by mistake (for example by being mounted outside the protected router).
2. **Authorization and tenant isolation:** the tenant or owner identifier comes from the session
   only, never from the body, query or a header; another tenant's resource answers like a missing
   one. Every new route that reads or writes tenant data has an isolation test.
3. **Public routes:** responses do not reveal whether an account, email or resource exists.
4. **Personal and sensitive data:** follow each sensitive value from input to every output: it
   never reaches a log, an error message returned to the client, or error reporting.
5. **Secrets:** no key, password or credentialed URL in code, tests, fixtures or workflows; secrets
   stay server-side. Tests never inherit a real secret from the shell that would call a real
   service.
6. **Input validation:** every input is validated by a schema before use; no query built by string
   concatenation; no shell command built from input.
7. **Dependencies:** a new dependency is maintained, pinned by the lockfile, and needed.
8. **Fixtures:** no real personal data in tests or fixtures.
9. **Untrusted content:** a tool or script that executes, or interpolates into a command, the text
   of a review comment, ticket or external page is a finding.

## Out of this checklist

General route and test shape: `code.md`.
