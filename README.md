# Skills

Agent skills in the [Agent Skills](https://agentskills.io/specification) format.

## Skills

| Skill                                                 | Description                                                                                 |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| [loop-engineering](skills/loop-engineering/README.md) | Plans, changes, tests, and reviews repository code. Requires evidence before completion.    |
| [spec-relay](skills/spec-relay/README.md)             | Builds an application from a specification across sessions. Verifies one feature at a time. |

## Install

Each skill is independent. Install one skill or the two skills.

### Claude Code

Add this repository as a plugin marketplace. Then install a skill.

```text
/plugin marketplace add burakkaygusuz/skills
/plugin install loop-engineering@burakkaygusuz-skills
/plugin install spec-relay@burakkaygusuz-skills
```

### Codex

Codex reads the same plugin marketplace. Add this repository. Then install a skill.

```bash
codex plugin marketplace add burakkaygusuz/skills
codex plugin add loop-engineering@burakkaygusuz-skills
codex plugin add spec-relay@burakkaygusuz-skills
```

As an alternative, copy a skill folder to `~/.agents/skills` or to `.agents/skills` in a repository.

### Other agents

The [skills CLI](https://github.com/vercel-labs/skills) installs a skill for the agent that you select.

```bash
npx skills add burakkaygusuz/skills --skill spec-relay
```

### Claude apps and the Claude API

Each [release](https://github.com/burakkaygusuz/skills/releases) has one ZIP file for each skill. Download the ZIP file of the skill. To verify its origin, run `gh attestation verify <file> --repo burakkaygusuz/skills`. In the Claude app, upload the ZIP file in Customize > Skills, or send the skill folder to the Skills API.

The two skills need a code repository and a shell. The Claude apps and the Claude API do not give access to a local repository.

## Evaluation

Run the offline test suite or list the smoke cases without making model calls.

```bash
python3 -m unittest discover -s tests -v
python3 scripts/run_evals.py --list
```

Run selected smoke cases with an authenticated Codex CLI and the [fixture Node version](AGENTS.md#evals). Pass `--model` to select a model. Omit case IDs to run all listed cases. Live runs use model capacity and may incur charges.

```bash
python3 scripts/run_evals.py --live --model gpt-6.2-sol loop-engineering:3 spec-relay:9
```

Each case runs in a disposable workspace. Agent commands have limited filesystem access and no network access. The runner checks selected file contents, command results, trace order, and response evidence. It accepts direct checks and recognized setup sequences for exit-status evidence. It marks unsupported command wrappers as unverified and prints verdicts without raw traces or prompts. These smoke checks cover a subset of the existing evals. The Loop Engineering README describes the repeated, blind A/B procedure. The Spec Relay README describes its fixture setup. [Loop Engineering evaluation](skills/loop-engineering/README.md#evaluation), [Spec Relay evals](skills/spec-relay/README.md#evals)

## License

[MIT](LICENSE)
