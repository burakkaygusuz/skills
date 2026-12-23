# Score and harness evaluation

## Optional score

Report a score from 0 to 100 only when the user asks. If an independent reviewer gives a score, report it. If the user gives a target, state whether the score meets it.

| Dimension | Weight |
|---|---:|
| Correctness | 25 |
| Reliability and tests | 20 |
| Security | 15 |
| Maintainability | 15 |
| Architecture | 10 |
| Performance | 10 |
| Documentation and usability | 5 |

Rate each applicable dimension from 0 to 10 with evidence.

- 0 means the evidence confirms complete failure.
- 5 means the evidence identifies major defects.
- 8 means the work meets most expectations with minor gaps.
- 10 means the evidence confirms all defined checks pass.

Explain intermediate ratings. Mark missing evidence `NOT VERIFIED`. Mark irrelevant dimensions `NOT APPLICABLE`. Explain each exclusion.

If all applicable dimensions have evidence, calculate `score = 100 * sum(weight * rating / 10) / sum(applicable weights)`. If any applicable dimension lacks evidence, report `INCOMPLETE`. Include verified weight coverage if useful.

Use the status rules in SKILL.md for delivery. Keep the score independent of delivery status.

## Harness and trace evaluation

Check changes to agent instructions, skills, prompts, MCP configurations, and harness code across multiple tasks.

- Run end-to-end benchmark tasks in containers when external suites are available. Examples include `Terminal-Bench` and `DeepSWE`. Measure successful outcomes across unrelated tasks.
- Check tool-call traces with deterministic rules, for example in `pytest`. Examples include a scope question for ambiguous work or a test run before delivery.
- Cover tool use, execution sequences, multi-turn memory, and agent handoffs.
- If benchmark suites are unavailable, run local evals and trace checks. Report absent suites as `NOT RUN`.
- Limit regression claims to the checks that ran.
