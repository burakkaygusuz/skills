# Score work and test agent behavior

## Give a score only when requested

If an independent reviewer scored the work, report that score. If the user set a target, say whether the score meets it. Keep the score separate from delivery status.

1. From the skill folder, run `python3 scripts/score.py -h` to see the seven categories, their order and their weights.
2. Rate each category from 0 to 10 using evidence. Use 0 for complete failure, 5 for major defects, 8 for minor gaps and 10 when every defined check passes. Explain intermediate ratings.
3. Run `python3 scripts/score.py` with the seven ratings in that order, for example `python3 scripts/score.py 8 7 9 8 7 NA 9`. Use `NA` if a category does not apply and `'?'` if you could not verify it. Explain each `NA` and `'?'`.
4. Report the script's result: a score out of 100, or `INCOMPLETE` if it cannot calculate one.

## Test changes to agent behavior

Use several unrelated tasks to test changes to instructions, skills, prompts, MCP settings or the tools that run agents.

- If available, run end-to-end benchmarks such as Terminal-Bench or DeepSWE in containers. Record which tasks succeed.
- Check the agent's action log with repeatable tests. For example, did it clarify an ambiguous request before editing? Did it test the result before delivery?
- Check tool choice, action order, what the agent remembers between turns and how it hands off work.
- If external benchmarks are unavailable, mark them `NOT RUN`. Run local evaluations and check the action logs. Limit conclusions to what you tested.
