# Loop Engineering

Use Loop Engineering to plan a migration, fix a bug, review changes or check whether a release is ready. It also handles small edits, changes to agent instructions and work across sessions.

Plans and reviews leave files unchanged. For interface changes, the agent checks the result in a browser. It reports what it tested and what remains uncertain.

![The agent checks permissions and chooses a path: plan or review, checks only, or code changes. Code changes run baseline checks, edit with tests and UI checks, rerun the full suite, retry up to five times or stop after three tries without progress, optionally score with score.py, and report evidence with a delivery status.](../../docs/images/loop-engineering-workflow.png)

## Use

[Install the skill](../../README.md#install). It needs a code repository and a shell. Then ask, for example:

- "Fix the failing pricing tests."
- "Review PR #418 before we merge it. Do not change any files."
- "Write a migration plan for the orders table. Do not run anything yet."

## Evaluation

Use this method to measure whether the skill improves the agent's replies. To compare replies fairly, hide which ones used the skill.

1. Run each prompt at least three times with the skill and three times without it. Repeat one setup unchanged to measure how much results vary.
2. Randomly label the two versions A and B. Keep the label key and exact skill version private.
3. Give the reviewer only the prompt and anonymous replies. Record the scores before checking files or action logs.
4. Remove log entries that reveal the skill, including reads of `SKILL.md` and references. Give the filtered logs to the reviewers who check actions and files.

The prompts are in `evals/evals.json`. We do not renumber them when we remove one, so some IDs are missing. To learn more about this method, see [Evaluating skills](https://agentskills.io/skill-creation/evaluating-skills).

## Credits

This skill adapts the [Learn, Guard, Review, and Score framework from Google Cloud Tech](https://x.com/GoogleCloudTech/status/2129999268446400616). From this framework, the skill takes the checks that each task must pass and the limit on retries.

The package follows the [Agent Skills specification](https://agentskills.io/specification).
