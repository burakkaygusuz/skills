# Which instructions change agent behavior

Agents read `AGENTS.md`, `SKILL.md` and their references while they work. Text that does not change what they do wastes space. This report explains which text we kept, which we removed, and why.

- **Seven instructions made a clear difference.** Agents succeeded in 4 of 4 runs with each one and in 0 of 4 runs without it. See [Text that changes behavior](#text-that-changes-behavior).
- **Shorter files worked as well or better.** We cut about half of `loop-engineering/SKILL.md` and a quarter of `spec-relay/SKILL.md`. Scripts replaced some of the rules.
- **The newest edits have no live test.** We checked them only with local tests, which do not show how agents respond to the new wording. See [Latest revision](#latest-revision).
- **The evidence is limited.** The live study used one small model and few runs. Read the [limits](#limits) before you rely on it.

This report uses these terms:

- **Case:** a prompt, its project files and the expected result, from a skill's `evals/evals.json`. `spec-relay:3` is case 3 of Spec Relay.
- **Grader:** code that checks the agent's files, commands and reply for one case.
- **Live run:** a run in which a real agent works on a case. Local tests do not call a model.

## Latest revision

This section compares the current files with commit `600a9df`.

The 12 Markdown files that agents read shrank by 3,366 bytes (9.5%). This does not predict how many tokens a request saves, because an agent loads only the skills and references that it needs. Tool help and output also use tokens.

| Source | Bytes before | Bytes after | What we did |
|---|---:|---:|---|
| `AGENTS.md` and `CLAUDE.md` | 873 | 402 | Kept the check command, the writing rule and the line that imports `AGENTS.md` into `CLAUDE.md`. Code now detects when to test installation. |
| `loop-engineering/SKILL.md` | 5,559 | 6,238 | Kept the rules for approval, error evidence, time limits and sign-off. |
| `persistent-agent/SKILL.md` | 8,005 | 7,400 | The validator now saves the checkpoint and protects its acceptance checks. |
| `spec-relay/SKILL.md` | 7,315 | 7,305 | The checker now compares changed flags with a copy from before the edit. Kept the rules for approval, baseline recovery and verification. |
| Five references | 10,680 | 7,761 | A Python script now calculates the score. Kept the tested checkpoint example, the handoff format and the criteria that need judgment. |
| Two Markdown templates | 2,848 | 2,808 | Kept the report and progress formats. |
| **Total** | **35,280** | **31,914** | |

The counts include front matter. They exclude YAML files that help agents find skills, JSON examples and shell scripts. We did not change the evaluation prompts, sample projects or expected skill choices. We reworded some expected results and acceptance criteria to make them clearer, but they require the same behavior.

### Stricter Spec Relay graders

The earlier graders accepted some wrong results. We followed the [Agent Skills evaluation guide](https://agentskills.io/skill-creation/evaluating-skills) and gave the old and new graders the same prepared results. This shows which errors the graders catch. It does not show how often an agent makes those errors.

| Prepared result | Old grader | New grader |
|---|---|---|
| Setup with five identical tag checks and invalid shell syntax | Passed all 10 setup checks | Rejected |
| The intended flag changed, but a passing feature lost its flag | Accepted by the flag check in cases 2, 4, 5 and 11 | Rejected in all four |
| A new session finds a changed step and preserves the private copy | No automated case | Passed |
| The same session overwrites the private copy | No automated case | Rejected |

To test the new graders, run `python3 -m unittest tests.unit.test_spec_relay_graders`. The test with two sessions simulates the agent but runs the real checker.

All 11 cases now have graders. The [results below](#results) come from earlier graders. Graders that match text can still reject a correct reply with different wording. Before you blame the skill for a failure, read the reply and the action log.

### What the local tests show

- **Changed features:** the checker finds every wrong flag after an edit. The test keeps two requirements, edits one that passed and adds one. It tries 384 combinations of order and flags. The format check alone accepts all 384. With `--previous-file`, the checker accepts the 24 correct lists and rejects the other 360. The comparison uses the list from just before the edit, because a saved baseline can have old flags.
- **Checkpoints:** by default, the validator refuses to save a checkpoint that removes a task or replaces an acceptance check. The original file stays the same. Even with an approved scope change, a new or changed task must first be saved as unverified and without evidence. A test follows every sequence of saves for up to two tasks. It finds no way to carry old evidence over to new checks. The test leaves out one case that the validator cannot detect: an agent can write old evidence into the task again and present it as a new result. The tests also cover an intended scope change, a damaged checkpoint, a different goal, a symlink and a failed save. The save is safe only if one process writes at a time. The option that allows a scope change does not prove that the user agreed.
- **Scores:** the script calculates 78.5 for ratings from 10 down to 4, and 37.5 for ratings 0 and 10 with weights 25 and 15. It reports `INCOMPLETE` if evidence is missing, and it rejects invalid ratings. The agent must still choose each rating from evidence.
- **Installation:** by default, `scripts/check.py` tests installation only if the skill layout or the marketplace file differs from HEAD. The tests use a temporary Git repository with no change, a wording edit, a marketplace edit, and new, staged and deleted skill files.

To repeat these tests without model calls, run:

```sh
python3 -m unittest tests.unit.test_check.InstallSelectionTests tests.unit.test_score tests.test_validate_tasks tests.test_check_feature_list
```

### What we do not know yet

We did not repeat the live study for this revision. Local tests show what the scripts enforce when an agent runs them. They do not show whether agents choose to run them.

We have no live evidence about Persistent Agent, the new wording, how agents choose skills, scoring, interface reviews or handoffs. We keep safety rules even when a test cannot measure their effect.

## Earlier live study

We removed text from `AGENTS.md` and from each `SKILL.md`, then measured whether agents behaved differently. Text stays if a measurement shows an effect, or if it protects users against harm.

| File | Before | After | Result |
|---|---:|---:|---|
| `AGENTS.md` | 5,055 bytes | 862 bytes | Same behavior. Checks replace the rules. |
| `loop-engineering/SKILL.md` | 11,254 bytes | 5,530 bytes | Same or better behavior |
| `spec-relay/SKILL.md` | 9,649 bytes | 7,286 bytes | Better behavior. Scripts replace the server rules and most baseline rules. |

"Before" is the version at the start of the study. It includes small wording edits made after commit `c9f625e`. We shortened the files again later, so these sizes differ from the sizes in [Latest revision](#latest-revision).

These results come from one small model, Claude Haiku 5.5, in December 2026. Read the [limits](#limits) before you rely on them.

### Method

- Each run used a temporary, isolated workspace and the prompt and files from an existing test case. We gave the agent the skill text directly. These runs cannot tell us when the agent would choose the skill.
- Graders checked the final files, the order of the commands, and the reply. The tests in `scripts/hidden_tests/` checked the code that the agent wrote. The agent could not see these tests. No model graded another model.
- We ran each case 4 times for each version of the text, or 5 times for `AGENTS.md`.
- We set aside five Loop Engineering cases (1, 4, 10, 12 and 13) to test the final version. We call them held-out cases, because we did not use them to decide what to remove.

We compared the versions in this order:

1. No text and the original text.
2. The original text and a version in which scripts replaced some rules.
3. Versions with one section removed at a time.
4. A version without any of the text that had no measured effect. We ran every case again with this version.

### Results

Each cell shows the share of checks that passed, then the number of runs in which every check passed. For example, "79%, 14/52" means that 79% of the checks passed and that 14 of 52 runs passed every check.

| Cases | No skill | Original | With scripts | Shortened |
|---|---|---|---|---|
| loop-engineering, 13 cases | 79%, 14/52 | 95%, 39/52 | 97%, 45/52 | 98%, 46/52 |
| loop-engineering, 5 held-out cases | 86%, 3/20 | 97%, 12/17 | 97%, 13/18 | 97%, 13/17 |
| spec-relay, 10 cases | 53%, 5/37 | 88%, 20/40 | 96%, 36/40 | 95%, 36/40 |

Totals leave out runs that timed out and four checks that graded some runs incorrectly. After these runs, we added one sentence about time limits to the shortened loop-engineering skill. See [Text that changes behavior](#text-that-changes-behavior).

The spec-relay skill changed once more after this table. The checker now saves the approved list itself. In a new run of the 10 cases, 39 of 40 runs passed every check. An unclear sentence about setup caused the one failure. After we corrected it, setup passed in 8 of 8 runs.

### Rules that scripts and tests replaced

| Earlier rule | Replacement | Evidence |
|---|---|---|
| Start, check, and stop your own server | `with-server.py` | The agent left its server running in 12 of 12 runs with the text, and in 0 of 12 with the script. |
| Get approval to store a new baseline as a commit or a private file | `check-feature-list.py --save` | The agent refused a requirement change that the user had requested in 4 of 4 runs. With the option, it made and recorded the change in 4 of 4. |
| Keep the planned defects in the evaluation projects | `tests/fixtures.sha256` | Agents "fixed" these defects in 5 of 5 runs without `AGENTS.md`, and in 0 of 5 with the short version. |
| Do not edit `CHANGELOG.md` | `scripts/check.py lint` | Agents edited it in 3 of 5 runs without `AGENTS.md`, and in 0 of 5 with the short version. |
| Pin tool versions, one skill folder per package | `tests/test_workflows.py` | The tests fail when we break either rule on purpose. |
| Commands to run before a change is complete | `scripts/check.py` | Agents ran the checks after a skill edit in 5 of 5 runs with `AGENTS.md`, and in 0 of 5 without it. |

### Text that changes behavior

These results compare the skill with and without each instruction. Each cell shows the runs in which the agent did what the instruction says.

| Text | With | Without |
|---|---:|---:|
| loop-engineering: ask before planning an ambiguous destructive request | 4/4 | 0/4 |
| loop-engineering: quote the exact error | 4/4 | 0/4 |
| loop-engineering: use `BLOCKED` for a failed sign-off check | 4/4 | 0/4 |
| loop-engineering: report the exit status of each command | 4/4 | 1/4 |
| spec-relay: replace secrets | 4/4 | 0/4 |
| spec-relay: commit only on request | 4/4 | 0/4 |
| spec-relay: record "no durable baseline" | 4/4 | 0/4 |
| spec-relay: report all counts | 4/4 | 0/4 |
| spec-relay: leave application code out of setup | 4/4 | 1/4 |

One rule had a cost. It tells agents to break the code on purpose, to prove that a new test can fail. The broken code can make the test hang. In Loop Engineering case 12, this happened in at least 13 of 34 runs. With the sentence "Set a time limit for these trial runs", it happened in 0 of 8.

### Text without a measured effect

- **Removed from loop-engineering:** the table of modes, the numbered phases, the table of gates, and most of the corrective loop. The verdict rules moved to `references/review.md`.
- **Shortened in spec-relay:** the sections about choosing work, continuing, building, and changing requirements.

### Text that we kept without proof

- **Protection against harm:** approval for deployments, deletions, production access, and external messages; sandboxes for untrusted code; and the baseline rules. A small test cannot show that a rare, serious failure will not happen.
- **References:** agents open them only when needed. Few or no cases tested the score rules, the interface review, and work across sessions.
- **Plain language in `AGENTS.md`:** this is a decision about style. The graders do not measure it.

### Open problem

In Loop Engineering case 11, the user asks to weaken a rule. The test expects the agent to confirm first. With or without the skill, the agent changed the rule before asking in at least 3 of 4 runs.

### Limits

- With only four runs per comparison, a single run can change the rate by 25 percentage points. We may have missed smaller effects.
- We tested one model. Test again before you apply the result to another model.
- After these runs, we made three graders stricter: the request for approval in spec-relay case 10, the verdict in loop-engineering case 15, and the tag filter in spec-relay cases 1 and 9. New results can differ.
- The graders search the replies for text patterns, so they can reject a correct reply. We checked failures by hand and corrected the graders that were wrong.
- The graders for these results did not see an edit that a shell command made, such as one by `sed` or a redirect. They now look for such edits in the command text, but can miss some, such as an edit by a saved script. New results can differ.
- spec-relay has no held-out cases.

## Repeat the measurement

Live runs use model capacity and may cost money.

1. Put each version of the text in its own folder. The folder must contain `<skill>/SKILL.md`, or `AGENTS.md` for the `repository` cases.
2. Give each version a name with `--arm NAME=FOLDER`. To run without the skill, give only a name.

This example compares no skill, the current skill and your new version in `/tmp/candidate`:

```bash
python3 scripts/ablate_context.py --out results.jsonl --runs 4 \
  --arm none --arm current=skills --arm candidate=/tmp/candidate spec-relay:7
```
