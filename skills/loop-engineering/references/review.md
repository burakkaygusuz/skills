# Review a change

If you wrote the code, label the review `Self-review`. If someone else wrote it, use `Independent review`.

## Inspect the diff

Check the areas the change affects, even if tests pass.

- Does the code meet requirements, handle errors and edge cases, and preserve compatibility?
- Does it respect module boundaries? Can others maintain it?
- Does it check identity and permissions, prevent injection and protect secrets and personal data?
- Can concurrent operations corrupt data? Does the code use resources efficiently?
- Can users see and use the controls across screen sizes, including during loading and errors? Check accessibility. Capture screenshots or video for interface changes.
- Do instructions and examples still work?

## Report findings

For each finding, give its severity, scope, location if known, evidence, impact and proposed fix. Describe any fix you applied. Explain what prevents approval.

| Severity | Impact |
|---|---|
| `CRITICAL` | Severe security flaw, data loss or system failure |
| `HIGH` | Major correctness, security or reliability problem |
| `MEDIUM` | Moderate problem that allows approval |
| `LOW` | Minor improvement |

## Choose a verdict

1. Use `CHANGES REQUESTED` if a required test, acceptance criterion or other required check fails, or if an in-scope `CRITICAL` or `HIGH` issue remains.
2. Otherwise use `NEEDS VERIFICATION` if evidence is missing.
3. Use `APPROVE` when the evidence confirms all requirements pass.

## Request an independent review

Share the task, acceptance criteria, project standards, diff, surrounding code, test results and relevant screenshots or video. Keep private reasoning out. Ask for findings without suggesting a verdict.
