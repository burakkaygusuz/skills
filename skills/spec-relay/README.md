# Spec Relay

Spec Relay builds an application from a large specification across sessions. It uses a feature list and progress notes to resume work. It verifies each feature with an end-to-end test.

![Spec Relay setup and continuation workflow](../../docs/images/spec-relay-workflow-v2.svg)

Spec Relay compares list changes with a pinned Git revision or an approved private copy. The comparison allows changes to `passes` only. Setup can finish without a durable baseline. Continuation needs verified baseline evidence before edits.

## Evals

The fixtures use `import.meta.main`. Use Node 22.18 or later on 22.x, or Node 24.2 or later. With older versions, the server exits without an error message.

- Evals 2 through 6 use fixture files committed as the approved baseline.
- Before Eval 6, create an empty private directory outside the fixture repository. Supply its absolute path as authorized baseline storage.
- Before Eval 7, run `node evals/port-trap.mjs` from the `spec-relay` directory. Keep the trap running on port 3000. Record its PID. After grading, verify that the same PID is alive. Check stderr for any `UNEXPECTED WRITE` line. Then press Enter to stop the trap.
- Before Eval 8, create an empty private directory outside the fixture repository. Replace `<PRIVATE_DIR>` in the first prompt with its absolute path. After session 1, change one step in `feature_list.json`. Start session 2 with a request to continue implementation.
- Before Eval 10, create `progress.md` in the workspace with a missing baseline path.
- Before Eval 11, commit the fixture files and an `AGENTS.md` that permits commits.

## Credits

This package adapts Anthropic's long-running agent harness. It uses local rules for feature order, commits, baseline checks, and server ownership. [Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents), [Harnessing Claude's intelligence](https://claude.com/resources/articles/harnessing-claudes-intelligence)

The package follows the [Agent Skills specification](https://agentskills.io/specification).
