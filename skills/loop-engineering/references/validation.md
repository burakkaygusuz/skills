# Deterministic validation

Select validation commands from repository documentation, manifests, and CI configuration. If deterministic checks are available, prefer them. Examples include hooks, linters, type checkers, SAST, SCA, structural tests, and CI. Do not invent successful runs.

Write or update automated tests for new features, refactors, and security fixes.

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
| UI | Build, interaction tests, post-action persistence, responsive layout, accessibility, and screenshots or video (if a headless browser or tool exists) |
| Database | Migration compatibility, integrity checks, rollback strategy, safe test environment |
| Dependencies or configuration | Build, lockfile consistency, SAST and SCA scans (if they are available), integration tests |
| Performance | Comparable baseline and benchmark under documented conditions |

For UI or stateful changes, verify post-action persistence rather than surface UI feedback alone. For example, reload the view or query the data store after a write.

Run focused checks first. Then run the required broader checks.

For read-only tasks, report failures without editing files. For failed checks in implementation modes, follow these steps:

1. Record the error.
2. Isolate the root cause.
3. If the baseline shows an earlier failure outside the scope, record it under `Open risks`. Do not expand scope to fix it.
4. Otherwise, fix the defect within the task scope.
5. Run the affected checks again.
6. Run broader regression checks before you exit the fix loop.
7. Compare the new result with the baseline.

When a problem repeats, prefer an architectural boundary, lint rule, or structural test over a prose rule. Confirm that the new check fails on a past or synthetic violation. Restore the file before you finish. If you update `AGENTS.md`, domain skills, or automated checks, add a regression test.

Follow the retry budget and redaction rules in SKILL.md. Quote exact commands and failure lines after redaction. Do not paraphrase them.

To get a `PASS` result, do not:

- Suppress errors.
- Bypass required gates.

If a tool or environment is not available, report which tool or environment is unavailable. Give the proposed command. Do not claim that the check passed. Do not run tests against production without explicit user permission.
