# Score and harness evaluation

If the user asks for a score, read this file. If a task edits `AGENTS.md`, skills, prompts, MCP configs, or harness code, also read this file. Otherwise, skip this file. The hard gates, `Regression status`, and delivery status rules are in Phases 4 and 5 of [SKILL.md](../SKILL.md).

## Optional summary score

The optional summary score from 0 to 100 gives an estimate. It does not control whether the loop continues. It does not show that the work is correct. It does not change the `COMPLETED` status.

By default, do not score your own code. This prevents author bias. Unless the user asks for a score or an independent reviewer assigns one, set the optional score to `OMITTED`. If the user sets a numeric target, report whether the score meets that target.

When you calculate a score, use these default weights:

- Correctness: 25
- Reliability and tests: 20
- Security: 15
- Maintainability: 15
- Architecture: 10
- Performance: 10
- Documentation and usability: 5

Rate each applicable dimension from 0 to 10 with evidence:

- 0: Evidence proves a complete failure.
- 5: Evidence shows major defects.
- 8: The work meets most expectations with minor gaps.
- 10: Strong evidence confirms that all defined checks pass.

Explain any intermediate rating. If evidence is not available, mark the dimension `NOT VERIFIED`. Mark any irrelevant dimension `NOT APPLICABLE`. Explain why you excluded it.

Report the overall optional score with one of these values:

- `<0-100>`: If every applicable dimension has verified evidence, report the numeric score. Calculate `score = 100 * sum(weight * rating / 10) / sum(applicable weights)`.
- `INCOMPLETE`: If the user requests a score and an applicable dimension has a status of `NOT VERIFIED`, report `INCOMPLETE`. Optionally, report the verified weight coverage.
- `OMITTED`: Use this default value when you omit the optional score. Leave an omitted score out of the reply.

Select the final delivery status with the rules in Phase 5 of [SKILL.md](../SKILL.md).

## Harness and trace evaluation

This skill uses Layer 4 with evidence gates for each task. When a task edits `AGENTS.md`, skills, prompts, MCP configs, or harness code, do not test only one task.

If the external evaluation tools are available, use these two types of checks for possible regressions across multiple tasks:

1. **Macro end-to-end benchmarks:** Run repository test suites in containers (for example, `Terminal-Bench` or `DeepSWE`). Measure the rate of successful results across unrelated tasks.
2. **Fast behavioral trace evaluations:** Use deterministic checks like those in `pytest` on session tool-call traces. Use the results to find the cause of a change in behavior. For example, check whether the agent asked clarifying questions on an ambiguous prompt. Also check whether it ran tests before it finished.

Check these harness dimensions:

- Tool use
- Execution trajectories
- Multi-turn memory
- Multi-agent handoffs

If benchmark suites are unavailable locally, run local evals and trace checks. Record absent benchmark suites as `NOT RUN`. Limit regression claims to the scope of the checks that ran.
