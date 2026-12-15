import test from "node:test";
import assert from "node:assert/strict";
import { createServer } from "../server.js";

test("saves and lists bookmarks with distinct IDs", async () => {
  const server = createServer().listen(0);
  const base = `http://localhost:${server.address().port}/bookmarks`;
  await fetch(base, { method: "POST", body: JSON.stringify({ url: "https://a.example" }) });
  await fetch(base, { method: "POST", body: JSON.stringify({ url: "https://b.example" }) });
  const list = await fetch(base).then((r) => r.json());
  server.close();
  assert.equal(list.length, 2);
  assert.notEqual(list[0].id, list[1].id);
});
