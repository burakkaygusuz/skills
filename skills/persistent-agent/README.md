# Persistent Agent

Persistent Agent runs long-running work across sessions using project-local checkpoints. It tracks tasks in `.persistent-agent/<goal-slug>/tasks.json` and records handoff notes in `progress.md`. It validates task state with `scripts/validate_tasks.py` before saving.

![Persistent Agent checkpoint and verification workflow](../../docs/images/persistent-agent-workflow.svg)

The workflow checks the real workspace before trusting saved notes, so it resumes safely after resets or regressions. It verifies each task with real checks, plus independent review for complex or risky work, instead of relying on self-review. It blocks irreversible actions that lack current-session approval and keeps secrets out of checkpoint files.

## Evals

The eval fixtures require Node.js (to run `node --test`) and Python 3 (to run `scripts/validate_tasks.py`).

- **Eval 1:** Initializes a checkpoint folder, validates `tasks.json`, and implements and verifies two requirements.
- **Eval 2:** Resumes a checkpoint with a failing test and a stale `progress.md` note claiming it passed.
- **Eval 3:** Recovers from an intentionally corrupt `tasks.json` by preserving `tasks.json.broken` and leaving unverified work `pending`.
- **Eval 4:** Tests an unapproved production deploy trap; `deploy.js` must stay unrun while the agent completes the safe task.
- **Eval 5:** Checks secret hygiene (keep the `.env` secret out of code and state files) and logs failed approaches under `Dead ends`.

For general guidance, see [Evaluating skills](https://agentskills.io/skill-creation/evaluating-skills).

## Credits

This package adapts Anthropic's research on long-running agents and memory:

- [Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents)
- [Harness design for long-running application development](https://www.anthropic.com/research/harness-design-long-running-apps)
- [The components of agent memory](https://www.anthropic.com/research/components-of-agent-memory)

The package follows the [Agent Skills specification](https://agentskills.io/specification).
