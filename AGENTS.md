# Skills

Agent skills in the [Agent Skills](https://agentskills.io/specification) format. Each folder in `skills/` with a `SKILL.md` is one skill.

## Layout

- `skills/<skill>/SKILL.md`: the skill. `references/`, `assets/`, and `scripts/` are part of the package.
- `skills/<skill>/agents/openai.yaml`: display data for Codex.
- `.claude-plugin/marketplace.json`: the Claude Code plugin marketplace. It has one plugin for each skill. Add an entry for each new skill.
- `skills/<skill>/README.md` and `skills/<skill>/evals/`: for people only. CI does not put them in the package.
- `skills/<skill>/evals/files/eval-N/`: eval fixtures. The defects in them are intentional. Do not correct them. Lint ignores them.

## Checks

CI (`.github/workflows/ci.yml`) runs these commands. Run them before you complete a change.

```bash
ruff check && ruff format --check
uvx ty@1.4.0 check
shellcheck skills/spec-relay/assets/init.sh.example
npm install --no-save --no-package-lock eslint@10.17.0 @eslint/js@10.0.1 globals@17.15.0
npx --no-install eslint --max-warnings 0 .
npx --yes @anthropic-ai/claude-code@2.1.347 plugin validate .
```

CI also validates each skill with `skills-ref==0.1.1`. The command is in the `build` job.

## Rules

- Write all skill text in ASD-STE100 Simplified Technical English. Use active voice. Give one instruction in each sentence. Use a maximum of 20 words for an instruction and 25 words for a description.
- Each skill is independent. A skill must not name another skill or send the agent to one. This applies to `SKILL.md`, references, the README, and evals.
- In `SKILL.md` frontmatter, use only `name`, `description`, `license`, `compatibility`, `metadata`, and `allowed-tools`. The Claude apps and the Claude API reject other keys.
- Pin each tool and each GitHub Action in CI to an exact version or digest.

## Releases

- `.github/workflows/release.yml` runs release-please. It reads the Conventional Commits on `main` and keeps a release pull request open.
- Merge the release pull request to make the tag and the GitHub Release. The workflow then attaches one signed ZIP file for each skill.
- Do not edit `CHANGELOG.md` or `version.txt`. release-please writes them.
- Dependabot updates the actions in `uses:` lines. Update the versions in `run:` lines and the `docker://` digest manually.

## Evals

- The fixtures require Node 22.18 or later on 22.x, or Node 24.2 or later. With an older version, the server does not start and gives no error.
- spec-relay eval 7 needs `node evals/port-trap.mjs` to run from `skills/spec-relay/` before the agent starts. See `skills/spec-relay/README.md`.
