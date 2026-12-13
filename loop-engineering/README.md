# loop-engineering

An agent skill that plans, changes, tests, and reviews code in a repository. It finishes only with evidence: passing checks, an inspected diff, and a visual check for UI changes.

## When it triggers

Feature work, bug and security fixes, failing tests, refactors, renames, migration plans, and diff or pull request reviews. It also covers resuming multi-session work, release sign-off reports, and edits to AGENTS.md, skills, prompts, or MCP configuration. It does not trigger for general questions or work outside a repository.

The evals follow [Evaluating skills](https://agentskills.io/skill-creation/evaluating-skills): run each prompt with and without the skill, then grade the outputs against the assertions.

## Credits

Adapted from the Learn, Guard, Review, and Score framework by [Google Cloud Tech](https://x.com/GoogleCloudTech/status/2129999268446400616). See the Provenance section in `SKILL.md`.
