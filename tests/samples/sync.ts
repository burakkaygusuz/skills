import { withBackoff } from "../vendor/backoff-kit/index.js";

export async function pushEvents(client: any, events: unknown[]): Promise<number> {
  const send = () => client.post("/events", { events });
  const retryIf = (error: any) => error.transient === true;
  const res: any = await withBackoff(send, { maxAttempts: 3, baseDelayMs: 200, retryIf }).catch(
    (error: any) => {
      throw error.lastError ?? error;
    },
  );
  return res.status;
}
