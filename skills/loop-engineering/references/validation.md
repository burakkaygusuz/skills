# Deterministic validation

Choose commands from repository documentation, manifests, and CI. Prefer repeatable checks such as hooks, linters, type checkers, SAST, SCA, structural tests, and CI.

Record each check's scope, exact redacted command, exit status, and relevant output. Label it `PASS`, `FAIL`, `NOT RUN`, or `NOT APPLICABLE`.

| Change | Relevant checks |
|---|---|
| Logic or bug fix | Failing reproduction, unit tests, boundary cases, regression test, broader regression suite |
| API | Contract, authorization, invalid inputs, SAST, integration tests |
| Architecture or refactor | Structural tests, type check, lint, regression suite |
| UI | Build, interaction, persisted state, responsive layout, accessibility, rendered screenshots or video |
| Database | Migration compatibility, integrity, rollback, safe test environment |
| Dependencies or configuration | Build, lockfile, available SAST and SCA scans, integration tests |
| Performance | Comparable baseline and benchmark under documented conditions |

Write or update automated tests for new features, refactors, and security fixes. For a UI or state change, check persisted state after the action. For example, reload the view or query the data store after a write.

Use the corrective loop in SKILL.md for implementation failures. Keep earlier failures outside scope under `Open risks` when baseline evidence confirms them. Add regression checks for updates to `AGENTS.md`, domain skills, or automated checks.

Report unavailable tools or environments with the proposed command. Keep required checks and error reporting intact. Get explicit permission before running tests against production.
