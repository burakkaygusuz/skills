# Delivery report

## Summary

- **Status** — `COMPLETED`, `COMPLETED WITH LIMITATIONS`, `PARTIALLY COMPLETED` or `BLOCKED`
- **Goal and result** — What did the user request? What did you deliver?
- **Scope** — Which files and components did you change or review?
- **Evidence** — What shows that each acceptance criterion passed?

## Checks you ran

| Command | What it tested | Exit code | Result | Output and limits |
|---|---|---|---|---|
| `<command>` | `<scope>` | `<code>` | `PASS` | `<summary>` |
| `<command>` | `<scope>` | `<code>` | `FAIL` | `<summary>` |

## Checks you propose or could not run

| Command | What it tests | Status | Reason |
|---|---|---|---|
| `<command>` | `<scope>` | `NOT RUN` | <what prevented the check> |
| `<command>` | `<scope>` | `NOT APPLICABLE` | <why it does not apply> |

## Review findings

- **Review type** — `Independent review` or `Self-review`
- **Findings** — Write `none` or give each finding in this format.

`[SEVERITY] [in-scope or out-of-scope] <path:line if known> — <evidence> | <impact> | <proposed fix and any action taken>`

## Completion checks

| Question | Result |
|---|---|
| What is the review verdict? | `APPROVE`, `CHANGES REQUESTED` or `NEEDS VERIFICATION` |
| Did all required tests pass? | `PASS`, `FAIL` or `NOT VERIFIED` |
| Did the work meet all acceptance criteria? | `PASS`, `FAIL` or `NOT VERIFIED` |
| Is the work free of unresolved in-scope CRITICAL or HIGH findings? | `PASS`, `FAIL` or `NOT VERIFIED` |
| Did all other required checks pass? | `PASS`, `FAIL` or `NOT VERIFIED` |
| How does the result compare with the starting point? | `improved`, `unchanged`, `regressed` or `unknown` |
| What score did the work earn, if requested? | `0–100` or `INCOMPLETE` |

## Decisions and risks

- **Assumptions** — What did you assume? Which decisions did you make without guidance, and why?
- **Blockers** — What prevents work or verification?
- **Open risks** — What risks or earlier failures remain?
- **Errors** — Quote the relevant output exactly after removing sensitive data.
- **Next steps** — What should happen next? For recurring problems, suggest changes to instructions, skills or regression tests.
