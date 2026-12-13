# Deterministic validation

Select validation commands from repository documentation, manifests, and CI configuration. If deterministic checks are available, prefer them. Examples include hooks, linters, type checkers, SAST, SCA, structural tests, and CI. Do not invent successful runs.

Where practical, use spec-driven development (SDD) and test-driven development (TDD). Write or update automated tests for new features, refactors, and security fixes. If possible, before you fix a bug, reproduce it with a test that fails. Add an automated regression test for each bug that you correct.

For each check, record these details:

- Command
- Exit status
- Relevant output
- Scope

Report each check with one of these status labels:

- `PASS`
- `FAIL`
- `NOT RUN`
- `NOT APPLICABLE`

| Change | Relevant checks |
|---|---|
| Logic or bug fix | Reproduction test that fails, unit tests, boundary cases, automated regression test, broader regression suite |
| API | Contract tests, authorization tests, invalid-input tests, SAST, integration tests |
| Architecture or refactor | Structural tests that enforce architecture, type check, lint, regression suite |
| UI | Build, interaction tests, responsive layout, accessibility, and screenshots or video (if a headless browser or tool exists) |
| Database | Migration compatibility, integrity checks, rollback strategy, safe test environment |
| Dependencies or configuration | Build, lockfile consistency, SAST and SCA scans (if they are available), integration tests |
| Performance | Comparable baseline and benchmark under documented conditions |

Run focused checks first. Then run the required broader checks.

If a check fails, follow these steps:

1. Record the error.
2. Isolate the root cause.
3. If the baseline shows an earlier failure outside the scope, record it under `Open risks`. Do not expand scope to fix it.
4. Otherwise, fix the defect within the task scope.
5. Run the affected checks again.
6. Run broader regression checks before you exit the fix loop.
7. Compare the new result with the baseline.

If the process repeatedly misses a problem, propose an update to `AGENTS.md`, domain skills, or automated checks. Apply the update if the user authorizes it and it stays in scope. Add a regression test for that update.

Follow the shared retry budget and raw log rules in `Corrective loop and retry budget` in [SKILL.md](../SKILL.md).

To get a `PASS` result, do not:

- Delete, disable, or relax valid assertions.
- Suppress errors.
- Bypass required gates.

If a tool or environment is not available, report which tool or environment is unavailable. Give the proposed command. Do not claim that the check passed. Do not run tests against production without explicit user permission.
