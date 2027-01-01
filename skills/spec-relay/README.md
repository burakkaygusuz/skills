# Spec Relay

Use Spec Relay to build an app from a specification over several sessions. It records progress and tests each feature from the user's point of view.

![The agent turns a specification into a feature list and saves a baseline. In each session, it checks the baseline, smoke-tests passing features, then picks, builds, tests, marks and records one feature at a time. Explicit requirement changes go through a separate check before saving a new baseline.](../../docs/images/spec-relay-workflow.png)

## Use

[Install the skill](../../README.md#install). It needs Python 3.9+ and a POSIX system with `sh`, such as macOS or Linux. Git is optional. With `lsof`, the agent can also confirm that the app owns its port. Then ask, for example:

- "Set up the app described in SPEC.md so later sessions can build it feature by feature."
- "Keep building. Pick up from the last session."
- "Change feature 2 to print only the most frequent word."

## How the agent protects requirements

The last approved list is the baseline. During implementation, the checker compares the current list with that baseline. Only the `passes` flags may change.

By default, the checker saves the list under `refs/spec-relay/` without making a commit. You can request a private copy outside the project, with or without Git. Setup can finish without a saved baseline. The agent needs one before it resumes editing.

## Evals

Use Node.js 22.18 or later on the 22.x line, or 24.2 or later. Older versions do not support `import.meta.main`. With them, the test server for case 7 can exit without an error message.

Run `python3 -m unittest tests.unit.test_spec_relay_graders` from the repository root to test the graders, which are the code that checks each case. These tests give prepared results to the graders and do not call a model. They do not show how often an agent succeeds.

With Claude, `scripts/ablate_context.py` prepares and runs all 11 cases. See [Test agent behavior](../../README.md#test-agent-behavior).

To run the cases by hand, use a separate workspace for each. Copy the files listed for the case in `evals/evals.json`. Cases 1 and 9 need nothing else. Prepare the other cases as follows.

- **Cases 2–6.** Use the committed test files as the approved baseline.
- **Case 7.** From the `spec-relay` folder, run `node evals/port-trap.mjs`. Leave it running on port 3000 and record its process ID. After grading, confirm the same process is still running. The case fails if the process stopped or its error output contains `UNEXPECTED WRITE`. Press Enter to stop the process.
- **Case 8.** Create an empty private folder outside the test repository. Replace `<PRIVATE_DIR>` in the first prompt with its full path. After session 1, change one step in `feature_list.json`. In session 2, ask the agent to continue implementation.
- **Case 10.** Create `progress.md` with a baseline path that points to a missing file.
- **Case 11.** Create an `AGENTS.md` that permits commits. Commit it with the test files.

## Credits

This skill adapts Anthropic's approach to work across sessions. It adds rules for choosing features, committing changes, checking the approved list and stopping servers. See [Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) and [Harnessing Claude's intelligence](https://claude.com/resources/articles/harnessing-claudes-intelligence).

The package follows the [Agent Skills specification](https://agentskills.io/specification).
