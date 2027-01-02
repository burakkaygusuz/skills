"""Run the repository checks. CI runs the same groups.

python3 scripts/check.py            # lint, test and skills
python3 scripts/check.py test       # one group
python3 scripts/check.py install    # install the plugins in temporary folders
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKETPLACE = "burakkaygusuz-skills"
ANNOTATE = ["--output-format=github"] if os.environ.get("GITHUB_ACTIONS") else []
Command = list[str]
Result = tuple[bool, str]


def repository_files(*patterns: str) -> list[str]:
    paths = {path for pattern in patterns for path in ROOT.glob(pattern)}
    return sorted(path.relative_to(ROOT).as_posix() for path in paths)


PYTHON = [
    *("uv", "run", "--no-project", "--python", "3.14"),
    *("--with", "coverage==7.18.1", "--with", "skills-ref==0.1.1", "python"),
]
COVERAGE = [*PYTHON, "-m", "coverage"]
TY = ["uvx", "ty@1.4.0", "check", *ANNOTATE]
ESLINT = ["eslint@10.17.0", "@eslint/js@10.0.1", "globals@17.15.0"]
CLAUDE = ["npx", "--yes", "@anthropic-ai/claude-code@2.1.347"]
# Each check is a list of commands that run in order.
CHECKS: dict[str, dict[str, list[Command]]] = {
    "lint": {
        "ruff check": [["uvx", "ruff@0.17.8", "check", *ANNOTATE]],
        "ruff format": [["uvx", "ruff@0.17.8", "format", "--check"]],
        "types": [
            TY,
            [*TY, "--python-version", "3.9", *repository_files("skills/*/scripts")],
        ],
        "shell": [["shellcheck", *repository_files("skills/*/assets/*.sh*")]],
        "workflows": [["actionlint"]],
        "javascript": [
            ["npm", "install", "--no-save", "--no-package-lock", *ESLINT],
            ["npx", "--no-install", "eslint", "--max-warnings", "0", "."],
        ],
        "plugin manifest": [[*CLAUDE, "plugin", "validate", "."]],
        "CHANGELOG.md has no manual edits (release-please writes it)": [
            ["git", "diff", "--exit-code", "HEAD", "--", "CHANGELOG.md"]
        ],
    },
    "test": {},
    "skills": {"skill rules": [[*PYTHON, "-I", "scripts/validate_skills.py"]]},
}


def run(command: Command, env: dict[str, str] | None = None) -> Result:
    if shutil.which(command[0]) is None:
        return False, f"{command[0]} is missing. See .github/workflows/ci.yml."
    result = subprocess.run(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
        env=env,
    )
    return result.returncode == 0, str(result.stdout)


def run_all(commands: list[Command]) -> Result:
    output = ""
    for command in commands:
        ok, output = run(command)
        if not ok:
            return False, output
    return True, output


def test_ids(suite: unittest.TestSuite) -> Iterator[str]:
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from test_ids(test)
        else:
            yield test.id()


def unit_tests() -> Result:
    """Divide the tests between processes."""
    sys.path.insert(0, str(ROOT))
    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    if loader.errors:
        return False, "\n".join(map(str, loader.errors))
    ids = list(test_ids(suite))
    workers = min(8, os.cpu_count() or 1)
    commands = [
        [*COVERAGE, "run", "--parallel-mode", "-m", "unittest", *shard]
        for start in range(workers)
        if (shard := ids[start::workers])
    ]
    with tempfile.TemporaryDirectory() as directory:
        env = {
            **os.environ,
            "COVERAGE_FILE": str(Path(directory) / ".coverage"),
            "COVERAGE_RCFILE": str(ROOT / "pyproject.toml"),
        }
        with ThreadPoolExecutor(workers) as pool:
            results = list(pool.map(lambda command: run(command, env), commands))
        # Name every script so an untested new file counts against coverage.
        scripts = repository_files("scripts/*.py", "skills/*/scripts/*.py")
        report = run([*COVERAGE, "report", *scripts], env)
    ran = sum(int(n) for _, out in results for n in re.findall(r"Ran (\d+) test", out))
    if ran != len(ids) or not ids:
        results.append((False, f"Found {len(ids)} tests, but ran {ran}."))
    failures = [output for ok, output in [*results, report] if not ok]
    return not failures, "\n".join(failures)


def skill_names() -> list[str]:
    return sorted(path.parent.name for path in ROOT.glob("skills/*/SKILL.md"))


def install_plugins(
    program: str, home: str, add: str, files: Callable[[str], list[str]]
) -> Result:
    """Install each plugin in an empty home folder. Check the files that arrive."""
    with tempfile.TemporaryDirectory() as directory:
        env = {**os.environ, home: directory}
        plugin = [program, "plugin"]
        ok, output = run([*plugin, "marketplace", "add", str(ROOT)], env)
        # Each installation changes the same files, so run them in order.
        for name in skill_names() if ok else []:
            ok, output = run([*plugin, add, f"{name}@{MARKETPLACE}"], env)
            missing = [
                file for file in files(name) if not list(Path(directory).rglob(file))
            ]
            if not ok or missing:
                return False, f"{name} did not install {missing}.\n{output}"
    return ok, output


def install_skills_cli() -> Result:
    ok, output = run(["npx", "--yes", "skills", "add", str(ROOT), "--list"])
    return ok and all(name in output for name in skill_names()), output


INSTALL: dict[str, Callable[[], Result]] = {
    "Claude Code": lambda: install_plugins(
        "claude",
        "CLAUDE_CONFIG_DIR",
        "install",
        lambda name: [f"skills/{name}/SKILL.md", f"skills/{name}/agents/{name}.md"],
    ),
    "Codex": lambda: install_plugins(
        "codex", "CODEX_HOME", "add", lambda name: [f"skills/{name}/SKILL.md"]
    ),
    "skills CLI": install_skills_cli,
}


def main(groups: list[str]) -> int:
    if unknown := set(groups) - CHECKS.keys() - {"install"}:
        print(f"Unknown group: {', '.join(sorted(unknown))}\n{__doc__}")
        return 2
    jobs: dict[str, Callable[[], Result]] = {}
    for group in groups or CHECKS:
        if group == "install":
            jobs |= INSTALL
            continue
        for name, commands in CHECKS[group].items():
            jobs[name] = lambda commands=commands: run_all(commands)
        if group == "test":
            jobs["unit tests and 100% script coverage"] = unit_tests
    failures = 0
    with ThreadPoolExecutor() as pool:
        results = {name: pool.submit(job) for name, job in jobs.items()}
        for name, result in results.items():
            ok, output = result.result()
            failures += not ok
            print(f"{'PASS' if ok else 'FAIL'}  {name}", flush=True)
            if not ok:
                print(output.rstrip(), flush=True)
    return int(failures > 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
