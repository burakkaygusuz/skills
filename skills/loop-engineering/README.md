# Loop Engineering

Use Loop Engineering for one code change, plan, review or release check. The agent shows which checks it ran and what remains uncertain.

![The agent checks permissions and chooses a path: plan or review, checks only, or code changes. Code changes run baseline checks, edit with tests and UI checks, rerun the full suite, retry up to five times or stop after three tries without progress, optionally score with score.py, and report evidence with a delivery status.](../../docs/images/loop-engineering-workflow.png)

The image shows an earlier version. The skill no longer has the optional score or the status `COMPLETED WITH LIMITATIONS`.

[Install the skill](../../README.md#install). Then ask, for example:

- "Fix the failing pricing tests."
- "Review PR #418 before we merge it."
- "Write a migration plan for the orders table. Do not run anything yet."

## Credits

This skill adapts the [Learn, Guard, Review, and Score framework from Google Cloud Tech](https://x.com/GoogleCloudTech/status/2129999268446400616). It takes the checks that each task must pass and the limit on retries.
