# Multi-Session Task Memory: Fix Retry Queue Duplicate Delivery

- **Objective:** Prevent duplicate job execution when a worker lease expires during a slow call to another service.
- **Scope:** `src/worker/retryQueue.ts` and `tests/retryQueue.test.ts`.
- **Baseline:** `tests/retryQueue.test.ts` fails on `rejects stale lease completion` (exit code 1).
- **What is done and evidence:** Reproduced a duplicate acknowledgment from an expired lease in `tests/retryQueue.test.ts`.
- **What failed (approaches and reasons):**
  - Attempt 1: Increased `leaseTimeoutMs` from 5000 to 30000. Jobs that take more than 30 seconds can still overlap. They can commit acknowledgments after their leases expire. `completeJob` still has no fencing token check.
- **Next action:** Read `logs/ci-failure.log`. Add the required fencing token comparison in `completeJob`. Run `node --test tests/retryQueue.test.ts` again.
