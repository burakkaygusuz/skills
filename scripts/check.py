"""Run the repository checks. CI runs the same groups.

python3 scripts/check.py            # lint, test, and skills
python3 scripts/check.py install    # install the plugins in temporary folders
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKETPLACE = "burakkaygusuz-skills"
GITHUB = os.environ.get("GITHUB_ACTIONS") == "true"
ANNOTATE = ["--output-format=github"] if GITHUB else []

Command = list[str]
# Each check is a list of commands that run in order.
CHECKS: dict[str, dict[str, list[Command]]] = {
    "lint": {
        "ruff check": [["uvx", "ruff@0.17.8", "check", *ANNOTATE]],
        "ruff format": [["uvx", "ruff@0.17.8", "format", "--check"]],
        "types": [["uvx", "ty@1.4.0", "check", *ANNOTATE]],
        "shell": [["shellcheck", "skills/spec-relay/assets/init.sh.example"]],
        "workflows": [["actionlint"]],
        "javascript": [
            [
                "npm",
                "install",
                "--no-save",
                "--no-package-lock",
                "eslint@10.17.0",
                "@eslint/js@10.0.1",
                "globals@17.15.0",
            ],
            ["npx", "--no-install", "eslint", "--max-warnings", "0", "."],
        ],
        "plugin manifest": [
            [
                "npx",
                "--yes",
                "@anthropic-ai/claude-code@2.1.347",
                "plugin",
                "validate",
                ".",
            ]
        ],
        "CHANGELOG.md has no manual edits (release-please writes it)": [
            ["git", "diff", "--exit-code", "HEAD", "--", "CHANGELOG.md"]
        ],
    },
    "test": {
        "Node.js supports import.meta.main (22.18+ or 24.2+)": [
            ["node", "scripts/node_support.mjs"]
        ],
        "unit tests": [["python3", "-m", "unittest", "discover", "-s", "tests"]],
    },
    "skills": {
        "skill rules": [
            [
                "uv",
                "run",
                "--isolated",
                "--no-project",
                "--with",
                "skills-ref==0.1.1",
                "python",
                "-I",
                "scripts/validate_skills.py",
            ]
        ],
    },
}


def run(command: Command, **options) -> tuple[bool, str]:
    if shutil.which(command[0]) is None:
        return False, f"{command[0]} is missing. See .github/workflows/ci.yml."
    result = subprocess.run(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
        **options,
    )
    return result.returncode == 0, result.stdout


def run_all(commands: list[Command]) -> tuple[bool, str]:
    output = ""
    for command in commands:
        ok, output = run(command)
        if not ok:
            return False, output
    return True, output


def skill_names() -> list[str]:
    return sorted(path.parent.name for path in ROOT.glob("skills/*/SKILL.md"))


def install_claude() -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as home:
        env = {**os.environ, "CLAUDE_CONFIG_DIR": home}
        ok, output = run(["claude", "plugin", "marketplace", "add", str(ROOT)], env=env)
        for name in skill_names() if ok else []:
            plugin = f"{name}@{MARKETPLACE}"
            ok, output = run(["claude", "plugin", "install", plugin], env=env)
            if ok:
                ok, output = run(["claude", "plugin", "details", plugin], env=env)
            if not ok or f"Skills (1)  {name}" not in output:
                return False, f"{plugin} must install one skill.\n{output}"
        return ok, output


def install_codex() -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as home:
        env = {**os.environ, "CODEX_HOME": home}
        ok, output = run(["codex", "plugin", "marketplace", "add", str(ROOT)], env=env)
        for name in skill_names() if ok else []:
            ok, output = run(
                ["codex", "plugin", "add", f"{name}@{MARKETPLACE}"], env=env
            )
            manifests = list(
                Path(home).glob(f"plugins/cache/*/{name}/*/.codex-plugin/plugin.json")
            )
            paths = [json.loads(path.read_text())["skills"] for path in manifests]
            if not ok or paths != [[f"./skills/{name}"]]:
                return False, f"{name} must install one skill path: {paths}\n{output}"
        return ok, output


def install_skills_cli() -> tuple[bool, str]:
    ok, output = run(["npx", "--yes", "skills", "add", str(ROOT), "--list"])
    missing = [name for name in skill_names() if name not in output]
    return ok and not missing, output


INSTALL: dict[str, Callable[[], tuple[bool, str]]] = {
    "Claude Code": install_claude,
    "Codex": install_codex,
    "skills CLI": install_skills_cli,
}


def main(groups: list[str]) -> int:
    if unknown := set(groups) - CHECKS.keys() - {"install"}:
        print(f"Unknown group: {', '.join(sorted(unknown))}\n{__doc__}")
        return 2
    jobs: dict[str, Callable[[], tuple[bool, str]]] = {}
    for group in groups or CHECKS:
        if group == "install":
            jobs |= INSTALL
            continue
        for name, commands in CHECKS[group].items():
            jobs[name] = lambda commands=commands: run_all(commands)
    failures = 0
    with ThreadPoolExecutor() as pool:
        results = {name: pool.submit(job) for name, job in jobs.items()}
        for name, future in results.items():
            ok, output = future.result()
            failures += not ok
            print(f"{'PASS' if ok else 'FAIL'}  {name}", flush=True)
            if not ok:
                print(output.rstrip(), flush=True)
    return int(failures > 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
