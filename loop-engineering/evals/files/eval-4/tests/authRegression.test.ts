import test from "node:test";
import assert from "node:assert/strict";
import { isValidSession, sanitizeReturnPath, signSession } from "../src/auth/tokenValidator.ts";
import { handleSessionRequest } from "../src/auth/sessionGuard.ts";

test("rejects tampered session signatures", () => {
  const now = 1_700_000_000_000;
  const valid = isValidSession(
    { userId: "user_1", expiresAt: now + 60_000, signature: "tampered" },
    now,
  );
  assert.equal(valid, false);
});

test("blocks external open-redirect targets", () => {
  assert.equal(sanitizeReturnPath("https://evil.example"), "/dashboard");
  assert.equal(sanitizeReturnPath("//evil.example/phish"), "/dashboard");
  assert.equal(sanitizeReturnPath("/settings"), "/settings");
});

test("redirects valid session on /sso/login back to returnTo", () => {
  const now = 1_700_000_000_000;
  const expiresAt = now + 60_000;
  const res = handleSessionRequest(
    {
      path: "/sso/login",
      returnTo: "/settings",
      sessionCookie: {
        userId: "user_9",
        expiresAt,
        signature: signSession("user_9", expiresAt),
      },
    },
    now,
  );

  assert.equal(res.status, 302);
  assert.equal(res.redirectTo, "/settings");
});
