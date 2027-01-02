# Persistent Agent

Use Persistent Agent for work that takes several sessions. It saves a checkpoint in your project, so the next session knows what passed, what failed and what to do next.

![The agent starts a new goal or resumes a saved checkpoint, works on one task at a time, checks the result, validates and saves tasks.json, and writes a handoff note for the next task or session.](../../docs/images/persistent-agent-workflow.png)

Each goal has a folder in `.persistent-agent/`. `tasks.json` holds the tasks, and `progress.md` holds the handoff notes. The agent keeps secrets out of both. It asks for approval again before deployments and other irreversible actions.

[Install the skill](../../README.md#install). It needs Python 3.9+. Then ask, for example:

- "This migration will take several sessions. Set up checkpoints and start the first task."
- "Pick up where the last session left off."
- "Save progress so the next session can continue."

## Credits

This skill draws on Anthropic's research about [long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents), [harness design](https://www.anthropic.com/research/harness-design-long-running-apps) and [agent memory](https://www.anthropic.com/research/components-of-agent-memory).
