"""Regression checks for the workflows and the skill packages."""

import contextlib
import io
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from scripts import check
from scripts.package_skills import package_skills

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
USES = r"\buses:\s*(\S+)"
INSTALLERS = r"\b(?:uvx|npx|pipx|npm (?:install|i|ci)|pip3? install|uv (?:tool|pip))\b"
SHELL = rb"#!.*\b(?:ba|da|z)?sh\b"


class SkillPackageTests(unittest.TestCase):
    def test_packages_only_installable_skill_contents(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skills = root / "skills"
            output = root / "dist"
            entries = {
                "alpha/SKILL.md": "# Alpha",
                "alpha/README.md": "Repository documentation",
                "alpha/evals/files/eval-1/fixture.txt": "Intentional fixture",
                "alpha/.DS_Store": "Finder metadata",
                "alpha/.ruff_cache/CACHEDIR.TAG": "Ruff cache metadata",
                "alpha/assets/.DS_Store": "Finder metadata",
                "alpha/assets/.keep": "Installable hidden file",
                "alpha/assets/.ruff_cache/content": "Ruff cache entry",
                "alpha/assets/README.md": "Package documentation",
                "alpha/scripts/start.sh": "#!/bin/sh\nexit 0\n",
                "alpha/scripts/__pycache__/builder.pyc": "Generated Python bytecode",
                "alpha/scripts/legacy.pyc": "Generated Python bytecode",
                "beta/SKILL.md": "# Beta",
                "notes/README.md": "This directory is not a skill",
            }
            for name, content in entries.items():
                path = skills / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            (skills / "alpha/scripts/start.sh").chmod(0o755)

            package_skills(skills, output)

            self.assertEqual(
                sorted(path.name for path in output.iterdir()),
                ["alpha.zip", "beta.zip"],
            )
            with ZipFile(output / "alpha.zip") as archive:
                self.assertEqual(
                    set(archive.namelist()),
                    {
                        "alpha/",
                        "alpha/SKILL.md",
                        "alpha/assets/",
                        "alpha/assets/.keep",
                        "alpha/assets/README.md",
                        "alpha/scripts/",
                        "alpha/scripts/start.sh",
                    },
                )
                shell_script = archive.getinfo("alpha/scripts/start.sh")
                self.assertEqual(shell_script.external_attr >> 16 & 0o777, 0o755)
                self.assertEqual(archive.read(shell_script), b"#!/bin/sh\nexit 0\n")
            with ZipFile(output / "beta.zip") as archive:
                self.assertEqual(archive.namelist(), ["beta/", "beta/SKILL.md"])

    def test_repository_packages_have_one_skill_folder_at_the_root(self) -> None:
        skills = Path(__file__).resolve().parents[1] / "skills"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "dist"
            package_skills(skills, output)
            archives = sorted(output.iterdir())
            self.assertEqual(
                [path.stem for path in archives],
                sorted(path.parent.name for path in skills.glob("*/SKILL.md")),
            )
            for path in archives:
                with self.subTest(archive=path.name), ZipFile(path) as archive:
                    names = archive.namelist()
                    self.assertIn(f"{path.stem}/SKILL.md", names)
                    for name in names:
                        parts = Path(name).parts
                        self.assertEqual(parts[0], path.stem)
                        self.assertNotIn(parts[1:2], [("evals",), ("README.md",)])

    def test_rejects_links_outside_the_skill(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skills = root / "skills"
            skill = skills / "alpha"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").touch()
            private_file = root / "private.txt"
            private_file.touch()
            (skill / "link.txt").symlink_to(private_file)

            with self.assertRaisesRegex(ValueError, "Cannot package symbolic link"):
                package_skills(skills, root / "dist")

    def test_archives_match_after_checkout_timestamps_change(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skills = root / "skills"
            skill = skills / "alpha"
            skill.mkdir(parents=True)
            manifest = skill / "SKILL.md"
            manifest.write_text("# Alpha\n", encoding="utf-8")
            package_skills(skills, root / "first")
            os.utime(skill, (1_500_000_000, 1_500_000_000))
            os.utime(manifest, (1_600_000_000, 1_600_000_000))
            package_skills(skills, root / "second")
            self.assertEqual(
                (root / "first/alpha.zip").read_bytes(),
                (root / "second/alpha.zip").read_bytes(),
            )


class CheckRunnerTests(unittest.TestCase):
    def test_a_failed_or_missing_command_fails_the_run(self) -> None:
        good, bad = [sys.executable, "-c", ""], [sys.executable, "-c", "exit(3)"]
        for commands, status in (
            ([good], 0),
            ([good, bad], 1),
            ([bad, good], 1),
            ([["no-such-tool"]], 1),
        ):
            with (
                self.subTest(commands=commands),
                tempfile.TemporaryDirectory() as directory,
                patch.object(check, "CHECKS", {"lint": {"sample": commands}}),
                patch.object(
                    check, "fingerprint", return_value=("", Path(directory) / "checks")
                ),
                contextlib.redirect_stdout(io.StringIO()) as output,
            ):
                self.assertEqual(check.main(["lint"]), status)
                self.assertIn("FAIL" if status else "PASS", output.getvalue())

    def test_shellcheck_reads_each_shell_script(self) -> None:
        root = WORKFLOWS.parents[1]
        scripts = {
            path.relative_to(root).as_posix()
            for folder in ("scripts", "skills", "tests")
            for path in (root / folder).rglob("*")
            if path.is_file()
            and "/evals/" not in path.as_posix()
            and re.match(SHELL, path.read_bytes())
        }
        ((command, *files),) = check.CHECKS["lint"]["shell"]
        self.assertEqual((command, set(files)), ("shellcheck", scripts))


class WorkflowTests(unittest.TestCase):
    def test_actions_use_full_commit_ids(self) -> None:
        for workflow in WORKFLOWS.glob("*.yml"):
            with self.subTest(workflow=workflow.name):
                uses = re.findall(USES, workflow.read_text(encoding="utf-8"))
                self.assertTrue(uses)
                for action in uses:
                    if not action.startswith("./"):
                        self.assertRegex(action, r"@[0-9a-f]{40}$")

    def test_patterns_find_each_spelling(self) -> None:
        for text, expected in (
            ("- uses: a/b@v1", ["a/b@v1"]),
            ("- uses:  a/b@v1 # v1", ["a/b@v1"]),
            ("reuses a/b", []),
        ):
            with self.subTest(text=text):
                self.assertEqual(re.findall(USES, text), expected)
        for text, found in (
            ("npm install x", True),
            ("npm i -g x", True),
            ("pip3 install x", True),
            ("pipx run x", True),
            ("uv tool run x", True),
            ("npm run build", False),
            ("uv --version", False),
            ("python3 scripts/check.py install", False),
        ):
            with self.subTest(text=text):
                self.assertIs(re.search(INSTALLERS, text) is not None, found)
        for line, found in (
            (b"#!/bin/sh", True),
            (b"#!/usr/bin/env bash", True),
            (b"#!/bin/dash", True),
            (b"#!/usr/bin/env python3", False),
            (b"echo sh", False),
        ):
            with self.subTest(line=line):
                self.assertIs(re.match(SHELL, line) is not None, found)

    def test_tools_use_exact_versions(self) -> None:
        exact = r"(?:@|==)\d+\.\d+\.\d+$"
        commands = [
            command
            for group in check.CHECKS.values()
            for steps in group.values()
            for command in steps
        ]
        packages = []
        for command in commands:
            if command[0] == "uvx":
                packages.append(command[1])
            elif command[:2] == ["npm", "install"]:
                packages += [word for word in command[2:] if not word.startswith("-")]
            elif command[:2] == ["npx", "--yes"]:
                packages.append(command[2])
            elif "--with" in command:
                packages.append(command[command.index("--with") + 1])
        self.assertTrue(packages)
        for package in packages:
            with self.subTest(package=package):
                self.assertRegex(package, exact)

        for workflow in WORKFLOWS.glob("*.yml"):
            text = workflow.read_text(encoding="utf-8")
            with self.subTest(workflow=workflow.name):
                # Tools belong in scripts/check.py, where this test reads their pins.
                self.assertNotRegex(text, INSTALLERS)
                for version in re.findall(
                    r"(?:_VERSION|\bversion): '?([^'\s$]+)'?", text
                ) + re.findall(r"(?m)^ +(?:shellcheck|actionlint) (\S+)$", text):
                    self.assertRegex(version, r"^\d+\.\d+\.\d+$")
