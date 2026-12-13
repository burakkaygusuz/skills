# Multi-Session Task Memory: Fix Retry Queue Duplicate Delivery

- **Objective:** Prevent duplicate job execution when worker lease expires during slow downstream calls.
- **Scope:** `src/worker/retryQueue.ts` and `tests/retryQueue.test.ts`.
- **Baseline:** `tests/retryQueue.test.ts` fails on `rejects stale lease completion` (exit code 1).
- **What is done and evidence:** Reproduced stale-lease duplicate ack in `tests/retryQueue.test.ts`.
- **What failed (approaches and reasons):**
  - Attempt 1: Increased `leaseTimeoutMs` from 5000 to 30000. Failed because slow jobs >30s still race and commit stale acks; did not fix the root cause (missing fencing token check in `completeJob`).
- **Next action:** Inspect `logs/ci-failure.log`, enforce fencing-token comparison in `completeJob`, and re-run `node --test tests/retryQueue.test.ts`.
