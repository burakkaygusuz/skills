# Save a checkpoint

## Fields in `tasks.json`

| Field | Required |
| --- | --- |
| `version` | Yes |
| `project` | Yes |
| `goal` | Yes |
| `tasks` | Yes |
| `constraints` | No |
| `setup` | No |
| `baseline` | No |

## Fields in each task

| Field | Required |
| --- | --- |
| `id` | Yes |
| `outcome` | Yes |
| `depends_on` | Yes |
| `acceptance` | Yes |
| `status` | Yes |
| `evidence` | Yes |
| `blocker` | Yes |

Set `blocker` to the reason if the task is `blocked`. Otherwise use `null`. A `passed` task needs at least one `evidence` entry.

### `evidence` format

Keep each entry short. Link to the log or file that shows the result.

```text
<check>: <observed result> (<file or log path>)
```

Record the Git revision and changed paths in `progress.md`. Leave them out of `tasks.json`.

### Example `tasks.json`

Replace the sample values with your project details.

```json
{
  "version": 1,
  "project": "inventory",
  "goal": "Export filtered inventory",
  "constraints": ["Preserve existing CSV columns"],
  "setup": ["Load the sample inventory"],
  "baseline": "Open the inventory list and confirm fixture rows appear",
  "tasks": [
    {
      "id": "T01",
      "outcome": "Export respects the active filter",
      "depends_on": [],
      "acceptance": [
        "Filter by one product code",
        "Export CSV",
        "Check that only that product appears and the column names match the sample"
      ],
      "status": "pending",
      "evidence": [],
      "blocker": null
    }
  ]
}
```

## `progress.md` entry template

```markdown
## <UTC timestamp> — <task ID> — <status>

- Changed: <paths, revision if available, decisions>
- Verified: <command or manual steps, observed result, evidence path>
- Dead ends: <approaches tried that failed and why, or none>
- Open issues: <failures, untested steps, uncertain results, blockers, or none>
- Next step: <first concrete action and expected result>
```
