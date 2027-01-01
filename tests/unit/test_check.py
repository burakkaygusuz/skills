"""The check runner must select the right checks, report each failure, and reuse only valid passes."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import check
from scripts.check import installation_changed
from tests import run_script

RUN = check.run
FINGERPRINT = check.fingerprint


class CheckCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Path(directory.name) / "checks"
        self.enterContext(patch.object(check, "GITHUB", False))
        self.enterContext(
            patch.object(check, "CHECKS", {"lint": {"sample": [["tool"]]}})
        )
        self.fingerprint = self.enterContext(
            patch.object(check, "fingerprint", return_value=("state", self.store))
        )
        self.command = self.enterContext(
            patch.object(check, "run", return_value=(True, ""))
        )
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_only_a_valid_pass_on_the_same_files_is_reused(self) -> None:
        self.assertEqual(check.main(["lint"]), 0)
        self.assertEqual(check.main(["lint"]), 0)
        self.command.assert_called_once()
        self.command.return_value = (False, "failed")
        self.assertEqual(check.main(["lint", "--fresh"]), 1)
        self.assertEqual(check.main(["lint"]), 1)
        self.assertEqual(self.command.call_count, 3)

        self.command.return_value = (True, "")
        for content in (
            "{",
            "[]",
            json.dumps({"state": "state", "passed": {"sample": False}}),
            json.dumps({"state": "state", "passed": [1, "sample"]}),
            json.dumps({"state": "old", "passed": ["sample"]}),
        ):
            with self.subTest(content=content):
                self.store.write_text(content)
                self.command.reset_mock()
                self.assertEqual(check.main(["lint"]), 0)
                self.command.assert_called_once()
        # An installation check depends on other tools, so its pass is not reused.
        self.store.write_text(json.dumps({"state": "state", "passed": ["Codex"]}))
        self.assertEqual(check.cached_passes(self.store, "state"), set())

        self.store.unlink()
        self.fingerprint.side_effect = [("before", self.store), ("after", self.store)]
        self.assertEqual(check.main(["lint"]), 1)
        self.assertFalse(self.store.exists())

    def test_main_selects_groups_and_reports_failures(self) -> None:
        good, bad = [sys.executable, "-c", ""], [sys.executable, "-c", "exit(3)"]
        self.command.side_effect = RUN
        for commands, status in (
            ([good], 0),
            ([good, bad], 1),
            ([bad, good], 1),
            ([["no-such-tool"]], 1),
        ):
            with (
                self.subTest(commands=commands),
                patch.object(check, "CHECKS", {"lint": {"sample": commands}}),
            ):
                self.output.truncate(0)
                self.store.unlink(missing_ok=True)
                self.assertEqual(check.main(["lint"]), status)
                self.assertIn("FAIL" if status else "PASS", self.output.getvalue())

        self.command.side_effect = None
        for changed in (False, True):
            with (
                self.subTest(changed=changed),
                patch.object(check, "CHECKS", {"test": {"sample": [["tool"]]}}),
                patch.object(check, "installation_changed", return_value=changed),
                patch.object(check, "unit_tests", return_value=(True, "")) as tests,
                patch.dict(check.INSTALL, clear=True),
            ):
                check.INSTALL["sample install"] = lambda: (False, "no plugin")
                check.INSTALL["other install"] = lambda: (True, "")
                self.store.unlink(missing_ok=True)
                self.assertEqual(check.main([]), int(changed))
                tests.assert_called_once()
        result = run_script(Path(check.__file__), "no-such-group")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Unknown group: no-such-group", result.stdout)

    def test_each_test_must_run_once_and_pass(self) -> None:
        suite = unittest.TestSuite(
            [unittest.TestSuite([unittest.FunctionTestCase(print)]) for _ in range(20)]
        )
        for ran, passed, errors, expected in (
            (True, True, [], True),
            (True, False, [], False),
            (False, True, [], False),
            (True, True, ["cannot import"], False),
        ):

            def run(command: list[str], _env: dict[str, str]) -> tuple[bool, str]:
                if "report" in command:
                    self.assertIn("scripts/check.py", command)
                    return True, ""
                count = len(command) - command.index("unittest") - 1
                return passed, f"Ran {count if ran else 0} tests"  # noqa: B023

            self.command.side_effect = run
            with (
                self.subTest(ran=ran, passed=passed, errors=errors),
                patch.object(check.unittest, "TestLoader") as loader,
                patch.object(sys, "path", list(sys.path)),
            ):
                loader.return_value.errors = errors
                loader.return_value.discover.return_value = suite
                self.assertIs(check.unit_tests()[0], expected)

    def test_fingerprint_follows_each_file(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(check, "ROOT", Path(directory)),
            patch.object(
                check,
                "git_output",
                side_effect=lambda c: b"a\0b\0" if "ls-files" in c else b"id\n.git/x\n",
            ),
        ):
            file = Path(directory) / "a"
            seen = []
            for change in (
                lambda: None,
                lambda: file.write_text("one"),
                lambda: file.write_text("two"),
                lambda: file.chmod(0o755),
            ):
                change()
                state, store = FINGERPRINT()
                self.assertEqual(FINGERPRINT(), (state, store))
                self.assertEqual(store, Path(directory) / ".git/x")
                seen.append(state)
            self.assertEqual(len(set(seen)), 4)

    def test_installation_needs_one_skill_for_each_plugin(self) -> None:
        for defect in (None, "add", "install", "details", "path"):

            def run(
                command: list[str], env: dict[str, str] | None = None
            ) -> tuple[bool, str]:
                name = command[-1].partition("@")[0]
                if command[0] == "codex" and "marketplace" not in command:
                    assert env is not None
                    home = Path(env["CODEX_HOME"], "plugins/cache/m", name, "1")
                    manifest = home / ".codex-plugin/plugin.json"
                    manifest.parent.mkdir(parents=True)
                    skill = "other" if defect == "path" else name  # noqa: B023
                    manifest.write_text(json.dumps({"skills": [f"./skills/{skill}"]}))
                if defect in command:  # noqa: B023
                    return False, "failed"
                if "--list" in command:
                    return True, " ".join(check.skill_names())
                return True, f"Skills (1)  {name}"

            self.command.side_effect = run
            for install, defects in (
                (check.install_claude, ("add", "install", "details")),
                (check.install_codex, ("add", "path")),
                (check.install_skills_cli, ("add",)),
            ):
                with self.subTest(install=install.__name__, defect=defect):
                    self.assertIs(install()[0], defect not in defects)


class InstallSelectionTests(unittest.TestCase):
    def test_working_tree_and_index(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

            def git(*args: str) -> None:
                subprocess.run(
                    [
                        "git",
                        "-c",
                        "user.name=Test",
                        "-c",
                        "user.email=test@example.invalid",
                        *args,
                    ],
                    cwd=root,
                    env=env,
                    check=True,
                    capture_output=True,
                )

            git("init")
            manifest = root / ".claude-plugin/marketplace.json"
            skill = root / "skills/test/SKILL.md"
            for path in (manifest, skill):
                path.parent.mkdir(parents=True)
                path.write_text("original")
            git("add", ".")
            git("commit", "-m", "test: create layout fixture")
            self.assertFalse(installation_changed(root))
            skill.write_text("wording")
            self.assertFalse(installation_changed(root))
            manifest.write_text("changed")
            self.assertTrue(installation_changed(root))
            manifest.write_text("original")
            added = skill.with_name("helper.py")
            added.touch()
            self.assertTrue(installation_changed(root))
            git("add", ".")
            self.assertTrue(installation_changed(root))
            git("commit", "-m", "test: add helper fixture")
            self.assertFalse(installation_changed(root))
            added.unlink()
            self.assertTrue(installation_changed(root))
