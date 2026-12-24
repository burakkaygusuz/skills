"""Unit tests for scripts/validate_skills.py."""

import json
import sys
import tempfile
import types
import unittest
from itertools import product
from pathlib import Path

if "skills_ref" not in sys.modules:
    # CI installs the real package only to run the script.
    stub = types.ModuleType("skills_ref")
    stub.__dict__["validate"] = lambda _path: []
    sys.modules["skills_ref"] = stub

from scripts.validate_skills import check_independence, check_marketplace

ROOT = Path(__file__).resolve().parents[1]
ALPHA: dict = {"name": "alpha", "skills": ["./skills/alpha"]}
BETA: dict = {"name": "beta", "skills": ["./skills/beta"]}


class CheckMarketplaceTests(unittest.TestCase):
    def errors(self, contents: str | None) -> list[tuple[int | None, str]]:
        with tempfile.TemporaryDirectory() as directory:
            catalog = Path(directory) / "marketplace.json"
            if contents is not None:
                catalog.write_text(contents, encoding="utf-8")
            manifests = [Path("skills", name, "SKILL.md") for name in ("alpha", "beta")]
            errors = check_marketplace(manifests, catalog)
        self.assertTrue(all(path == catalog for path, _, _ in errors))
        return [(line, message) for _, line, message in errors]

    def test_unreadable_marketplace(self) -> None:
        for contents, line, message in (
            (None, None, "Cannot read the marketplace file"),
            ('{\n  "plugins": [\n', 3, "invalid JSON"),
            ('{"plugins": "text"}', None, "Add a 'plugins' list"),
        ):
            with self.subTest(contents=contents):
                ((actual, text),) = self.errors(contents)
                self.assertEqual(actual, line)
                self.assertIn(message, text)

    def test_plugin_entries(self) -> None:
        for plugins, expected in (
            ([ALPHA, BETA], []),
            (["bad", ALPHA, BETA], ["Use an object for each plugin entry."]),
            (
                [ALPHA | {"name": " \t"}, {"skills": BETA["skills"]}],
                ["Add a string 'name' to each plugin entry."] * 2,
            ),
            (
                [{"name": "alpha"}, BETA],
                [
                    "Add a 'skills' list to the plugin 'alpha'.",
                    "Add a plugin entry with the skill path ./skills/alpha.",
                ],
            ),
            (
                [{"name": "alpha", "skills": ALPHA["skills"] + BETA["skills"]}],
                ["List exactly one skill in the plugin 'alpha'."],
            ),
            (
                [ALPHA, {"name": "beta", "skills": [123]}],
                [
                    "Use a string skill path in the plugin 'beta'.",
                    "Add a plugin entry with the skill path ./skills/beta.",
                ],
            ),
            (
                [{"name": "alpha", "skills": ["./skills/ghost"]}, BETA],
                [
                    "Set the skill path in the plugin 'alpha' to './skills/alpha'.",
                    "Add a plugin entry with the skill path ./skills/alpha.",
                    "Remove the entry for ./skills/ghost. That skill does not exist.",
                ],
            ),
            (
                [ALPHA | {"name": "wrong"}, BETA],
                ["Rename the plugin 'wrong' to 'alpha'."],
            ),
            (
                [ALPHA, ALPHA, BETA],
                ["Remove the duplicate entry for ./skills/alpha."],
            ),
        ):
            with self.subTest(plugins=plugins):
                errors = self.errors(json.dumps({"plugins": plugins}))
                self.assertEqual(errors, [(None, message) for message in expected])


class CheckIndependenceTests(unittest.TestCase):
    names = ("loop-engineering", "spec-relay")

    def errors(self, content: bytes) -> list[tuple[Path, int | None, str]]:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "loop-engineering/SKILL.md"
            target.parent.mkdir()
            target.write_bytes(content)
            errors = check_independence(Path(directory), list(self.names))
            self.assertTrue(all(path == target for path, _, _ in errors))
            return errors

    def test_detects_every_spelling(self) -> None:
        for first, separator, last in product(
            ("spec", "Spec", "SPEC"), ("-", "_", " ", "  ", ""), ("relay", "Relay")
        ):
            name = f"{first}{separator}{last}"
            with self.subTest(name=name):
                ((_, line, message),) = self.errors(f"One\nUse {name}.\n".encode())
                self.assertEqual(line, 2)
                self.assertIn(f"'{name}'. Each skill is independent.", message)

    def test_allows_own_name_longer_words_and_binary_files(self) -> None:
        for content in (
            b"loop-engineering is fine.",
            b"myspec-relay and spec-relay2 are other words.",
            b"\x00spec-relay\x00",
        ):
            with self.subTest(content=content):
                self.assertEqual(self.errors(content), [])

    def test_repository_skills_are_independent(self) -> None:
        self.assertEqual(check_independence(ROOT / "skills", list(self.names)), [])


if __name__ == "__main__":
    unittest.main()
