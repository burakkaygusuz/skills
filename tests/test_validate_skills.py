"""Unit tests for scripts/validate_skills.py."""

import json
import sys
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET
from itertools import product
from pathlib import Path

if "skills_ref" not in sys.modules:
    # CI installs the real package only to run the script.
    stub = types.ModuleType("skills_ref")
    stub.__dict__["validate"] = lambda _path: []
    sys.modules["skills_ref"] = stub

from scripts.validate_skills import (
    check_frontmatter_standards,
    check_independence,
    check_markdown_links,
    check_marketplace,
    check_openai_yaml_icons,
    check_readme,
    check_script_references,
)

ROOT = Path(__file__).resolve().parents[1]
ALPHA = {"name": "alpha", "skills": ["./skills/alpha"]}
BETA = {"name": "beta", "skills": ["./skills/beta"]}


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
                [{"name": "alpha", "skills": [*ALPHA["skills"], *BETA["skills"]]}],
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
        names = sorted(
            path.parent.name for path in (ROOT / "skills").glob("*/SKILL.md")
        )
        self.assertTrue(names)
        self.assertEqual(check_independence(ROOT / "skills", names), [])


def validate_svg(path: Path) -> list[str]:
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        return [f"Invalid XML: {exc}"]
    errors: list[str] = []
    if root.tag.rsplit("}", 1)[-1] != "svg":
        errors.append("Root element must be <svg>.")
    if not (root.get("viewBox") or "").strip():
        errors.append("Add a non-empty viewBox attribute to <svg>.")
    if root.get("role") != "img":
        errors.append('Add role="img" to <svg>.')
    return errors


class CheckFrontmatterStandardsTests(unittest.TestCase):
    def errors(self, content: str) -> list[tuple[int | None, str]]:
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "SKILL.md"
            manifest.write_text(content, encoding="utf-8")
            errors = check_frontmatter_standards([manifest])
            self.assertTrue(all(path == manifest for path, _, _ in errors))
            return [(line, message) for _, line, message in errors]

    def test_valid_frontmatter(self) -> None:
        for content in (
            '---\nname: alpha\nlicense: MIT\nmetadata:\n  version: "1.0.0"\n---\n# Alpha\n',
            "---\nname: alpha\nlicense: 'Apache-2.0'\nmetadata:\n  author: team\n  version: 2.3.4 # release\n...\n# Alpha\n",
        ):
            with self.subTest(content=content):
                self.assertEqual(self.errors(content), [])

    def test_invalid_frontmatter(self) -> None:
        cases = (
            ("# No frontmatter\n", 1, "Add YAML frontmatter"),
            ("---\nname: alpha\nlicense: MIT\n", 1, "Close the YAML frontmatter"),
            (
                '---\nname: alpha\nmetadata:\n  version: "1.0.0"\n---\n',
                1,
                "Add a non-empty 'license' field",
            ),
            (
                '---\nname: alpha\nlicense: ""\nmetadata:\n  version: "1.0.0"\n---\n',
                3,
                "Add a non-empty 'license' field",
            ),
            (
                '---\nname: alpha\nlicense: null\nmetadata:\n  version: "1.0.0"\n---\n',
                3,
                "Add a non-empty 'license' field",
            ),
            (
                "---\nname: alpha\nlicense: MIT\n---\n",
                1,
                "Add 'metadata.version' as a semver string",
            ),
            (
                '---\nname: alpha\nlicense: MIT\nmetadata:\n  version: "1.0"\n---\n',
                5,
                "got '1.0'",
            ),
            (
                '---\nname: alpha\nlicense: MIT\nmetadata:\n  version: "v1.0.0"\n---\n',
                5,
                "got 'v1.0.0'",
            ),
            (
                '---\nname: alpha\nlicense: MIT\nmetadata:\n  version: "01.0.0"\n---\n',
                5,
                "got '01.0.0'",
            ),
            (
                '---\nname: alpha\nlicense: MIT\nmetadata:\n  version: "1.\u0660.0"\n---\n',
                5,
                "got '1.\u0660.0'",
            ),
        )
        for content, line, snippet in cases:
            with self.subTest(content=content):
                ((actual_line, message),) = self.errors(content)
                self.assertEqual(actual_line, line)
                self.assertIn(snippet, message)

    def test_repository_manifests_pass(self) -> None:
        manifests = sorted((ROOT / "skills").glob("*/SKILL.md"))
        self.assertTrue(manifests)
        self.assertEqual(check_frontmatter_standards(manifests), [])


class CheckMarkdownLinksTests(unittest.TestCase):
    def test_valid_and_ignored_links(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            skill = repo / "skills" / "alpha"
            refs = skill / "references"
            refs.mkdir(parents=True)
            (refs / "guide.md").write_text("# Guide\n", encoding="utf-8")
            (skill / "README.md").write_text(
                "\n".join(
                    [
                        "[Guide](references/guide.md#section?tab=1)",
                        "[Angle](<references/guide.md> 'Title')",
                        "[Web](https://example.com/missing)",
                        "[HTTP](http://example.com/missing)",
                        "[Mail](mailto:test@example.com)",
                        "[Anchor](#local)",
                        "Inline `[bad](missing.md)` ignored.",
                        "```markdown",
                        "[fenced](missing.md)",
                        "```",
                        "~~~md",
                        "[tilde](missing.md)",
                        "~~~",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            (skill / "SKILL.md").write_text("# Alpha\n", encoding="utf-8")
            self.assertEqual(check_markdown_links(repo / "skills", repo), [])

    def test_detects_broken_and_escaping_links(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            skill = repo / "skills" / "alpha"
            refs = skill / "references"
            refs.mkdir(parents=True)
            (skill / "SKILL.md").write_text(
                "Line 1\n[Bad](nope.md)\n", encoding="utf-8"
            )
            (skill / "README.md").write_text(
                "![Img](../../../outside.svg)\n", encoding="utf-8"
            )
            (refs / "detail.md").write_text("[Missing](gone.md)\n", encoding="utf-8")

            errors = check_markdown_links(repo / "skills", repo)
            found = {
                (path.relative_to(repo).as_posix(), line): msg
                for path, line, msg in errors
            }
            self.assertEqual(len(found), 3)
            self.assertIn(
                "Fix the broken relative link 'nope.md'.",
                found[("skills/alpha/SKILL.md", 2)],
            )
            self.assertIn(
                "Link targets must stay inside the repository root.",
                found[("skills/alpha/README.md", 1)],
            )
            self.assertIn(
                "Fix the broken relative link 'gone.md'.",
                found[("skills/alpha/references/detail.md", 1)],
            )

    def test_link_and_code_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            skill = Path(directory) / "skills" / "alpha"
            skill.mkdir(parents=True)
            for name in ("a(b).md", "my file.md", "icon.svg"):
                (skill / name).touch()
            for text, broken in (
                ("[x](a(b).md)", []),
                ("[x](my%20file.md)", []),
                ("[x](<my file.md>)", []),
                ('[x](icon.svg "Title (1)")', []),
                ("[x](gone(b).md)", ["gone(b).md"]),
                ("[![i](icon.svg)](gone.md)", ["gone.md"]),
                ("[a](gone.md) [b](icon.svg) [c](lost.md)", ["gone.md", "lost.md"]),
                ("``a ` b ` [x](gone.md)``", []),
                ("`a` [x](gone.md) `b`", ["gone.md"]),
                ("```a``` text\n[x](gone.md)", ["gone.md"]),
                ("````md\n```\n[x](gone.md)\n````", []),
            ):
                with self.subTest(text=text):
                    (skill / "SKILL.md").write_text(f"{text}\n", encoding="utf-8")
                    errors = check_markdown_links(skill.parent)
                    self.assertEqual(len(errors), len(broken))
                    for name, (_, _, message) in zip(broken, errors):
                        self.assertIn(f"'{name}'", message)

    def test_repository_markdown_links_pass(self) -> None:
        self.assertEqual(check_markdown_links(ROOT / "skills", ROOT), [])


class CheckReadmeTests(unittest.TestCase):
    def test_each_skill_needs_a_row_and_install_commands(self) -> None:
        complete = (
            "| [alpha](skills/alpha/README.md) | Text |\n"
            "/plugin install alpha@market\ncodex plugin add alpha@market\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            readme = Path(directory) / "README.md"
            for text, count in ((complete, 0), ("alpha", 3), (complete[:40], 2)):
                with self.subTest(text=text):
                    readme.write_text(text, encoding="utf-8")
                    errors = check_readme([Path("skills/alpha/SKILL.md")], readme)
                    self.assertEqual(len(errors), count)
                    for path, _, message in errors:
                        self.assertEqual(path, readme)
                        self.assertIn("Add the skill 'alpha' to", message)

    def test_repository_readme_passes(self) -> None:
        manifests = sorted((ROOT / "skills").glob("*/SKILL.md"))
        self.assertEqual(check_readme(manifests, ROOT / "README.md"), [])


class CheckScriptReferencesTests(unittest.TestCase):
    def test_scripts_and_options_must_exist(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            skill = Path(directory) / "alpha"
            (skill / "scripts").mkdir(parents=True)
            (skill / "scripts/run.py").write_text('p.add_argument("--save")\n')
            for line, expected in (
                ("Run `scripts/run.py --save` with `--other`.", None),
                ('python3 "$SKILL_DIR/scripts/run.py" --save  # --later', None),
                ("scripts/run.py --save -- tool --its-option", None),
                ("scripts/run.py --store", "Fix '--store'."),
                ("[run](scripts/old.py)", "Fix 'scripts/old.py'."),
                ("scripts/run.py [--store]", "Fix '--store'."),
                ("scripts/lib/old.py", "Fix 'scripts/lib/old.py'."),
                ("scripts/run.py && scripts/old.py", "Fix 'scripts/old.py'."),
                ("scripts/run.py --save | tee --append log", None),
                ("scripts/run.py --save && git diff --stat", None),
                ("Copy scripts/init.sh.example or my-scripts/a.sh.", None),
                ("Use scripts/run.py.", None),
            ):
                with self.subTest(line=line):
                    (skill / "SKILL.md").write_text(f"# Alpha\n{line}\n")
                    errors = check_script_references(Path(directory))
                    self.assertEqual(len(errors), expected is not None)
                    for path, number, message in errors:
                        self.assertEqual((path, number), (skill / "SKILL.md", 2))
                        self.assertIn(expected or "", message)

    def test_repository_references_pass(self) -> None:
        self.assertEqual(check_script_references(ROOT / "skills"), [])


class CheckOpenaiYamlIconsTests(unittest.TestCase):
    def test_allows_missing_or_valid_icons(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            skills_dir = Path(directory)
            skill = skills_dir / "alpha"
            (skill / "agents").mkdir(parents=True)
            (skill / "assets").mkdir(parents=True)
            (skill / "assets" / "small.svg").write_text("<svg/>", encoding="utf-8")
            (skill / "assets" / "large.png").write_bytes(b"png")
            (skill / "agents" / "openai.yaml").write_text(
                "\n".join(
                    [
                        "interface:",
                        '  icon_small: "assets/small.svg"',
                        "  icon_large: assets/large.png # comment",
                        "  # icon_small: assets/ignored.svg",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            beta = skills_dir / "beta" / "agents"
            beta.mkdir(parents=True)
            (beta / "openai.yaml").write_text(
                "interface:\n  display_name: Beta\n", encoding="utf-8"
            )
            self.assertEqual(check_openai_yaml_icons(skills_dir), [])

    def test_detects_empty_missing_and_escaping_icons(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            skills_dir = Path(directory)
            yaml_path = skills_dir / "alpha" / "agents" / "openai.yaml"
            yaml_path.parent.mkdir(parents=True)
            yaml_path.write_text(
                "\n".join(
                    [
                        "interface:",
                        '  icon_small: ""',
                        "  icon_large: assets/missing.png",
                        "  icon_small: ../escape.svg",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            errors = check_openai_yaml_icons(skills_dir)
            self.assertTrue(all(path == yaml_path for path, _, _ in errors))
            by_line = {line: msg for _, line, msg in errors}
            self.assertIn("or remove the empty field", by_line[2])
            self.assertIn("The referenced icon file does not exist.", by_line[3])
            self.assertIn("must stay inside the skill directory.", by_line[4])

    def test_repository_openai_yaml_icons_pass(self) -> None:
        self.assertEqual(check_openai_yaml_icons(ROOT / "skills"), [])


class SvgIntegrityTests(unittest.TestCase):
    def test_rejects_invalid_svgs(self) -> None:
        cases = (
            ("<svg><unclosed>", "Invalid XML"),
            ('<div viewBox="0 0 10 10" role="img"/>', "Root element must be <svg>."),
            (
                '<svg xmlns="http://www.w3.org/2000/svg" role="img"/>',
                "viewBox",
            ),
            (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"/>',
                'role="img"',
            ),
            (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" role="presentation"/>',
                'role="img"',
            ),
        )
        with tempfile.TemporaryDirectory() as directory:
            for index, (content, snippet) in enumerate(cases):
                path = Path(directory) / f"bad-{index}.svg"
                path.write_text(content, encoding="utf-8")
                with self.subTest(content=content):
                    errors = validate_svg(path)
                    self.assertTrue(any(snippet in err for err in errors), errors)

    def test_repository_svgs_are_valid(self) -> None:
        svgs = sorted((ROOT / "docs" / "images").glob("*.svg"))
        self.assertTrue(svgs)
        for svg in svgs:
            with self.subTest(svg=svg.name):
                self.assertEqual(validate_svg(svg), [])


if __name__ == "__main__":
    unittest.main()
