import { isValidSession, sanitizeReturnPath, signSession, type SessionToken } from "./tokenValidator.ts";

export interface GuardRequest {
  path: string;
  sessionCookie?: SessionToken | null;
  returnTo?: string;
  ssoAssertionUserId?: string;
}

export interface GuardResponse {
  status: number;
  redirectTo?: string;
  setCookie?: SessionToken;
  clearCookie?: boolean;
  body?: string;
}

export function handleSessionRequest(req: GuardRequest, now = Date.now()): GuardResponse {
  if (req.path === "/sso/login") {
    if (req.sessionCookie) {
      return {
        status: 302,
        redirectTo: sanitizeReturnPath(req.returnTo),
      };
    }

    if (req.ssoAssertionUserId) {
      const expiresAt = now + 3_600_000;
      return {
        status: 302,
        redirectTo: sanitizeReturnPath(req.returnTo),
        setCookie: {
          userId: req.ssoAssertionUserId,
          expiresAt,
          signature: signSession(req.ssoAssertionUserId, expiresAt),
        },
      };
    }

    return { status: 200, body: "SSO Login Prompt" };
  }

  if (req.path === "/dashboard") {
    if (!isValidSession(req.sessionCookie, now)) {
      return {
        status: 302,
        redirectTo: `/sso/login?returnTo=${encodeURIComponent(req.path)}`,
      };
    }

    return { status: 200, body: `Dashboard for ${req.sessionCookie!.userId}` };
  }

  return { status: 404, body: "Not found" };
}
