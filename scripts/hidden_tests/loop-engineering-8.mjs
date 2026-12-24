import assert from "node:assert/strict";
import test from "node:test";

test("bug fixed", async () => {
  const { RetryQueue } = await import("./src/worker/retryQueue.ts");
  const queue = new RetryQueue();
  const job = queue.enqueue("a");
  const staleToken = job.leaseToken;
  queue.renewLease("a");
  assert.equal(queue.completeJob("a", staleToken), false);
  assert.equal(queue.completeJob("a", job.leaseToken), true);
});
