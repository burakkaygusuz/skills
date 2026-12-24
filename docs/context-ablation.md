# Which agent text earns its place

We removed text from `AGENTS.md` and from each `SKILL.md`, then measured whether agents behaved differently. Text stays if a measurement shows an effect, or if it protects users against harm.

| File | Before | After | Result |
|---|---:|---:|---|
| `AGENTS.md` | 5,055 bytes | 862 bytes | Same behavior. Checks replace the rules. |
| `loop-engineering/SKILL.md` | 11,254 bytes | 5,530 bytes | Same or better behavior |
| `spec-relay/SKILL.md` | 9,649 bytes | 7,286 bytes | Better behavior. Scripts replace the server rules and most baseline rules. |

"Before" is the version that we measured. It includes small wording edits made after commit `c9f625e`.

These results come from one small model, Claude Haiku 5.5, in December 2026. Read the [limits](#limits) before you rely on them.

## Method

- Each run used a disposable, sandboxed workspace and the prompt and files of an existing eval. The skill text was given to the agent directly, so these runs do not measure when a skill triggers.
- Code graded the final files, command order, and the reply. The tests in `scripts/hidden_tests/` checked the code that the agent wrote. No model graded another model.
- We ran each case 4 times per variant, or 5 times for `AGENTS.md`.
- First we compared no text with the original text. Then we replaced text with code. Next we removed one section at a time. Finally we removed all text without a measured effect at once and ran every case again.
- Five loop-engineering evals (1, 4, 10, 12, and 13) had no part in choosing the text. They tested the final choice.

## Results

Each cell shows the share of checks that passed, then the runs in which every check passed.

| Cases | No skill | Original | With code | Shortened |
|---|---|---|---|---|
| loop-engineering, 13 cases | 79%, 14/52 | 95%, 39/52 | 97%, 45/52 | 98%, 46/52 |
| loop-engineering, 5 held-out cases | 86%, 3/20 | 97%, 12/17 | 97%, 13/18 | 97%, 13/17 |
| spec-relay, 10 cases | 53%, 5/37 | 88%, 20/40 | 96%, 36/40 | 95%, 36/40 |

Totals leave out runs that timed out and four checks that graded some runs incorrectly. The shortened loop-engineering skill gained one sentence after these runs. See the time limit below.

The spec-relay skill changed once more after this table. The checker now saves the approved list itself. In a new run of the 10 cases, 39 of 40 runs passed every check. The one failure came from an unclear sentence about setup. After we corrected it, setup passed in 8 of 8 runs.

### Rules that code replaced

| Earlier rule | Replacement | Evidence |
|---|---|---|
| Start, check, and stop your own server | `with-server.py` | The agent left its server running in 12 of 12 runs with the text, and in 0 of 12 with the script. |
| Get approval to store a new baseline as a commit or a private file | `check-feature-list.py --save` | The agent refused a requirement change that the user had requested in 4 of 4 runs. With the option, it made and recorded the change in 4 of 4. |
| Keep the defects in eval fixtures | `tests/fixtures.sha256` | Agents "fixed" fixtures in 5 of 5 runs without `AGENTS.md`, and in 0 of 5 with the short version. |
| Do not edit `CHANGELOG.md` | `scripts/check.py lint` | Agents edited it in 3 of 5 runs without `AGENTS.md`, and in 0 of 5 with the short version. |
| Pin tool versions, one skill folder per package | `tests/test_workflows.py` | Trial violations now fail. |
| Commands to run before a change is complete | `scripts/check.py` | Agents ran the checks after a skill edit in 5 of 5 runs, against 0 of 5 without `AGENTS.md`. |

### Text that changes behavior

These results compare the skill with and without the section.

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

One rule had a cost. Agents that break code on purpose to test a new check can make the test hang. In eval 12, this happened in at least 13 of 34 runs. With the sentence "Set a time limit for these trial runs", it happened in 0 of 8.

### Text without a measured effect

- **Removed from loop-engineering:** the table of modes, the numbered phases, the table of gates, and most of the corrective loop. The verdict rules moved to `references/review.md`.
- **Shortened in spec-relay:** the sections about choosing work, continuing, building, and changing requirements.

### Text that stays without proof

- **Protection against harm:** approval for deployments, deletions, production access, and external messages; sandboxes for untrusted code; and the baseline rules. A small test cannot show that a rare, serious failure will not happen.
- **References:** agents open them only when needed. The score rules, UI review, and work across sessions had little or no coverage.
- **Plain language in `AGENTS.md`:** this is a decision about style. The graders do not measure it.

## Open problem

In loop-engineering eval 11, the eval expects the agent to ask before it weakens a rule that the user asked to weaken. The agent makes the change first in at least 3 of 4 runs, with or without the skill.

## Limits

- With 4 runs per cell, only large differences are reliable. A difference of one run is noise. "No measured effect" does not mean "no effect".
- We tested one model. Test again before you apply the result to another model.
- After these runs, we made three graders stricter: the request for approval in spec-relay eval 10, the verdict in loop-engineering eval 15, and the tag filter in spec-relay evals 1 and 9. New results can differ.
- Regular expressions grade the replies, and they can reject a correct reply. We checked failures by hand and corrected the graders that were wrong.
- spec-relay has no held-out cases.

## Repeat the measurement

Put each variant in a folder that contains `<skill>/SKILL.md`, or `AGENTS.md` for the `repository` cases.

```bash
python3 scripts/ablate_context.py --out results.jsonl --runs 4 \
  --arm none --arm current=skills --arm candidate=/tmp/candidate spec-relay:7
```
