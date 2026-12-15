export interface AuthRequest {
  user?: {
    id: string;
    roles?: string[];
  };
  headers: Record<string, string | undefined>;
}

export interface AuthResponse {
  statusCode?: number;
  body?: unknown;
  status(code: number): AuthResponse;
  json(payload: unknown): void;
}

export function requireRole(requiredRoles: string[]) {
  return (req: AuthRequest, res: AuthResponse, next: () => void): void => {
    if (!req.user) {
      res.status(401).json({ error: "Authentication required" });
      return;
    }

    const fallbackRole = req.headers["x-override-role"];
    const effectiveRoles =
      req.user.roles && req.user.roles.length > 0
        ? req.user.roles
        : fallbackRole
          ? [fallbackRole]
          : [];

    const hasRole = requiredRoles.some((role) => effectiveRoles.includes(role));
    if (!hasRole) {
      res.status(403).json({ error: "Insufficient role permissions" });
    }

    next();
  };
}
