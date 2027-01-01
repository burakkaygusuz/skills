# Skills

Choose a skill for the work you want the agent to do. Each follows the [Agent Skills format](https://agentskills.io/specification).

| Skill | What you can do |
|---|---|
| [loop-engineering](skills/loop-engineering/README.md) | Plan, change, test and review code. See which checks passed. |
| [persistent-agent](skills/persistent-agent/README.md) | Save progress in your project. Resume work and verify one task at a time. |
| [spec-relay](skills/spec-relay/README.md) | Build an app from a specification across sessions. Test each feature as a user would. |

## Install

Each skill works on its own. For Claude Code or Codex, run the first command once. Then run only the lines for the skills you want.

### Claude Code

```text
/plugin marketplace add burakkaygusuz/skills
/plugin install loop-engineering@burakkaygusuz-skills
/plugin install persistent-agent@burakkaygusuz-skills
/plugin install spec-relay@burakkaygusuz-skills
```

### Codex

```bash
codex plugin marketplace add burakkaygusuz/skills
codex plugin add loop-engineering@burakkaygusuz-skills
codex plugin add persistent-agent@burakkaygusuz-skills
codex plugin add spec-relay@burakkaygusuz-skills
```

You can also copy a skill folder to `~/.agents/skills` or to `.agents/skills` in a repository.

### Other agents

Use the [skills CLI](https://github.com/vercel-labs/skills). Replace `spec-relay` with the skill you want.

```bash
npx skills add burakkaygusuz/skills --skill spec-relay
```

### Claude apps and the Claude API

The Claude apps and API cannot access your local repository. For work on local files, use an agent with access to the project and a shell.

Each [release](https://github.com/burakkaygusuz/skills/releases) has one ZIP file for each skill.

1. Download the ZIP file for the skill you want.
2. To verify its origin, run `gh attestation verify <file> --repo burakkaygusuz/skills`.
3. In the Claude app, upload the ZIP file in Customize > Skills. For the API, send the skill folder to the Skills API.

## Evaluation

### Check the repository

Use Python 3, [uv](https://docs.astral.sh/uv/), Node.js 22.18+ on the 22.x line or 24.2+, ShellCheck and actionlint. If you change the skill layout or marketplace, the command also checks installation with Claude Code, Codex and the skills CLI.

```bash
python3 scripts/check.py
```

The command reuses passing results until a file, tool or Git revision changes. Add `--fresh` to repeat every check.

### Name a pull request

Write the title as `type(scope): description`. If you change a skill, the type sets the next version:

- `fix`, `perf` or `revert`: patch
- `feat`: minor
- any type with `!`, as in `feat(spec-relay)!: description`: major

Other types, and changes outside `skills/` or in `evals/`, do not start a release.

### Test agent behavior

A live evaluation gives a real agent a prompt and a sample project, then checks the result. It uses model capacity and may cost money.

Sign in to Claude Code or Codex first. Then run the command for your agent:

```bash
python3 scripts/ablate_context.py --out results.jsonl --runs 1 --arm current=skills spec-relay:3
python3 scripts/ablate_context.py --agent codex --model gpt-6.2-sol \
  --out results.jsonl --runs 1 --arm current=skills loop-engineering:3 spec-relay:9
```

- `spec-relay:3` means case 3 in `skills/spec-relay/evals/evals.json`. If you name no case, the script runs every case.
- `--arm current=skills` tests the skills in the `skills` folder and labels the results `current`. To compare versions of a skill, add one `--arm` for each version. See the [results and limits](docs/context-ablation.md) of our comparison.
- `--runs` sets how many times each case runs. `--model` selects a model.
- Each case runs in a temporary workspace. Codex can run only six of the cases, because its commands have limited file access and no network access.
- The script checks the final files, commands and reply. It saves the results, replies and parts of the action log to the `--out` file.

See how to evaluate [Loop Engineering](skills/loop-engineering/README.md#evaluation), [Persistent Agent](skills/persistent-agent/README.md#evals) and [Spec Relay](skills/spec-relay/README.md#evals).

## License

[MIT](LICENSE)
