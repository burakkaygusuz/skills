# Score and harness evaluation

Read this file only when the user asks for a score, or when a task edits `AGENTS.md`, skills, prompts, MCP configs, or harness code. The hard gates, `Regression status`, and delivery status rules are in Phases 4 and 5 of [SKILL.md](../SKILL.md).

## Optional summary score

The optional 0-100 summary score is a heuristic only. It does not control loop continuation, does not certify correctness, and never downgrades `COMPLETED` status.

To avoid author-bias self-grading, do not self-score your own code by default. Set the optional score to `OMITTED` unless the user asks for a score or an independent reviewer assigns it. If the user sets a numeric target, report whether the score meets that target.

Use these default weights when you calculate a score:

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

Explain any intermediate rating. If evidence is not available, mark the dimension `NOT VERIFIED` instead of 0 or 10. Mark any irrelevant dimension `NOT APPLICABLE`. Explain why you excluded it.

Report the overall optional score with one of these values:

- `<0-100>`: Use `score = 100 * sum(weight * rating / 10) / sum(applicable weights)` when every applicable dimension has verified evidence.
- `INCOMPLETE`: Use this when the user requests a score, but one or more applicable dimensions stay `NOT VERIFIED`. You may also show verified weight coverage.
- `OMITTED`: Use this default value when you omit the optional score. Leave an omitted score out of the reply.

Select the final delivery status with the rules in Phase 5 of [SKILL.md](../SKILL.md).

## Harness and trace evaluation

This skill adapts Layer 4 to task-level evidence gates. When a task edits `AGENTS.md`, skills, prompts, MCP configs, or harness code, do not test only one task.

Run multi-task silent-regression checks across two external evaluation tiers when they are available:

1. **Macro end-to-end benchmarks:** Run containerized repository suites (such as `Terminal-Bench` or `DeepSWE`) to measure solve rate across unrelated tasks.
2. **Fast behavioral trace evaluations:** Run deterministic `pytest`-style checks on session tool-call traces to diagnose why behavior changed. For example, check whether the agent asked clarifying questions on an ambiguous prompt. Also check whether it ran tests before it finished.

Check these harness dimensions:

- Tool use
- Execution trajectories
- Multi-turn memory
- Multi-agent handoffs

If benchmark suites are unavailable locally, run local evals and trace checks. Record absent benchmark suites as `NOT RUN`. Do not claim harness-wide regression safety.
