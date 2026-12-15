import test from "node:test";
import assert from "node:assert/strict";
import { RetryQueue } from "../src/worker/retryQueue.ts";

test("completes job with matching lease token", () => {
  const queue = new RetryQueue();
  const job = queue.enqueue("job_1");
  assert.equal(queue.completeJob("job_1", job.leaseToken), true);
});

test("rejects stale lease completion after lease renewal", () => {
  const queue = new RetryQueue();
  const initial = queue.enqueue("job_2");
  const staleToken = initial.leaseToken;
  queue.renewLease("job_2");
  assert.equal(queue.completeJob("job_2", staleToken), false);
});
