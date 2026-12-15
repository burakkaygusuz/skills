# loop-engineering

An agent skill that plans, changes, tests, and reviews code in a repository. It requires successful checks and a diff review. For UI changes, it also requires a visual check.

## How it works

![loop-engineering five-phase workflow: Task, 1. Learn, 2. Guard, 3. Review, 4. Score with retry loop to Guard, and 5. Deliver](../../docs/images/loop-engineering-workflow-v2.svg)

The mode decides which phases run. Plans and reviews do not edit files.

## When it triggers

Feature work, bug and security fixes, failing tests, refactors, renames, migration plans, and diff or pull request reviews. It also covers small edits, read-only plans, and read-only reviews. It continues code changes across sessions and helps prepare release sign-off reports. It applies to changes to AGENTS.md, skills, prompts, or MCP configuration. It does not trigger for general questions, non-code documents, or work outside a repository.

## Evaluation

Follow [Evaluating skills](https://agentskills.io/skill-creation/evaluating-skills). Run each prompt with and without the skill. In a private record, keep the exact skill version and the random A/B mapping. Give the blind judge only the prompt and anonymized responses. Score file and trace assertions separately after recording the blind scores. Remove skill loads and reads of SKILL.md or reference files from traces. Give the resulting traces to the trace and file graders. Run each eval at least 3 times per configuration. Repeat one identical configuration to measure variation in the results. Eval ids are stable identifiers. The ids can have gaps between them.

## Credits

Adapted from the Learn, Guard, Review, and Score framework by [Google Cloud Tech](https://x.com/GoogleCloudTech/status/2129999268446400616). This adaptation uses task-level checks for individual runs. The thresholds, retry limits and workflow are local design choices. The package follows the [Agent Skills specification](https://agentskills.io/specification).
