"""Unit tests for scripts/validate_skills.py."""

from __future__ import annotations

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

Error = tuple[Path, int | None, str]


class _SkillsRefStub(types.ModuleType):
    @staticmethod
    def validate(_path: Path) -> list[str]:
        return []


def _ensure_skills_ref() -> None:
    if "skills_ref" not in sys.modules:
        sys.modules["skills_ref"] = _SkillsRefStub("skills_ref")


def _check_marketplace(manifests: list[Path], catalog: Path) -> list[Error]:
    _ensure_skills_ref()
    from scripts.validate_skills import check_marketplace

    return check_marketplace(manifests, catalog)


def _check_independence(skills_dir: Path, names: list[str]) -> list[Error]:
    _ensure_skills_ref()
    from scripts.validate_skills import check_independence

    return check_independence(skills_dir, names)


def _make_manifests(root: Path, names: list[str]) -> list[Path]:
    manifests: list[Path] = []
    for name in names:
        skill_dir = root / "skills" / name
        skill_dir.mkdir(parents=True, exist_ok=True)
        manifest = skill_dir / "SKILL.md"
        manifest.write_text(f"# {name}\n", encoding="utf-8")
        manifests.append(manifest)
    return manifests


class CheckMarketplaceTests(unittest.TestCase):
    def test_valid_marketplace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifests = _make_manifests(root, ["alpha-skill", "beta-skill"])
            catalog = root / "marketplace.json"
            catalog.write_text(
                json.dumps(
                    {
                        "plugins": [
                            {"name": "alpha-skill", "skills": ["./skills/alpha-skill"]},
                            {"name": "beta-skill", "skills": ["./skills/beta-skill"]},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(_check_marketplace(manifests, catalog), [])

    def test_missing_marketplace_file_returns_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifests = _make_manifests(root, ["alpha-skill"])
            catalog = root / "missing.json"
            errors = _check_marketplace(manifests, catalog)
            self.assertEqual(len(errors), 1)
            path, line, message = errors[0]
            self.assertEqual(path, catalog)
            self.assertIsNone(line)
            self.assertIn("Cannot read the marketplace file", message)

    def test_malformed_json_returns_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifests = _make_manifests(root, ["alpha-skill"])
            catalog = root / "marketplace.json"
            catalog.write_text('{\n  "plugins": [\n', encoding="utf-8")
            errors = _check_marketplace(manifests, catalog)
            self.assertEqual(len(errors), 1)
            path, line, message = errors[0]
            self.assertEqual(path, catalog)
            self.assertIsInstance(line, int)
            self.assertIn("invalid JSON", message)

    def test_missing_plugins_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifests = _make_manifests(root, ["alpha-skill"])
            catalog = root / "marketplace.json"
            catalog.write_text(json.dumps({"plugins": "not-a-list"}), encoding="utf-8")
            errors = _check_marketplace(manifests, catalog)
            self.assertEqual(
                errors,
                [(catalog, None, "Add a 'plugins' list to the marketplace file.")],
            )

    def test_non_dict_plugin_entry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifests = _make_manifests(root, ["alpha-skill"])
            catalog = root / "marketplace.json"
            catalog.write_text(
                json.dumps(
                    {
                        "plugins": [
                            "bad-entry",
                            {"name": "alpha-skill", "skills": ["./skills/alpha-skill"]},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            errors = _check_marketplace(manifests, catalog)
            self.assertEqual(
                errors,
                [(catalog, None, "Use an object for each plugin entry.")],
            )

    def test_missing_and_whitespace_names_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifests = _make_manifests(root, ["alpha-skill", "beta-skill"])
            catalog = root / "marketplace.json"
            catalog.write_text(
                json.dumps(
                    {
                        "plugins": [
                            {"skills": ["./skills/alpha-skill"]},
                            {"name": "   \t ", "skills": ["./skills/beta-skill"]},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            errors = _check_marketplace(manifests, catalog)
            messages = [msg for _, _, msg in errors]
            self.assertEqual(
                messages,
                [
                    "Add a string 'name' to each plugin entry.",
                    "Add a string 'name' to each plugin entry.",
                ],
            )

    def test_wrong_skill_count_and_non_string_skill_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifests = _make_manifests(root, ["alpha-skill", "beta-skill"])
            catalog = root / "marketplace.json"
            catalog.write_text(
                json.dumps(
                    {
                        "plugins": [
                            {
                                "name": "alpha-skill",
                                "skills": [
                                    "./skills/alpha-skill",
                                    "./skills/beta-skill",
                                ],
                            },
                            {"name": "beta-skill", "skills": [123]},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            errors = _check_marketplace(manifests, catalog)
            messages = [msg for _, _, msg in errors]
            self.assertIn(
                "List exactly one skill in the plugin 'alpha-skill'.", messages
            )
            self.assertIn(
                "Use a string skill path in the plugin 'beta-skill'.", messages
            )

    def test_path_mismatch_to_unknown_skill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifests = _make_manifests(root, ["alpha-skill"])
            catalog = root / "marketplace.json"
            catalog.write_text(
                json.dumps(
                    {
                        "plugins": [
                            {"name": "alpha-skill", "skills": ["./skills/ghost-skill"]}
                        ]
                    }
                ),
                encoding="utf-8",
            )
            errors = _check_marketplace(manifests, catalog)
            messages = [msg for _, _, msg in errors]
            self.assertIn(
                "Set the skill path in the plugin 'alpha-skill' to './skills/alpha-skill'.",
                messages,
            )
            self.assertIn(
                "Add a plugin entry with the skill path ./skills/alpha-skill.",
                messages,
            )
            self.assertIn(
                "Remove the entry for ./skills/ghost-skill. That skill does not exist.",
                messages,
            )

    def test_path_mismatch_to_real_skill_suggests_rename(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifests = _make_manifests(root, ["alpha-skill"])
            catalog = root / "marketplace.json"
            catalog.write_text(
                json.dumps(
                    {
                        "plugins": [
                            {"name": "wrong-name", "skills": ["./skills/alpha-skill"]}
                        ]
                    }
                ),
                encoding="utf-8",
            )
            errors = _check_marketplace(manifests, catalog)
            self.assertEqual(
                errors,
                [(catalog, None, "Rename the plugin 'wrong-name' to 'alpha-skill'.")],
            )

    def test_duplicate_skill_entry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifests = _make_manifests(root, ["alpha-skill"])
            catalog = root / "marketplace.json"
            catalog.write_text(
                json.dumps(
                    {
                        "plugins": [
                            {"name": "alpha-skill", "skills": ["./skills/alpha-skill"]},
                            {"name": "alpha-skill", "skills": ["./skills/alpha-skill"]},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            errors = _check_marketplace(manifests, catalog)
            self.assertEqual(
                errors,
                [
                    (
                        catalog,
                        None,
                        "Remove the duplicate entry for ./skills/alpha-skill.",
                    )
                ],
            )


class CheckIndependenceTests(unittest.TestCase):
    def test_detects_all_separator_forms(self) -> None:
        variants = [
            ("hyphen", "Use spec-relay here."),
            ("underscore", "Use spec_relay here."),
            ("single_space", "Use spec relay here."),
            ("double_space", "Use spec  relay here."),
            ("concatenated", "Use specrelay here."),
            ("mixed_case_double_space", "Use Spec  Relay here."),
        ]
        for label, line_text in variants:
            with (
                self.subTest(variant=label),
                tempfile.TemporaryDirectory() as tmp,
            ):
                skills_dir = Path(tmp) / "skills"
                (skills_dir / "loop-engineering").mkdir(parents=True)
                (skills_dir / "spec-relay").mkdir(parents=True)
                target = skills_dir / "loop-engineering" / "SKILL.md"
                target.write_text(f"Line 1\n{line_text}\n", encoding="utf-8")

                errors = _check_independence(
                    skills_dir, ["loop-engineering", "spec-relay"]
                )
                self.assertEqual(len(errors), 1)
                path, line_num, message = errors[0]
                self.assertEqual(path, target)
                self.assertEqual(line_num, 2)
                self.assertIn("Each skill is independent.", message)

    def test_allows_self_reference_word_boundaries_and_binary_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skills_dir = Path(tmp) / "skills"
            (skills_dir / "loop-engineering").mkdir(parents=True)
            (skills_dir / "spec-relay").mkdir(parents=True)
            (skills_dir / "loop-engineering" / "SKILL.md").write_text(
                "loop-engineering is fine.\nmyspec-relay and spec-relay2 are not exact matches.\n",
                encoding="utf-8",
            )
            (skills_dir / "loop-engineering" / "asset.bin").write_bytes(
                b"\x00spec-relay\x00"
            )

            errors = _check_independence(skills_dir, ["loop-engineering", "spec-relay"])
            self.assertEqual(errors, [])

    def test_repo_skills_have_no_false_positives(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        skills_dir = repo_root / "skills"
        names = [
            manifest.parent.name for manifest in sorted(skills_dir.glob("*/SKILL.md"))
        ]
        self.assertGreaterEqual(len(names), 2)
        self.assertEqual(_check_independence(skills_dir, names), [])


if __name__ == "__main__":
    unittest.main()
