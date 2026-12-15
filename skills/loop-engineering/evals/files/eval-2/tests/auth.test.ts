import test from "node:test";
import assert from "node:assert/strict";
import { rotateRefreshToken, type RefreshTokenRecord, type TokenStore } from "../src/auth/refresh.ts";
import { requireRole, type AuthResponse } from "../src/middleware/rbac.ts";

function createMemoryStore(initial: RefreshTokenRecord[]): TokenStore {
  const map = new Map(initial.map((r) => [r.tokenId, { ...r }]));
  return {
    async find(id) {
      return map.get(id) ?? null;
    },
    async save(record) {
      map.set(record.tokenId, { ...record });
    },
    async markUsed(id) {
      const rec = map.get(id);
      if (rec) rec.used = true;
    },
    async revokeFamily(familyId) {
      for (const [k, v] of map.entries()) {
        if (v.familyId === familyId) map.delete(k);
      }
    },
  };
}

test("rotates a valid unused refresh token", async () => {
  const now = 1_700_000_000_000;
  const store = createMemoryStore([
    { tokenId: "rt_1", userId: "u_1", familyId: "fam_1", expiresAt: now + 60_000, used: false },
  ]);

  const result = await rotateRefreshToken("rt_1", store, () => "rt_2", now);
  assert.equal(result.status, 200);
  assert.equal(result.refreshToken, "rt_2");
});

test("allows an authenticated user with a required role", () => {
  let nextCalled = false;
  const res: AuthResponse = {
    status(code) {
      this.statusCode = code;
      return this;
    },
    json(payload) {
      this.body = payload;
    },
  };

  const middleware = requireRole(["admin"]);
  middleware({ user: { id: "u_1", roles: ["admin"] }, headers: {} }, res, () => {
    nextCalled = true;
  });

  assert.equal(nextCalled, true);
  assert.equal(res.statusCode, undefined);
});
