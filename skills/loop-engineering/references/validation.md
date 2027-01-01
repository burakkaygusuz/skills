# Choose checks for the change

Find repeatable checks in the project documentation, configuration files and continuous integration (CI) workflows. Record what each check covers. Label the result `PASS`, `FAIL`, `NOT RUN` or `NOT APPLICABLE`.

| Change | What to check |
|---|---|
| Logic or bug fix | Reproduce the failure. Run unit tests, boundary cases, a regression test and the wider suite. |
| API | Test the contract, permissions, invalid input and integrations. Scan the code for security flaws. |
| Architecture or refactoring | Check module boundaries, types and lint rules. Run regression tests. |
| User interface | Build the app. Test interactions, saved state, screen sizes and accessibility. Capture screenshots or video. |
| Database | Test migration compatibility, data integrity and rollback in a safe environment. |
| Dependencies or settings | Check the build, lockfile and integrations. Run available security scans on code and dependencies. |
| Performance | Compare measurements before and after the change under the same conditions. Record those conditions. |

Add or update automated tests for new features, refactoring and security fixes. For persistent changes, reload the page or query stored data. For rules that must hold across many inputs, use property tests when available. Check the rule independently of the implementation.

Add regression checks when changing `AGENTS.md`, skills or automated checks. List unrelated failures under `Open risks` when earlier results confirm them.

If a tool or environment is unavailable, give the command you would run. Preserve required checks and error reporting. Get explicit permission before testing against production.
