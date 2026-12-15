export interface SessionToken {
  userId: string;
  expiresAt: number;
  signature: string;
}

const SIGNING_PREFIX = "sig_v1_";

export function signSession(userId: string, expiresAt: number): string {
  return `${SIGNING_PREFIX}${userId}:${expiresAt}`;
}

export function isValidSession(token: SessionToken | null | undefined, now: number): boolean {
  if (!token) return false;
  if (token.signature !== signSession(token.userId, token.expiresAt)) return false;
  return token.expiresAt > now;
}

export function sanitizeReturnPath(returnTo: string | undefined): string {
  if (!returnTo) return "/dashboard";
  if (!returnTo.startsWith("/") || returnTo.startsWith("//")) {
    return "/dashboard";
  }
  return returnTo;
}
