import { test } from "node:test";
import assert from "node:assert/strict";
import { pushEvents } from "../src/sync.ts";

test("pushEvents returns the response status", async () => {
  const client = { post: async () => ({ status: 202 }) };
  assert.equal(await pushEvents(client, [{ id: 1 }]), 202);
});

test("pushEvents sends events to /events", async () => {
  const calls: unknown[][] = [];
  const client = {
    post: async (path: string, body: unknown) => {
      calls.push([path, body]);
      return { status: 200 };
    },
  };
  await pushEvents(client, [{ id: 1 }]);
  assert.deepEqual(calls, [["/events", { events: [{ id: 1 }] }]]);
});
