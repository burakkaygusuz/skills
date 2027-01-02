# Skills

Three skills for coding agents. Choose the one that fits the work. Each follows the [Agent Skills format](https://agentskills.io/specification) and works on its own.

| Skill | When to use it |
|---|---|
| [loop-engineering](skills/loop-engineering/README.md) | You want one code change, plan, review or check, with evidence that it works. |
| [persistent-agent](skills/persistent-agent/README.md) | The work is long, such as a migration or a report, and must continue in later sessions. |
| [spec-relay](skills/spec-relay/README.md) | You want to build an app from a specification, one tested feature at a time. |

## Install

For Claude Code or Codex, run the first command once. Then run only the lines for the skills you want.

### Claude Code

```text
/plugin marketplace add burakkaygusuz/skills
/plugin install loop-engineering@burakkaygusuz-skills
/plugin install persistent-agent@burakkaygusuz-skills
/plugin install spec-relay@burakkaygusuz-skills
```

Each plugin also installs an agent with the same name. It follows the skill in its own context and reports back, which keeps long work out of your main conversation. To use it, mention it in your request:

```text
@agent-loop-engineering:loop-engineering fix the failing pricing tests
```

The agent cannot ask you questions while it works. If it needs approval, it skips that step and returns the question in its report.

If you copy a skill folder instead of installing the plugin, also copy its `agents/<skill>.md` to `.claude/agents/`.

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

## Contribute

### Check your change

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22.18+ on the 22.x line or 24.2+, ShellCheck and actionlint.

```bash
python3 scripts/check.py            # lint, tests and skill rules
python3 scripts/check.py test       # one group: lint, test, skills or install
```

Run `install` if you change the plugin layout. It needs Claude Code and Codex.

### Test how an agent behaves

This command gives a real agent a prompt and a sample project, then grades its work. Sign in to Claude Code first. Each run costs about one cent with the default model.

```bash
python3 scripts/evaluate.py spec-relay:3        # one case
python3 scripts/evaluate.py spec-relay          # every case of one skill
python3 scripts/evaluate.py --runs 4            # every case of every skill, 4 times
```

The command names each failed check, counts the runs that passed and saves the full logs to `evaluation.jsonl`. The cases are in `skills/<skill>/evals/evals.json`, and the graders are in `scripts/graders.py`.

To compare versions of a skill, put each version in its own folder and name it with `--arm`:

```bash
python3 scripts/evaluate.py --runs 4 --arm none --arm current=skills --arm new=/tmp/skills spec-relay:3
```

See our [results and what we learned](docs/evaluation.md).

### Name your pull request

Write the title as `type(scope): description`. If you change a skill, the type sets the next version:

- `fix`, `perf` or `revert`: patch
- `feat`: minor
- any type with `!`, as in `feat(spec-relay)!: description`: major

Other types, and changes outside `skills/` or in `evals/`, do not start a release.

## License

[MIT](LICENSE)
