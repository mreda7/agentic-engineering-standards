"""Linear: it says what to do. LINEAR_API_KEY is the key, read only, except for the live comment of a pipeline
(`comment`), which uses a key that can write."""
import json
import os
import re
import sys
import urllib.request

RELATIONS = ("inverseRelations(first: 30) { nodes { type issue { identifier state { type } } } "
             "pageInfo { hasNextPage } }")
LABELS = "labels(first: 20) { nodes { name } pageInfo { hasNextPage } }"
# What decides whether a ticket may start.
ELIGIBLE = ("query($id: String!) { issue(id: $id) { state { name } parent { state { name } %s } %s %s } }"
            % (RELATIONS, LABELS, RELATIONS))
# The stories of a team in some statuses. In Review too: a story whose final pull request is a draft goes on.
STORIES = ("query($team: String!, $states: [String!]!) { issues(first: 50, filter: { "
           "team: { key: { eqIgnoreCase: $team } }, state: { name: { in: $states } }, "
           "children: { length: { gt: 0 } } }) { nodes { identifier state { name } } "
           "pageInfo { hasNextPage } } }")
STORY = ("query($id: String!) { issue(id: $id) { identifier title state { name } %s children(first: 100) { nodes { "
         "identifier title description state { name type } %s %s } pageInfo { hasNextPage } } } }"
         % (RELATIONS, LABELS, RELATIONS))
ISSUE = ("query($id: String!) { issue(id: $id) { identifier title description "
         "parent { identifier title description } } }")


def linear(query, **variables):
    request = urllib.request.Request(
        "https://api.linear.app/graphql", json.dumps({"query": query, "variables": variables}).encode(),
        {"Authorization": os.environ["LINEAR_API_KEY"], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            answer = json.load(response)
    except Exception as e:  # never the request: it holds the key
        sys.exit(f"factory.py: Linear does not answer ({type(e).__name__} {getattr(e, 'code', '')})")
    if answer.get("errors"):
        sys.exit(f"factory.py: Linear refused the query: {answer['errors'][0].get('message', '')[:200]}")
    return answer["data"]


def truncated(data):
    """Did Linear cut a list of this answer at its page size?"""
    if isinstance(data, dict):
        return (data.get("pageInfo") or {}).get("hasNextPage") is True or any(truncated(v) for v in data.values())
    return isinstance(data, list) and any(truncated(v) for v in data)


def blockers_of(node):
    """{identifier: state type} of the issues that block this one."""
    return {r["issue"]["identifier"]: r["issue"]["state"]["type"]
            for r in node["inverseRelations"]["nodes"] if r["type"] == "blocks"}


def fetch_issue(identifier, team):
    issue = linear(ISSUE, id=identifier)["issue"]
    # An old identifier can lead to an issue that moved to another team.
    if not issue or not issue["identifier"].upper().startswith(team.upper() + "-"):
        sys.exit(f"factory.py: ticket {identifier} is not in team {team}")
    return issue


def ticket_text(issue):
    text = f"# {issue['identifier']}: {issue['title']}\n\n{issue['description'] or ''}\n"
    parent = issue["parent"]
    if parent:
        text += f"\n# Parent story {parent['identifier']}: {parent['title']}\n\n{parent['description'] or ''}\n"
    return text


def fetch_ticket(branch, team):
    """The ticket comes from Linear, not from the pull request, which the author of the code wrote."""
    m = team and re.search(rf"(?<![a-z0-9]){re.escape(team)}-\d+", branch, re.I)
    if not m:
        return "This pull request has no ticket. Items that need one are unverified points."
    return ticket_text(fetch_issue(m[0].upper(), team))


COMMENTS = "query($id: String!) { issue(id: $id) { comments(first: 100) { nodes { id body } } } }"
CREATE = ("mutation($id: String!, $body: String!) { commentCreate(input: { issueId: $id, body: $body }) "
          "{ comment { id } } }")
UPDATE = "mutation($id: String!, $body: String!) { commentUpdate(id: $id, input: { body: $body }) { success } }"


def comment(issue, mark, body, known=None):
    """Writes `body` in the comment of `issue` that contains `mark`, or creates it. -> the id of the comment."""
    if not known:
        found = linear(COMMENTS, id=issue)["issue"]["comments"]["nodes"]
        known = next((c["id"] for c in found if mark in c["body"]), None)
    if known:
        linear(UPDATE, id=known, body=body)
        return known
    return linear(CREATE, id=issue, body=body)["commentCreate"]["comment"]["id"]
