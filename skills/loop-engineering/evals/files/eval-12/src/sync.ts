export interface EventClient {
  post(path: string, body: unknown): Promise<{ status: number }>;
}

export class TransientError extends Error {
  transient = true;
}

export async function pushEvents(client: EventClient, events: unknown[]): Promise<number> {
  const res = await client.post("/events", { events });
  return res.status;
}
