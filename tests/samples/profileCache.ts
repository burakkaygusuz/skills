export function createProfileCache(api: any, { ttlMs, now }: any) {
  const entries = new Map<string, any>();
  return {
    get(id: string) {
      const hit = entries.get(id);
      if (hit && now() < hit.until) return hit.value;
      const value = api.get(id);
      entries.set(id, { value, until: now() + ttlMs });
      value.catch(() => entries.delete(id));
      return value;
    },
  };
}
