"""Regression checks for the workflows and the skill packages."""

import os
import re
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from scripts.package_skills import package_skills

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"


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


class WorkflowTests(unittest.TestCase):
    def test_actions_use_full_commit_ids(self) -> None:
        for workflow in WORKFLOWS.glob("*.yml"):
            with self.subTest(workflow=workflow.name):
                uses = re.findall(
                    r"\buses: ([^\s]+)", workflow.read_text(encoding="utf-8")
                )
                self.assertTrue(uses)
                for action in uses:
                    if not action.startswith("./"):
                        self.assertRegex(action, r"@[0-9a-f]{40}$")
