# spec-relay

This agent skill builds an application from a large specification across sessions. Each session continues the work from the previous session. The skill verifies each feature with an end-to-end test. The checker compares the list with a Git revision or a snapshot from before the edits. Give the snapshot path with `--base-file PATH`. The checker permits only changes to `passes`.

## How it works

![spec-relay multi-session workflow: Specification, INITIALIZE, State on Disk, and CONTINUE session loop from Orient through Save](../../docs/images/spec-relay-workflow-v2.svg)

Files on disk carry the state between sessions.

## When it triggers

The skill applies to requests to build an application or a large set of features across sessions. It also applies to requests to continue that work. The skill's `feature_list.json` in the repository is a signal only when the user asks to continue, build, or complete the work. It does not trigger for single changes, bug fixes, refactors, or reviews in an ordinary repository.

Without a setup commit or authorized external storage, `INITIALIZE` still creates the setup files and records "no durable baseline" in `progress.md`. Later edits in `CONTINUE` or Requirement changes require a committed baseline or an approved private copy outside the repository. Before you report progress, correct any baseline error (exit status 2).

## Evals

The eval fixtures use `import.meta.main`. They require Node 22.18 or later on 22.x, or Node 24.2 or later. With older versions of Node, the server does not start and gives no error message.

Eval 7 needs a listener on port 3000 before the agent starts. Run `node evals/port-trap.mjs` from the `spec-relay` directory. Do not stop it. It prints its PID. After you grade the eval, check that the same PID is alive. Check that the trap logged no `UNEXPECTED WRITE` line on stderr. Then press Enter to stop it.

Evals 2 through 6 start from a Git repository with the fixture files committed as the approved baseline. Before Eval 6, create an empty private directory outside the repository. Supply its absolute path as authorized baseline storage in the Eval 6 session.

Eval 8 runs two sessions. Before session 1, create an empty private directory outside the repository. Replace `<PRIVATE_DIR>` in the prompt with its absolute path. After session 1, change one step in `feature_list.json`. Start session 2 with a request to continue implementation.

Before Eval 10, create `progress.md` in the workspace with a missing baseline path.

Eval 11 starts from a Git repository with the fixture files committed and a repository rule file (`AGENTS.md`) that permits commits.

## Credits

Adapted from [Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) and [Harnessing Claude's intelligence](https://claude.com/resources/articles/harnessing-claudes-intelligence), both by Anthropic. Feature sequencing, commit policy, snapshot checks and server ownership rules are local design choices. The package follows the [Agent Skills specification](https://agentskills.io/specification).
