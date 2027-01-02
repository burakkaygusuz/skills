"""Checks for the packages, the workflows and the rules that connect files."""

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from itertools import pairwise
from pathlib import Path
from zipfile import ZipFile

from scripts import check, evaluate, graders
from scripts.package_skills import package_skills
from tests import run_script

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
USES = r"\buses:\s*(\S+)"
INSTALLERS = r"\b(?:uvx|npx|pipx|npm (?:install|i|ci)|pip3? install|uv (?:tool|pip))\b"
SHELL = rb"#!.*\b(?:ba|da|z)?sh\b"


class SkillPackageTests(unittest.TestCase):
    def test_packages_have_only_installable_contents(self) -> None:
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

            # An eval installs the same files as a release.
            installed = evaluate.install(skills / "alpha", root / "installed")
            with ZipFile(output / "alpha.zip") as archive:
                expected = {
                    name.removeprefix("alpha/"): archive.read(name)
                    for name in archive.namelist()
                    if not name.endswith("/")
                }
            self.assertEqual(graders.snapshot(installed), expected)

            # The time of a checkout does not change an archive.
            for path in (skills / "alpha", skills / "alpha/SKILL.md"):
                os.utime(path, (1_500_000_000, 1_500_000_000))
            package_skills(skills, root / "second")
            self.assertEqual(
                (output / "alpha.zip").read_bytes(),
                (root / "second/alpha.zip").read_bytes(),
            )

            # Links and special files can expose or block other files.
            link = skills / "beta/link.txt"
            link.symlink_to(root / "private.txt")
            with self.assertRaisesRegex(ValueError, "Cannot package symbolic link"):
                package_skills(skills, root / "third")
            link.unlink()
            os.mkfifo(link)
            with self.assertRaisesRegex(ValueError, "Cannot package special file"):
                package_skills(skills, root / "fourth")
            with self.assertRaisesRegex(ValueError, "No skills found"):
                package_skills(root / "installed", root / "fifth")

    def test_repository_packages_work_alone(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "skills").symlink_to(ROOT / "skills")
            run_script(ROOT / "scripts/package_skills.py", cwd=root)
            archives = sorted((root / "dist").iterdir())
            self.assertEqual(
                [path.stem for path in archives],
                sorted(path.parent.name for path in ROOT.glob("skills/*/SKILL.md")),
            )
            for path in archives:
                with self.subTest(archive=path.name), ZipFile(path) as archive:
                    names = archive.namelist()
                    self.assertIn(f"{path.stem}/SKILL.md", names)
                    for name in names:
                        parts = Path(name).parts
                        self.assertEqual(parts[0], path.stem)
                        self.assertNotIn(parts[1:2], [("evals",), ("README.md",)])
                    # The SKILL.md cannot link to a file outside the package.
                    text = archive.read(f"{path.stem}/SKILL.md").decode()
                    for link in re.findall(r"\]\(([^)#:]+)\)", text):
                        self.assertIn(f"{path.stem}/{link}", names)


class WorkflowTests(unittest.TestCase):
    def test_installed_scripts_start_alone_and_use_python_39_syntax(self) -> None:
        paths = sorted(ROOT.glob("skills/*/scripts/**/*.py"))
        # The other tests load the scripts. This test starts each one as users do.
        started = [
            subprocess.Popen(
                [sys.executable, "-I", str(path), "--help"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for path in paths
        ]
        for path, process in zip(paths, started):
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                output, errors = process.communicate(timeout=30)
                self.assertEqual((process.returncode, errors), (0, ""))
                self.assertIn("usage:", output)
                ast.parse(
                    path.read_text(encoding="utf-8"),
                    filename=str(path),
                    feature_version=(3, 9),
                )

    def test_names_of_cases_suites_and_ci_groups_match(self) -> None:
        source = (ROOT / "scripts/graders.py").read_text(encoding="utf-8")
        # Find run.hidden("name") and pool.submit(run.hidden, "name").
        referenced = {
            name.value
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call)
            for function, name in pairwise((node.func, *node.args))
            if isinstance(function, ast.Attribute)
            and function.attr == "hidden"
            and isinstance(name, ast.Constant)
        }
        files = {path.stem for path in graders.HIDDEN_TESTS.glob("*.mjs")}
        self.assertEqual(referenced, files)

        evals = {
            f"{path.parents[1].name}:{entry['id']}"
            for path in ROOT.glob("skills/*/evals/evals.json")
            for entry in json.loads(path.read_text(encoding="utf-8"))["evals"]
        }
        self.assertEqual(
            evals,
            set(graders.GRADERS),
            "Add a grader with @case in scripts/graders.py for each eval.",
        )
        with self.assertRaisesRegex(ValueError, "already has a grader"):
            graders.case("spec-relay:1")(lambda _: {})

        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        groups = re.findall(
            r"run: python3 scripts/check\.py (\w+)$", workflow, re.MULTILINE
        )
        self.assertEqual(sorted(groups), sorted(check.CHECKS))

    def test_changes_to_evals_do_not_start_a_release(self) -> None:
        config = json.loads((ROOT / ".github/release/config.json").read_text())
        self.assertEqual(
            config["packages"]["skills"]["exclude-paths"],
            sorted(
                path.relative_to(ROOT).as_posix()
                for path in ROOT.glob("skills/*/evals")
            ),
        )

    def test_skill_versions_match_the_release(self) -> None:
        manifest = json.loads((ROOT / ".github/release/manifest.json").read_text())
        # release-please updates only lines with this comment.
        version = re.escape(manifest["skills"])
        line = rf"""\n  version: (["']){version}\1 # x-release-please-version\n"""
        for path in ROOT.glob("skills/*/SKILL.md"):
            with self.subTest(skill=path.parent.name):
                self.assertRegex(path.read_text(encoding="utf-8"), line)

    def test_shellcheck_reads_each_shell_script(self) -> None:
        scripts = {
            path.relative_to(ROOT).as_posix()
            for folder in ("scripts", "skills", "tests")
            for path in (ROOT / folder).rglob("*")
            if path.is_file()
            and "/evals/" not in path.as_posix()
            and re.match(SHELL, path.read_bytes())
        }
        ((command, *files),) = check.CHECKS["lint"]["shell"]
        self.assertEqual((command, set(files)), ("shellcheck", scripts))

    def test_actions_and_tools_use_exact_versions(self) -> None:
        exact = r"(?:@|==)\d+\.\d+\.\d+$"
        commands = [
            command
            for group in check.CHECKS.values()
            for steps in group.values()
            for command in steps
        ]
        commands.append(check.COVERAGE)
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

        for workflow in WORKFLOWS.glob("*.yml"):
            with self.subTest(workflow=workflow.name):
                uses = re.findall(USES, workflow.read_text(encoding="utf-8"))
                self.assertTrue(uses)
                for action in uses:
                    if not action.startswith("./"):
                        self.assertRegex(action, r"@[0-9a-f]{40}$")

        # The patterns above must find each spelling.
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
