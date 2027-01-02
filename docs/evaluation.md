# How well the skills work

A real agent works on 38 cases, and code checks its files, commands and reply. This page shows the results and what we learned from them.

## Results

In January 2027, Claude Haiku 5.5 worked on each case 8 times. In 299 of 304 runs, every check passed.

| Skill | Runs that passed every check |
|---|---:|
| loop-engineering | 151/152 |
| persistent-agent | 37/40 |
| spec-relay | 111/112 |

We then changed the text for four of the five failed runs. This table does not show the effect of those changes.

These cases also helped us to improve the skills, so results for new tasks can be lower. We tested one small model. Test again before you rely on the results with another model.

## What we learned

- **Ask for a fixed line, not a conditional one.** Agents often forgot "if a check needs approval, ask for it". They wrote the line in all 24 test runs when every report had to end with `Approval needed: …` or `Approval needed: none.`
- **Put a rule where the agent makes the choice.** A reminder that looked like a repeat was the one that worked.
- **Write the script path in the command.** Agents lost the path when it was in a shell variable.
- **Read the log before you change a skill.** Many failures were mistakes in our graders, not in the agent's work.

## Protect important rules with settings

A skill is not a guarantee. To stop an agent from changing your rule files without approval, add this to `.claude/settings.json`:

```json
{
  "permissions": {
    "ask": ["Edit(AGENTS.md)", "Edit(CLAUDE.md)"]
  },
  "sandbox": {
    "enabled": true,
    "filesystem": {
      "denyWrite": ["./AGENTS.md", "./CLAUDE.md"]
    }
  }
}
```

The first part covers the edit tools. The second covers shell commands.

## Held-out cases

`spec-relay:12` and `loop-engineering:20` have never influenced a skill. If you change a skill because of one of them, replace that case.

To run the cases, see [Test how an agent behaves](../README.md#test-how-an-agent-behaves).
