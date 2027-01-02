"""The check runner must select the right checks and report each failure."""

import contextlib
import io
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import check


class CheckTests(unittest.TestCase):
    def main(self, *groups: str) -> tuple[int, str]:
        with contextlib.redirect_stdout(io.StringIO()) as output:
            return check.main(list(groups)), output.getvalue()

    def test_main_selects_groups_and_reports_failures(self) -> None:
        good, bad = [sys.executable, "-c", ""], [sys.executable, "-c", "exit(3)"]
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
                actual, output = self.main()
                self.assertEqual(actual, status)
                self.assertIn("FAIL" if status else "PASS", output)
        with (
            patch.object(check, "unit_tests", return_value=(True, "")),
            patch.dict(check.INSTALL, {"sample": lambda: (False, "")}, clear=True),
        ):
            self.assertEqual(self.main("test")[0], 0)
            self.assertEqual(self.main("install")[0], 1)
        status, output = self.main("no-such-group")
        self.assertEqual(status, 2)
        self.assertIn("Unknown group: no-such-group", output)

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

            with (
                self.subTest(ran=ran, passed=passed, errors=errors),
                patch.object(check, "run", side_effect=run),
                patch.object(check.unittest, "TestLoader") as loader,
                patch.object(sys, "path", list(sys.path)),
            ):
                loader.return_value.errors = errors
                loader.return_value.discover.return_value = suite
                self.assertIs(check.unit_tests()[0], expected)

    def test_an_installation_needs_the_files_of_each_plugin(self) -> None:
        for broken in ("", "skill", "agent"):

            def run(command: list[str], env: dict[str, str]) -> tuple[bool, str]:
                home = Path(env.get("CLAUDE_CONFIG_DIR") or env["CODEX_HOME"])
                name = command[-1].split("@")[0]
                if command[2] in {"install", "add"}:
                    for kind, file in (
                        ("skill", f"skills/{name}/SKILL.md"),
                        ("agent", f"skills/{name}/agents/{name}.md"),
                    ):
                        if kind != broken:  # noqa: B023
                            path = home / "cache" / file
                            path.parent.mkdir(parents=True, exist_ok=True)
                            path.touch()
                return True, ""

            clean = {k: v for k, v in os.environ.items() if "CONFIG_DIR" not in k}
            with (
                self.subTest(broken=broken),
                patch.dict(os.environ, clean, clear=True),
                patch.object(check, "run", side_effect=run),
            ):
                self.assertIs(check.INSTALL["Claude Code"]()[0], not broken)
                self.assertIs(check.INSTALL["Codex"]()[0], broken != "skill")
        names = " ".join(check.skill_names())
        for output, expected in ((names, True), ("loop-engineering", False)):
            with patch.object(check, "run", return_value=(True, output)):
                self.assertIs(check.install_skills_cli()[0], expected)


if __name__ == "__main__":
    unittest.main()
