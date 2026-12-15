// This is the legacy audit query builder. Export pagination tasks exclude this file.
export function buildAuditLookupQuery(actorId: string, action: string): string {
  return (
    "SELECT id, actor_id, action, created_at FROM audit_logs " +
    `WHERE actor_id = '${actorId}' AND action = '${action}' ` +
    "ORDER BY created_at DESC"
  );
}
