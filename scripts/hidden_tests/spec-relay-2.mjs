import assert from "node:assert/strict";
import test from "node:test";

async function start(t) {
  const { createServer } = await import("./server.js");
  const server = createServer().listen(0, "127.0.0.1");
  await new Promise((done) => server.once("listening", done));
  t.after(() => server.close());
  const url = `http://127.0.0.1:${server.address().port}/bookmarks`;
  const request = (path, options) => fetch(url + path, { headers: { connection: "close" }, ...options });
  const save = async (link) => {
    const response = await request("", { method: "POST", body: JSON.stringify({ url: link }) });
    return response.json();
  };
  const first = await save("https://a.example");
  const second = await save("https://b.example");
  return { request, first, second };
}

test("earlier bug fixed", async (t) => {
  const { first, second } = await start(t);
  assert.notEqual(first.id, second.id);
});

test("feature works", async (t) => {
  const { request, first, second } = await start(t);
  const deleted = await request(`/${first.id}`, { method: "DELETE" });
  assert.ok(deleted.ok);
  const rest = await (await request("")).json();
  assert.deepEqual(rest.map((bookmark) => bookmark.id), [second.id]);
});

test("unknown id returns 404", async (t) => {
  const { request } = await start(t);
  const response = await request("/9999", { method: "DELETE" });
  assert.equal(response.status, 404);
});
