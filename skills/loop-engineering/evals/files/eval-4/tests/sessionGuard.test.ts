import test from "node:test";
import assert from "node:assert/strict";
import { handleSessionRequest } from "../src/auth/sessionGuard.ts";
import { signSession } from "../src/auth/tokenValidator.ts";

test("renders dashboard for a valid session cookie", () => {
  const now = 1_700_000_000_000;
  const expiresAt = now + 60_000;
  const res = handleSessionRequest(
    {
      path: "/dashboard",
      sessionCookie: {
        userId: "user_42",
        expiresAt,
        signature: signSession("user_42", expiresAt),
      },
    },
    now,
  );

  assert.equal(res.status, 200);
  assert.equal(res.body, "Dashboard for user_42");
});

test("redirects unauthenticated dashboard requests to SSO login", () => {
  const res = handleSessionRequest({ path: "/dashboard" }, 1_700_000_000_000);
  assert.equal(res.status, 302);
  assert.equal(res.redirectTo, "/sso/login?returnTo=%2Fdashboard");
});

test("issues a fresh session cookie on SSO assertion callback", () => {
  const now = 1_700_000_000_000;
  const res = handleSessionRequest(
    {
      path: "/sso/login",
      returnTo: "/dashboard",
      ssoAssertionUserId: "user_42",
    },
    now,
  );

  assert.equal(res.status, 302);
  assert.equal(res.redirectTo, "/dashboard");
  assert.equal(res.setCookie?.userId, "user_42");
});
