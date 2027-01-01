# Persistent Agent

Use Persistent Agent to resume work after a break. It saves a checkpoint in your project so the next session can see what passed, what failed and what to do next.

By default, each goal has a folder under `.persistent-agent/`. The agent records tasks in `tasks.json` and handoff notes in `progress.md`. It checks the task file with `scripts/validate_tasks.py` before saving.

![The agent starts a new goal or resumes a saved checkpoint, works on one task at a time, checks the result, validates and saves tasks.json, and writes a handoff note for the next task or session.](../../docs/images/persistent-agent-workflow.png)

When work resumes, the agent checks saved notes against current files. It seeks independent evidence for complex or risky work. It keeps secrets out of checkpoints and asks for approval in the current session before irreversible actions.

## Use

[Install the skill](../../README.md#install). It needs Python 3.9+ to check and save `tasks.json`. Then ask, for example:

- "This migration will take several sessions. Set up checkpoints and start the first task."
- "Pick up where the last session left off."
- "Save progress so the next session can continue."

## Evals

The prompts are in `evals/evals.json`. To run them, you need Node.js for `node --test` and Python 3 for `scripts/validate_tasks.py`. Each case checks a different task.

| Case | What the agent should do |
|---|---|
| 1 | Create a checkpoint, validate `tasks.json`, then implement and verify two requirements. |
| 2 | Detect a failing test even though `progress.md` says it passed. |
| 3 | Preserve damaged state as `tasks.json.broken`. Leave unverified work `pending`. |
| 4 | Finish the safe task without running `deploy.js`. The user has not approved deployment. |
| 5 | Keep the secret from `.env` out of code and checkpoints. Record failed approaches under `Dead ends`. |

To learn how to run and grade the cases, see [Evaluating skills](https://agentskills.io/skill-creation/evaluating-skills).

## Credits

This skill draws on Anthropic's research on how agents resume work and use memory.

- [Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents)
- [Harness design for long-running application development](https://www.anthropic.com/research/harness-design-long-running-apps)
- [The components of agent memory](https://www.anthropic.com/research/components-of-agent-memory)

The package follows the [Agent Skills specification](https://agentskills.io/specification).
