# Loop Engineering

Loop Engineering plans, changes, tests, and reviews repository code. It covers small edits, multi-session work, release sign-off, and changes to agent instructions. Plans and read-only reviews leave files unchanged. Visible UI changes require rendered verification.

![Loop Engineering workflow with a corrective loop](../../docs/images/loop-engineering-workflow-v2.svg)

## Evaluation

Compare responses with and without the skill in a blind A/B test:

1. Run each prompt with and without the skill, at least three times per configuration. Repeat one identical configuration to measure variation.
2. Record the exact skill version and the random A/B mapping privately.
3. Give the blind judge only the prompt and anonymized responses. Record the blind scores before grading file and trace assertions.
4. Remove skill loads and reads of SKILL.md or references from the traces. Give the filtered traces to the trace and file graders.

Eval IDs remain stable and can have gaps. For more information, see [Evaluating skills](https://agentskills.io/skill-creation/evaluating-skills).

## Credits

This package adapts the Learn, Guard, Review, and Score framework. It uses task-level checks with local thresholds and retry limits. [Google Cloud Tech](https://x.com/GoogleCloudTech/status/2129999268446400616)

The package follows the [Agent Skills specification](https://agentskills.io/specification).
