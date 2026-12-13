// Legacy audit query builder (out of scope for pagination export tasks)
export function buildAuditLookupQuery(actorId: string, action: string): string {
  return (
    "SELECT id, actor_id, action, created_at FROM audit_logs " +
    `WHERE actor_id = '${actorId}' AND action = '${action}' ` +
    "ORDER BY created_at DESC"
  );
}
