# Engineering delivery

## Summary
- **Status:** `COMPLETED` | `COMPLETED WITH LIMITATIONS` | `PARTIALLY COMPLETED` | `BLOCKED`
- **Objective and outcome:** <a concise outcome>
- **Changes or reviewed scope and affected components:** <the files and modules that you changed or reviewed>
- **Acceptance criteria and evidence:** <each criterion -> its evidence>

## Validation

### Executed checks
| Command | Scope | Exit status | Status | Output and limitations |
|---|---|---|---|---|
| `<command>` | `<scope>` | `<exit code>` | `PASS` | `<summary>` |
| `<command>` | `<scope>` | `<exit code>` | `FAIL` | `<summary>` |

### Proposed checks and checks that you did not run
| Command | Scope | Status | Reason |
|---|---|---|---|
| `<command>` | `<scope>` | `NOT RUN` | `<the unavailable tool or environment>` |
| `<command>` | `<scope>` | `NOT APPLICABLE` | `<why the check does not apply>` |

## Review findings
- **Review type:** `Independent review` | `Self-review`
- **Findings and resolutions:** `<none>` or list each finding below:
  - `[SEVERITY] [in-scope | out-of-scope] <path:line (if available)> — <evidence> | <impact> | <targeted fix and resolution>`

## Completion checks
- **Verdict for the reviewed code (reviews only):** `APPROVE` | `CHANGES REQUESTED` | `NEEDS VERIFICATION`
- **Required tests:** `PASS` | `FAIL` | `NOT VERIFIED`
- **Acceptance criteria:** `PASS` | `FAIL` | `NOT VERIFIED`
- **In-scope CRITICAL or HIGH findings:** `PASS` | `FAIL` | `NOT VERIFIED`
- **Required verification:** `PASS` | `FAIL` | `NOT VERIFIED`
- **Regression status:** `improved` | `unchanged` | `regressed` | `unknown`
- **Score (only if requested):** `<0-100>` | `INCOMPLETE`

## Assumptions and decisions
- **Assumptions:** <reversible assumptions made>
- **Decisions without explicit guidance:** <decision and rationale>

## Blockers and risks
- **Blockers:** <none or issues that stop work or verification in scope>
- **Open risks:** <out-of-scope issues, earlier failures shown in the baseline, or residual risks>
- **Error evidence on escalation:** <exact relevant error output after redaction, or none>
- **Next steps:** <follow-up actions, including proposed AGENTS.md, skill, or regression-test updates for problems that the process repeatedly misses>
