# Review a change

Check the areas that the change affects, even if the tests pass.

- Does the code meet the requirements, handle errors and edge cases, and preserve compatibility?
- Does it check identity and permissions, prevent injection and protect secrets and personal data?
- Can concurrent operations corrupt data?
- Can users see and use the controls, including during loading and errors?
- Can others maintain it? Do instructions and examples still work?

List findings by severity. For each finding, give the location, evidence, impact and proposed fix.

| Severity | Impact |
|---|---|
| `CRITICAL` | Severe security flaw, data loss or system failure |
| `HIGH` | Major correctness, security or reliability problem |
| `MEDIUM` | Moderate problem that allows approval |
| `LOW` | Minor improvement |

List the checks that you did not run. Say so if you wrote the code yourself. Then give one verdict:

1. `CHANGES REQUESTED` if a required check fails, or if a `CRITICAL` or `HIGH` problem remains.
2. Otherwise `NEEDS VERIFICATION` if evidence is missing.
3. `APPROVE` when the evidence confirms that the change meets all requirements.
