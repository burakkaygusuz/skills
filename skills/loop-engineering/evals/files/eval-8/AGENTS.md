# Repository Map (Sync Worker)

- `docs/task-memory.md`: Persistent multi-session task plan and progress log.
- `logs/ci-failure.log`: Latest CI failure output from the worker test suite.
- `src/worker/retryQueue.ts`: Queue backoff and dead-letter handling.
- `tests/retryQueue.test.ts`: Unit tests (`node --test tests/retryQueue.test.ts`).
