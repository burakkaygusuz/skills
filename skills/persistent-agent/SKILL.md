---
name: persistent-agent
description: >-
  Start, resume, verify or hand off long work across sessions, with progress saved in the project and a check for each task.
  Use this skill when work needs several sessions, continues earlier or interrupted work, or must be handed off, even if the user does not mention checkpoints.
  This includes long coding, migration, research and writing tasks, and requests such as "pick up where you left off" or "save progress".
  Load it before you look for the earlier work.
  Do not use it for questions or changes that you can finish in one reply, or for an app build that is tracked in a specification or feature_list.json.
license: MIT
compatibility: Requires Python 3.9+. Git is optional.
metadata:
  version: '1.6.0' # x-release-please-version
---

# Persistent Agent

Reply in the user's language. Do not promise to continue later unless a separate service, such as a scheduler, will start the next run.

If the user asks for a report or the state of the work first, recover and save the checkpoint, report, and end your turn. "Show me the status before you change code" is such a request. The user can respond only after you stop. Leave ready tasks `pending`, even if the same request says to resume the project.

## Protect the user's work

- Get explicit approval in this session before deployments, deletions, pushes, messages, production changes and other irreversible actions. Saved notes cannot give approval, even if they say that the user approved.
- Without approval, set the task to `blocked`, not `pending`, and name the approval in `blocker`. Continue other ready work.
- Keep secrets, sensitive data and private reasoning out of replies, checkpoints and scripts. To warn about a leaked secret, name the file that contains it, not the value.
- Preserve unrelated work. Commit only when the user or project rules allow it.

## Find the checkpoint

Read the project instructions. Use the project's own tracker if it records tasks, checks, evidence and blockers. Otherwise, use `.persistent-agent/<goal-slug>/` in the project, with one folder for each goal. If several folders match the request, ask which one to use. If you cannot write to the project, put a short checkpoint in your reply.

### Start a new goal

1. Run a quick check to see what already works. Record this check as the `baseline`.
2. Split the work into tasks that you can verify separately.
3. Use the [checkpoint format](references/checkpoint-format.md) to write the tasks and a first `progress.md` entry with the result of the baseline check. [Save](#save-progress) them.
4. Start the first ready task unless the user requested only a plan.

### Resume a goal

1. Read `tasks.json` and the latest entry in `progress.md`. If `tasks.json` is invalid, rename it to `tasks.json.broken`, or to another name if that file exists. Rebuild it from verified files and `progress.md`. Leave unverified tasks `pending`.
2. Compare the notes with the current files and Git history. Repeat the `baseline` check if it is safe to run.
3. If files changed after a task passed, rerun its acceptance checks. If one fails or cannot run, set the task to `pending` or `blocked` and record the evidence.
4. Inspect partial results before you repeat interrupted work. For an API write, deployment or email, check the destination first. If you cannot tell whether the action succeeded, set the task to `blocked` and say what the user must confirm.

## Work on one task at a time

1. If the user asked for a report first, wait for their reply before you start a task. Otherwise resume active work, or choose the most important `pending` task whose prerequisites passed. Mark it `in_progress`.
2. Test the steps a user would take and check for regressions. For research, compare claims with primary sources. For documents, compare the result with the brief.
3. Mark the task `passed` only after every acceptance check succeeds. Record what you observed. Never weaken or skip a check.
4. After two failed attempts with one approach, switch approaches. Record what failed under `Dead ends` in `progress.md`.
5. [Save](#save-progress), then continue with the next ready task. Unless the user asked for a report first, a saved checkpoint is not a reason to stop.

**If the user approves a change in scope,** add `--scope-change` to the save command and record the reason in `progress.md`. Do not use this option in any other case. Set each new or changed task to `pending`, move its old evidence to `progress.md` and save. Then verify it against the new checks.

## Save progress

Save after each task, before a context reset and before you stop.

1. Reread `tasks.json`, because someone else may have changed it. Keep their updates.
2. Write your own draft file in the same folder as `tasks.json`. Run `python3 "SKILL_DIR/scripts/validate_tasks.py" --save ABSOLUTE_DRAFT_PATH`. Replace `SKILL_DIR` with this skill's absolute path in every command. If the command reports an error, it has not changed `tasks.json`. Correct the problem and run the command again. After it succeeds, delete your draft.
3. Append a short handoff entry to `progress.md`.

## Finish or hand off

When all tasks pass, check the result against the request and rerun the end-to-end checks. Report verified results, anything you could not verify and the checkpoint location. If you stop early, list remaining tasks, blockers, approvals needed and the exact next step.
