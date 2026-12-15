import { test } from "node:test";
import assert from "node:assert/strict";
import { loadProfile } from "../src/profileService.ts";

test("loadProfile returns the profile from the api", async () => {
  const api = { get: async (id: string) => ({ id, name: "Ada" }) };
  assert.deepEqual(await loadProfile(api, "u1"), { id: "u1", name: "Ada" });
});

test("loadProfile rejects an empty id", async () => {
  const api = { get: async (id: string) => ({ id, name: "Ada" }) };
  await assert.rejects(() => loadProfile(api, ""), /id is required/);
});
