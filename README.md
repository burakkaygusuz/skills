# Skills

Agent skills in the [Agent Skills](https://agentskills.io/specification) format.

## Skills

| Skill                                                 | Description                                                                                                               |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| [loop-engineering](skills/loop-engineering/README.md) | Plans, changes, tests, and reviews repository code. Requires evidence before completion.                                  |
| [persistent-agent](skills/persistent-agent/README.md) | Tracks and resumes long-running work across sessions with project-local checkpoints. Verifies each task before advancing. |
| [spec-relay](skills/spec-relay/README.md)             | Builds an application from a specification across sessions. Verifies one feature at a time.                               |

## Install

Each skill is independent. Install only the ones you need.

### Claude Code

Add this repository as a plugin marketplace, then install the skills you want.

```text
/plugin marketplace add burakkaygusuz/skills
/plugin install loop-engineering@burakkaygusuz-skills
/plugin install persistent-agent@burakkaygusuz-skills
/plugin install spec-relay@burakkaygusuz-skills
```

### Codex

Codex uses the same plugin marketplace. Add this repository, then install the skills you want.

```bash
codex plugin marketplace add burakkaygusuz/skills
codex plugin add loop-engineering@burakkaygusuz-skills
codex plugin add persistent-agent@burakkaygusuz-skills
codex plugin add spec-relay@burakkaygusuz-skills
```

You can also copy a skill folder to `~/.agents/skills` or to `.agents/skills` in a repository.

### Other agents

The [skills CLI](https://github.com/vercel-labs/skills) installs a skill for the agent you choose.

```bash
npx skills add burakkaygusuz/skills --skill spec-relay
```

### Claude apps and the Claude API

Each [release](https://github.com/burakkaygusuz/skills/releases) has one ZIP file for each skill.

1. Download the ZIP file for the skill you want.
2. To verify its origin, run `gh attestation verify <file> --repo burakkaygusuz/skills`.
3. In the Claude app, upload the ZIP file in Customize > Skills. For the API, send the skill folder to the Skills API.

The skills need a local project, such as a code repository, and a shell. The Claude apps and the Claude API cannot access a local repository.

## Evaluation

Run all repository checks. They need [uv](https://docs.astral.sh/uv/), Node.js 22.18+ or 24.2+, ShellCheck, and actionlint. A check that passed runs again only after a file, `HEAD`, or a tool changes. Add `--fresh` to repeat every check.

```bash
python3 scripts/check.py
```

Run selected evals with an authenticated Claude Code or Codex CLI. Pass `--model` to select a model. Live runs use model capacity and may incur charges.

```bash
python3 scripts/ablate_context.py --out results.jsonl --runs 1 --arm current=skills spec-relay:3
python3 scripts/ablate_context.py --agent codex --model gpt-6.2-sol \
  --out results.jsonl --runs 1 --arm current=skills loop-engineering:3 spec-relay:9
```

- Each case runs in a disposable workspace. In Codex, agent commands have limited filesystem access and no network access, so only six cases are available.
- Code checks the final files, the commands, and the reply. The output file contains the verdicts, the replies, and part of each trace.
- To measure which text changes agent behavior, compare several `--arm` variants. See the [results and limits](docs/context-ablation.md).

For the full evals, see the [blind A/B procedure for Loop Engineering](skills/loop-engineering/README.md#evaluation) and the [fixture setup for Spec Relay](skills/spec-relay/README.md#evals).

## License

[MIT](LICENSE)
