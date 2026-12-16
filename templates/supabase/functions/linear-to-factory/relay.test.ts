// Offline cases of relay.ts: node relay.test.ts (Node 22.6 or later) or deno test.
import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import { relay } from "./relay.ts";

const env = { LINEAR_WEBHOOK_SECRET: "s3cret", GITHUB_TOKEN: "t", GITHUB_REPO: "o/r" };
const now = 1_800_000_000_000;

function delivery(event: object, secret = env.LINEAR_WEBHOOK_SECRET) {
  const body = JSON.stringify({ webhookTimestamp: now, ...event });
  const sign = createHmac("sha256", secret).update(body).digest("hex");
  return new Request("https://x/functions/v1/linear-to-factory", {
    method: "POST", body, headers: { "Linear-Signature": sign },
  });
}

// Linear and GitHub as the relay reads them. `blocked`: the states of the issues that the moved issue blocks;
// `parent`: the state of its story, or null; `running`: the names of the runs of factory-story.yml still running;
// `down`: Linear fails.
type World = { blocked?: string[]; parent?: string | null; running?: string[]; down?: boolean };

async function run(request: Request, at = now, key = "", world: World = {}) {
  const { blocked = [], parent = null, running = [], down = false } = world;
  const calls: { url: string; body: string }[] = [];
  const call = async (url: string | URL | Request, init?: RequestInit) => {
    if (String(url).startsWith("https://api.linear.app/")) {
      if (down) return new Response("down", { status: 500 });
      const nodes = blocked.map((type) => ({ type: "blocks", relatedIssue: { state: { type } } }));
      return Response.json({ data: { issue: {
        parent: parent && { identifier: "B-1", state: { type: parent } }, relations: { nodes } } } });
    }
    if (String(url).includes("/runs?")) {
      const runs = [{ name: "Software factory · B-12", status: "in_progress" },
        ...running.map((name) => ({ name, status: "in_progress" })),
        { name: "Software factory · B-1", status: "completed" }];
      return Response.json({ workflow_runs: runs });
    }
    calls.push({ url: String(url), body: String(init?.body) });
    return new Response(null, { status: 204 });
  };
  const answer = await relay(request, key ? { ...env, LINEAR_API_KEY: key } : env, at, call as typeof fetch);
  return { status: answer.status, calls };
}

const to = (type: string, name: string) => ({
  type: "Issue", action: "update", updatedFrom: { stateId: "a" }, data: { identifier: "B-2", state: { type, name } },
});
const moved = to("completed", "Done");
let result = await run(delivery(moved));
assert.equal(result.status, 200, "status change");
assert.deepEqual(result.calls, [{ url: "https://api.github.com/repos/o/r/actions/workflows/factory.yml/dispatches",
  body: '{"ref":"main","inputs":{"why":"B-2 Done"}}' }]);
for (const [type, name, calls] of [["unstarted", "Todo", 1], ["canceled", "Canceled", 1], ["started", "In Progress", 0],
  ["started", "In Review", 0], ["backlog", "Spec Review", 0]] as const) {
  result = await run(delivery(to(type, name)));
  assert.deepEqual([result.status, result.calls.length], [200, calls], `to ${name}`);
}

// With a Linear key, Done or Canceled starts the launcher only if it can start work.
for (const [name, event, world, calls] of [
  ["blocks nothing, no story", moved, {}, 0],
  ["blocks a closed issue", moved, { blocked: ["completed"] }, 0],
  ["blocks an open issue", moved, { blocked: ["completed", "unstarted"] }, 1],
  ["Linear fails", moved, { down: true }, 1],
  ["ticket of a running story", moved, { parent: "started", running: ["Software factory · B-1 · build 2"] }, 0],
  ["ticket of a story at rest", moved, { parent: "started" }, 1],
  ["ticket of a story done", moved, { parent: "completed" }, 0],
  ["Todo", to("unstarted", "Todo"), {}, 1]] as const) {
  result = await run(delivery(event), now, "k", world as World);
  assert.deepEqual([result.status, result.calls.length], [200, calls], `with a Linear key: ${name}`);
}

result = await run(delivery(moved, "other"));
assert.deepEqual([result.status, result.calls.length], [401, 0], "bad signature");
result = await run(delivery(moved), now + 61_000);
assert.deepEqual([result.status, result.calls.length], [401, 0], "old delivery");
result = await run(delivery({ type: "Issue", action: "update", updatedFrom: { title: "x" } }));
assert.deepEqual([result.status, result.calls.length], [200, 0], "other change");
result = await run(delivery({ type: "Comment", action: "create" }));
assert.deepEqual([result.status, result.calls.length], [200, 0], "other type");
console.log("linear relay: all cases pass");
