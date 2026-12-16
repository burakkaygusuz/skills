# Skills

This repository contains agent skills in the [Agent Skills](https://agentskills.io/specification) format. Each folder in `skills/` with a `SKILL.md` is one skill.

## Layout

- `skills/<skill>/SKILL.md` is the skill. `references/`, `assets/`, and `scripts/` are part of the package.
- `skills/<skill>/agents/openai.yaml` contains the display data for Codex.
- `.claude-plugin/marketplace.json` is the Claude Code plugin marketplace. It has one plugin for each skill. Add an entry for each new skill.
- `skills/<skill>/README.md` and `skills/<skill>/evals/` are not part of the package. CI does not include them.
- `skills/<skill>/evals/files/eval-N/` contains the eval fixtures. The defects in them are intentional. Do not correct them. The lint checks ignore them.

## Checks

CI (`.github/workflows/ci.yml`) runs these commands. Run them before you complete a change.

```bash
ruff check && ruff format --check
uvx ty@1.4.0 check
shellcheck skills/spec-relay/assets/init.sh.example
npm install --no-save --no-package-lock eslint@10.17.0 @eslint/js@10.0.1 globals@17.15.0
npx --no-install eslint --max-warnings 0 .
npx --yes @anthropic-ai/claude-code@2.1.347 plugin validate .
uv run --isolated --no-project --with "skills-ref==0.1.1" python -I scripts/validate_skills.py
python3 -m unittest discover -s tests -v
```

`scripts/validate_skills.py` checks each skill with `skills-ref==0.1.1`, verifies marketplace entries, and makes sure that no skill refers to a different skill.

After a change to the layout or to `marketplace.json`, do an installation test. The temporary folder keeps your configuration unchanged.

```bash
export CLAUDE_CONFIG_DIR=$(mktemp -d)
claude plugin marketplace add "$PWD"
claude plugin install spec-relay@burakkaygusuz-skills
claude plugin details spec-relay@burakkaygusuz-skills  # must show one skill
npx skills add "$PWD" --list                           # must show each skill
```

Codex reads the same `marketplace.json`. Do the same test with Codex.

```bash
export CODEX_HOME=$(mktemp -d)
codex plugin marketplace add "$PWD"
codex plugin add spec-relay@burakkaygusuz-skills
cat "$CODEX_HOME/plugins/cache/burakkaygusuz-skills/spec-relay/local/.codex-plugin/plugin.json"  # must show one skill path
```

## Rules

- Write all skill text in ASD-STE100 Simplified Technical English. Use active voice. Give one instruction in each sentence. Use a maximum of 20 words for an instruction and 25 words for a description.
- Each skill is independent. A skill must not refer to a different skill or send the agent to it. This rule is applicable to `SKILL.md`, references, the README, and evals.
- In `SKILL.md` frontmatter, use only `name`, `description`, `license`, `compatibility`, `metadata`, and `allowed-tools`. The Claude apps and the Claude API reject other keys.
- Pin each tool and each GitHub Action in CI to an exact version or digest.

## Releases

- `.github/workflows/release.yml` runs release-please. It reads the Conventional Commits on `main` and keeps a release pull request open.
- Merge the release pull request to make the tag and the GitHub Release. The workflow then attaches one signed ZIP file for each skill.
- Do not change `CHANGELOG.md` or `version.txt`. release-please writes them.
- The package loop is in `ci.yml` and in `release.yml`. Keep the two loops the same.
- Each ZIP file must have the skill folder at its root. The Claude apps reject other layouts.
- CI does not run on the release pull request, because the workflow token opens it.
- Dependabot updates the actions in `uses:` lines. Update the versions in `run:` lines and the `docker://` digest manually.

## Evals

- The fixtures need Node 22.18 or later on 22.x, or Node 24.2 or later. With an older version, the server does not start and gives no error.
- Before spec-relay eval 7, start `node evals/port-trap.mjs` in `skills/spec-relay/`. Refer to `skills/spec-relay/README.md`.
