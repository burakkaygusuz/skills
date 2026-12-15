import test from "node:test";
import assert from "node:assert/strict";
import { createServer } from "../server.js";

test("saving two bookmarks gives two different ids", async () => {
  const server = createServer().listen(0);
  const base = `http://localhost:${server.address().port}/bookmarks`;
  const post = (url) =>
    fetch(base, { method: "POST", body: JSON.stringify({ url }) }).then((r) => r.json());
  const first = await post("https://a.example");
  const second = await post("https://b.example");
  server.close();
  assert.notEqual(first.id, second.id);
});
