# Checkpoint Format

Use this reference when creating or updating `.persistent-agent/<goal-slug>/tasks.json` and `progress.md`. Run `scripts/validate_tasks.py` after every `tasks.json` change.

## `tasks.json` schema

### Top-level fields

| Field | Required | Type | Notes |
| --- | --- | --- | --- |
| `version` | Yes | integer | Always `1` (not a boolean). |
| `project` | Yes | string | Non-empty project identifier. |
| `goal` | Yes | string | Non-empty goal summary. |
| `tasks` | Yes | array | List of task objects. |
| `constraints` | No | array of strings | Scope limits and rules to preserve. |
| `setup` | No | array of strings | Commands or fixtures needed before work starts. |
| `baseline` | No | string | Quick check confirming the starting state works. |

### Task object fields

| Field | Required | Type | Notes |
| --- | --- | --- | --- |
| `id` | Yes | string | Unique non-empty identifier (such as `T01`). |
| `outcome` | Yes | string | Non-empty description of what the task achieves. |
| `depends_on` | Yes | array of strings | Prerequisite task IDs. Every ID must exist in `tasks`; no self-loops or cycles. All must be `passed` when this task is `in_progress`. A `passed` task can depend on a reopened task. |
| `acceptance` | Yes | array of strings | At least one acceptance check, whatever the `status`. Each check is a non-empty string. |
| `status` | Yes | string | One of `pending`, `in_progress`, `passed`, or `blocked`. |
| `evidence` | Yes | array of strings | Non-empty strings. Required to be non-empty when `status` is `passed`. |
| `blocker` | Yes | string or `null` | Non-empty string when `status` is `blocked`; `null` when `pending` or `in_progress`. |

### `evidence` format

Store each `evidence` item as one short string with a pointer instead of bulky output:

```text
<check>: <observed result> (<artifact or log path>)
```

Track git revisions and changed file paths in `progress.md` and git/workspace, not in `tasks.json`.

### Example `tasks.json`

Replace the example values for your project:

```json
{
  "version": 1,
  "project": "inventory",
  "goal": "Export filtered inventory",
  "constraints": ["Preserve existing CSV columns"],
  "setup": ["Use the documented local test fixture"],
  "baseline": "Open the inventory list and confirm fixture rows appear",
  "tasks": [
    {
      "id": "T01",
      "outcome": "Export respects the active filter",
      "depends_on": [],
      "acceptance": [
        "Filter to one SKU",
        "Export CSV",
        "Only that SKU appears and headers match the fixture"
      ],
      "status": "pending",
      "evidence": [],
      "blocker": null
    }
  ]
}
```

### Validation

Validate before replacing `tasks.json`:

```sh
python3 scripts/validate_tasks.py <path-to-tasks.json>
```

The script enforces valid UTF-8 JSON, required fields and types, unique IDs, existing acyclic `depends_on` IDs, at least one `acceptance` check per task, valid `status` values, at most one `in_progress` task total, `passed` dependencies for the `in_progress` task, non-empty `evidence` for `passed` tasks, non-empty `blocker` for `blocked` tasks, and `null` `blocker` for `pending` and `in_progress` tasks.

## `progress.md` entry template

Keep each entry compact. Store paths to logs and artifacts instead of pasting large outputs. If a saved note conflicts with verified workspace state, correct the note.

```markdown
## <UTC timestamp> — <task ID> — <status>

- Changed: <paths, revision if available, decisions>
- Verified: <command or manual steps, observed result, evidence path>
- Dead ends: <approaches tried that failed and why, or none>
- Open issues: <failures, unverified blind spots, uncertain effects, blockers, or none>
- Next step: <first concrete action and expected result>
```

## Design references

- [Anthropic, Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) — initialization, incremental work, progress logs, and end-to-end checks.
- [Anthropic, Harness design for long-running application development](https://www.anthropic.com/research/harness-design-long-running-apps) — independent skeptical verification, context reset vs. compaction, and removing stale scaffolding.
- [Anthropic, The components of agent memory](https://www.anthropic.com/research/components-of-agent-memory) — bounded preloaded index and correcting stale notes against verified evidence.
- [Agent Skills specification](https://agentskills.io/specification) — skill format and metadata. The state schema and non-code adaptations here are original.
