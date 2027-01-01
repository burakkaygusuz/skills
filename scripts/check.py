"""Run the repository checks. CI runs the same groups.

python3 scripts/check.py            # lint, test, skills, and install for layout changes
python3 scripts/check.py install    # install the plugins in temporary folders
python3 scripts/check.py --fresh    # repeat checks that passed on the same files

A check that passed does not run again until a file, HEAD, or a tool changes.
"""

from __future__ import annotations

import hashlib
import json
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
GITHUB = os.environ.get("GITHUB_ACTIONS") == "true"
ANNOTATE = ["--output-format=github"] if GITHUB else []


def repository_files(*patterns: str) -> list[str]:
    paths = {path for pattern in patterns for path in ROOT.glob(pattern)}
    return sorted(path.relative_to(ROOT).as_posix() for path in paths)


Command = list[str]
COVERAGE = [
    "uv",
    "run",
    "--no-project",
    "--python",
    "3.14",
    "--with",
    "coverage==7.18.1",
    "--with",
    "skills-ref==0.1.1",
    "python",
    "-m",
    "coverage",
]
# Each check is a list of commands that run in order.
CHECKS: dict[str, dict[str, list[Command]]] = {
    "lint": {
        "ruff check": [["uvx", "ruff@0.17.8", "check", *ANNOTATE]],
        "ruff format": [["uvx", "ruff@0.17.8", "format", "--check"]],
        "types": [
            ["uvx", "ty@1.4.0", "check", *ANNOTATE],
            [
                *("uvx", "ty@1.4.0", "check", *ANNOTATE, "--python-version", "3.9"),
                *repository_files("skills/*/scripts"),
            ],
        ],
        "shell": [
            [
                "shellcheck",
                *repository_files(
                    "scripts/**/*.sh*",
                    "skills/*/assets/**/*.sh*",
                    "skills/*/scripts/**/*.sh*",
                ),
            ]
        ],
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


def run(command: Command, env: dict[str, str] | None = None) -> tuple[bool, str]:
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


def run_all(commands: list[Command]) -> tuple[bool, str]:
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


def unit_tests() -> tuple[bool, str]:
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
        scripts = repository_files("scripts/**/*.py", "skills/*/scripts/**/*.py")
        report = run([*COVERAGE, "report", *scripts], env)
    ran = sum(int(n) for _, out in results for n in re.findall(r"Ran (\d+) test", out))
    if ran != len(ids) or not ids:
        results.append((False, f"Found {len(ids)} tests, but ran {ran}."))
    results.append(report)
    failures = [output for ok, output in results if not ok]
    return not failures, "\n".join(failures)


def git_output(command: Command) -> bytes:
    return subprocess.check_output(command)


def fingerprint() -> tuple[str, Path]:
    """Identify the files, HEAD, and tools. Return the path of the saved results."""
    git = ["git", "-C", str(ROOT)]
    commands = (
        [*git, "rev-parse", "HEAD", "--git-path", "checks"],
        [*git, "ls-files", "-coz", "--exclude-standard"],
    )
    with ThreadPoolExecutor() as pool:
        head, listed = pool.map(git_output, commands)
    digest = hashlib.sha256(head)
    for name in sorted(set(os.fsdecode(listed).split("\0")) - {""}):
        path = ROOT / name
        content = path.read_bytes() if path.is_file() else b"missing"
        mode = path.stat().st_mode if path.exists() else 0
        digest.update(f"{name}\0{mode}\0{len(content)}\0".encode() + content)
    tools = {
        c[0] for group in CHECKS.values() for steps in group.values() for c in steps
    }
    for tool in sorted(tools | {"uv", "git", "lsof", "node", "sh", sys.executable}):
        found = shutil.which(tool)
        state = os.stat(found) if found else None
        real = os.path.realpath(found) if found else ""
        digest.update(f"{tool} {real} {state and state.st_mtime_ns}\0".encode())
    return digest.hexdigest(), ROOT / os.fsdecode(head.splitlines()[1])


def skill_names() -> list[str]:
    return sorted(path.parent.name for path in ROOT.glob("skills/*/SKILL.md"))


def install_claude() -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as home:
        env = {**os.environ, "CLAUDE_CONFIG_DIR": home}
        ok, output = run(["claude", "plugin", "marketplace", "add", str(ROOT)], env=env)
        names = skill_names() if ok else []
        # Each installation changes the same files, so run them in order.
        for name in names:
            plugin = f"{name}@{MARKETPLACE}"
            ok, output = run(["claude", "plugin", "install", plugin], env=env)
            if not ok:
                return False, f"{plugin} must install one skill.\n{output}"

        def details(name: str) -> tuple[bool, str]:
            return run(
                ["claude", "plugin", "details", f"{name}@{MARKETPLACE}"], env=env
            )

        with ThreadPoolExecutor() as pool:
            for name, (ok, output) in zip(names, pool.map(details, names)):
                if not ok or f"Skills (1)  {name}" not in output:
                    message = f"{name}@{MARKETPLACE} must install one skill."
                    return False, f"{message}\n{output}"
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
    ok, output = run(["npx", "--yes", "skills@1.13.1", "add", str(ROOT), "--list"])
    missing = [name for name in skill_names() if name not in output]
    return ok and not missing, output


INSTALL: dict[str, Callable[[], tuple[bool, str]]] = {
    "Claude Code": install_claude,
    "Codex": install_codex,
    "skills CLI": install_skills_cli,
}


def installation_changed(root: Path) -> bool:
    """Include staged, unstaged and untracked changes to the plugin layout."""
    git = ["git", "-C", str(root)]
    manifest = ".claude-plugin/marketplace.json"
    commands = (
        [*git, "diff", "--name-only", "HEAD", "--", manifest],
        [*git, "diff", "--name-only", "--diff-filter=ADRT", "HEAD", "--", "skills"],
        [*git, "ls-files", "--others", "--exclude-standard", "--", "skills", manifest],
    )
    with ThreadPoolExecutor() as pool:
        return any(pool.map(git_output, commands))


def cached_passes(store: Path, state: str) -> set[str]:
    try:
        saved = json.loads(store.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return set()
    if not isinstance(saved, dict) or saved.get("state") != state:
        return set()
    names = saved.get("passed")
    if not isinstance(names, list):
        return set()
    passed: set[str] = set()
    for name in names:
        if not isinstance(name, str):
            return set()
        if name not in INSTALL:
            passed.add(name)
    return passed


def save_passes(store: Path, state: str, passed: set[str]) -> None:
    with tempfile.TemporaryDirectory(dir=store.parent) as directory:
        draft = Path(directory) / "checks"
        draft.write_text(
            json.dumps({"state": state, "passed": sorted(passed)}), encoding="utf-8"
        )
        draft.replace(store)


def main(arguments: list[str]) -> int:
    groups = [argument for argument in arguments if argument != "--fresh"]
    if unknown := set(groups) - CHECKS.keys() - {"install"}:
        print(f"Unknown group: {', '.join(sorted(unknown))}\n{__doc__}")
        return 2
    jobs: dict[str, Callable[[], tuple[bool, str]]] = {}
    if not groups:
        groups = list(CHECKS)
        if installation_changed(ROOT):
            groups.append("install")
    for group in groups:
        if group == "install":
            jobs |= INSTALL
            continue
        for name, commands in CHECKS[group].items():
            jobs[name] = lambda commands=commands: run_all(commands)
        if group == "test":
            jobs["unit tests and 100% script coverage"] = unit_tests
    state, store = fingerprint()
    passed = set() if GITHUB else cached_passes(store, state)
    if "--fresh" in arguments and passed.intersection(jobs):
        # Invalidate before starting so even an interrupted retry cannot reuse a pass.
        passed.difference_update(jobs)
        save_passes(store, state, passed)
    known = set(passed)
    failures = 0
    with ThreadPoolExecutor() as pool:
        results = {n: pool.submit(job) for n, job in jobs.items() if n not in passed}
        for name in jobs:
            if name in passed:
                print(f"PASS  {name} (unchanged)")
                continue
            ok, output = results[name].result()
            failures += not ok
            print(f"{'PASS' if ok else 'FAIL'}  {name}", flush=True)
            if not ok:
                print(output.rstrip(), flush=True)
            elif name not in INSTALL:
                passed.add(name)
    # A file that changed during the checks makes the results unusable.
    if fingerprint()[0] != state:
        print("FAIL  Files or tools changed during verification. Run the checks again.")
        return 1
    if not GITHUB and passed != known:
        save_passes(store, state, passed)
    return int(failures > 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
