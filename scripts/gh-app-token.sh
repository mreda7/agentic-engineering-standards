#!/usr/bin/env bash
# Mints a GitHub App installation token for an agent run (standards/identity.md).
# Prints the token on stdout; it expires after one hour.
#
# Requires: AGENTIC_GH_APP_ID, AGENTIC_GH_APP_INSTALLATION_ID, AGENTIC_GH_APP_KEY_FILE.
# Usage:
#   gh-app-token.sh           print an installation token
#   gh-app-token.sh --slug    print the App's slug (for the bot commit author)
set -euo pipefail

: "${AGENTIC_GH_APP_ID:?AGENTIC_GH_APP_ID is not set}"
: "${AGENTIC_GH_APP_INSTALLATION_ID:?AGENTIC_GH_APP_INSTALLATION_ID is not set}"
: "${AGENTIC_GH_APP_KEY_FILE:?AGENTIC_GH_APP_KEY_FILE is not set}"
key="${AGENTIC_GH_APP_KEY_FILE/#\~/$HOME}"
[[ -r "$key" ]] || { echo "gh-app-token: cannot read the private key file" >&2; exit 1; }

b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }

now=$(date +%s)
header=$(printf '%s' '{"alg":"RS256","typ":"JWT"}' | b64url)
# Issued 60 s in the past to absorb clock drift; GitHub accepts at most 10 minutes.
payload=$(printf '{"iat":%d,"exp":%d,"iss":"%s"}' "$((now - 60))" "$((now + 540))" "$AGENTIC_GH_APP_ID" | b64url)
signature=$(printf '%s.%s' "$header" "$payload" | openssl dgst -sha256 -sign "$key" -binary | b64url)
jwt="$header.$payload.$signature"

api() {
  curl -fsS -X "$1" -H "Authorization: Bearer $jwt" -H "Accept: application/vnd.github+json" \
    -H "X-GitHub-Api-Version: 2022-11-28" "https://api.github.com$2"
}

if [[ "${1:-}" == "--slug" ]]; then
  api GET /app | jq -r .slug
else
  api POST "/app/installations/$AGENTIC_GH_APP_INSTALLATION_ID/access_tokens" | jq -r .token
fi
