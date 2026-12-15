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

Codex reads skills from `~/.agents/skills` and from `.agents/skills` in a repository. Copy a skill folder to one of these locations.

```bash
git clone https://github.com/burakkaygusuz/skills.git
mkdir -p ~/.agents/skills
cp -R skills/skills/spec-relay ~/.agents/skills/
```

### Other agents

The [skills CLI](https://github.com/vercel-labs/skills) installs a skill for the agent that you select.

```bash
npx skills add burakkaygusuz/skills --skill spec-relay
```

### Claude apps and the Claude API

Each [release](https://github.com/burakkaygusuz/skills/releases) has one ZIP file for each skill. Download the ZIP file of the skill. To verify its origin, run `gh attestation verify <file> --repo burakkaygusuz/skills`. In the Claude app, upload the ZIP file in Customize > Skills, or send the skill folder to the Skills API.

The two skills need a code repository and a shell. The Claude apps and the Claude API do not give access to a local repository.

## License

[MIT](LICENSE)
