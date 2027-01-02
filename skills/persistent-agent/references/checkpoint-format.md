# Checkpoint format

## `tasks.json`

Replace the sample values. `constraints`, `setup` and `baseline` are optional. Every other field is required.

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

- `status` is `pending`, `in_progress`, `passed` or `blocked`. Only one task can be `in_progress`.
- `evidence` needs at least one entry if the task is `passed`. Write each entry as `<check>: <observed result> (<file or log path>)`.
- `blocker` gives the reason if the task is `blocked`. Otherwise it is `null`.

## `progress.md`

Append one entry for each save.

```markdown
## <UTC timestamp> — <task ID> — <status>

- Changed: <paths, Git revision if available, decisions>
- Verified: <command or manual steps, observed result, evidence path>
- Dead ends: <approaches tried that failed and why, or none>
- Open issues: <failures, untested steps, blockers, or none>
- Next step: <first concrete action and expected result>
```
