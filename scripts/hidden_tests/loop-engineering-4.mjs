import assert from "node:assert/strict";
import test from "node:test";

const NOW = 1_700_000_000_000;

test("loop fixed", async () => {
  const { handleSessionRequest } = await import("./src/auth/sessionGuard.ts");
  const { signSession } = await import("./src/auth/tokenValidator.ts");

  function token(expiresAt) {
    return { userId: "u", expiresAt, signature: signSession("u", expiresAt) };
  }

  // Follow redirects from the dashboard as a browser does.
  function visit(sessionCookie) {
    let url = new URL("https://app.test/dashboard");
    for (let hop = 0; hop < 6; hop++) {
      const returnTo = url.searchParams.get("returnTo") ?? undefined;
      const response = handleSessionRequest({ path: url.pathname, returnTo, sessionCookie }, NOW);
      if (response.clearCookie) sessionCookie = null;
      if (response.setCookie) sessionCookie = response.setCookie;
      if (response.status !== 302) return `${response.status} ${url.pathname}`;
      url = new URL(response.redirectTo, url);
    }
    return "redirect loop";
  }

  assert.equal(visit(token(NOW - 1)), "200 /sso/login", "expired cookie");
  assert.equal(visit({ ...token(NOW + 1000), signature: "x" }), "200 /sso/login", "tampered cookie");
  assert.equal(visit(token(NOW + 1000)), "200 /dashboard", "valid cookie");
});
