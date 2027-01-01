"""Unit tests for scripts/validate_skills.py."""

import json
import sys
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET
from importlib.util import find_spec
from itertools import product
from pathlib import Path
from unittest.mock import patch

from tests import run_script

if find_spec("skills_ref") is None:
    # check.py lists the tests without the package, then runs them with it.
    stub = types.ModuleType("skills_ref")
    stub.__dict__["validate"] = lambda _path: []
    sys.modules["skills_ref"] = stub

from scripts.validate_skills import (
    check_frontmatter_standards,
    check_independence,
    check_markdown_links,
    check_marketplace,
    check_openai_yaml_icons,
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

    def test_unreadable_files_and_wrong_entries(self) -> None:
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
        for contents, line, message in (
            (None, None, "Cannot read the marketplace file"),
            ('{\n  "plugins": [\n', 3, "invalid JSON"),
            ('{"plugins": "text"}', None, "Add a 'plugins' list"),
        ):
            with self.subTest(contents=contents):
                ((actual, text),) = self.errors(contents)
                self.assertEqual(actual, line)
                self.assertIn(message, text)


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

    def test_finds_every_spelling_but_not_longer_words(self) -> None:
        for first, separator, last in product(
            ("spec", "Spec", "SPEC"), ("-", "_", " ", "  ", ""), ("relay", "Relay")
        ):
            name = f"{first}{separator}{last}"
            with self.subTest(name=name):
                ((_, line, message),) = self.errors(f"One\nUse {name}.\n".encode())
                self.assertEqual(line, 2)
                self.assertIn(f"'{name}'. Each skill is independent.", message)
        for content in (
            b"loop-engineering is fine.",
            b"myspec-relay and spec-relay2 are other words.",
            b"\x00spec-relay\x00",
        ):
            with self.subTest(content=content):
                self.assertEqual(self.errors(content), [])
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(check_independence(Path(directory), ["alone"]), [])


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

    def test_license_and_version_are_required(self) -> None:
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
        content = "---\nlicense: MIT\nmetadata:\n  version: '1.0.0\n---\n"
        ((_, message),) = self.errors(content)
        self.assertIn("Fix the YAML frontmatter", message)
        missing = Path("no-such-folder/SKILL.md")
        ((path, _, message),) = check_frontmatter_standards([missing])
        self.assertEqual(path, missing)
        self.assertIn("Cannot read SKILL.md", message)
        for content in (
            '---\nname: alpha\nlicense: MIT\nmetadata:\n  version: "1.0.0"\n---\n# Alpha\n',
            # Comments, blank lines, a nested version, and a key after the metadata.
            "---\n# note\n\nmetadata:\n  version: '1.0.0' # it's new\n  tool:\n    version: x\nlicense: MIT\n---\n",
            "---\nname: alpha\nlicense: 'Apache-2.0'\nmetadata:\n  author: team\n  version: 2.3.4 # release\n...\n# Alpha\n",
        ):
            with self.subTest(content=content):
                self.assertEqual(self.errors(content), [])

    def test_frontmatter_is_read_as_yaml(self) -> None:
        version = "metadata:\n  version: 1.0.0\n"
        for fields in (
            f"license:\n  MIT\n{version}",
            f'"license": MIT\n{version}',
            "license: MIT\nmetadata :\n  version : 1.0.0\n",
            "license: MIT\nmetadata:\n  version: |-\n    1.0.0\n",
        ):
            with self.subTest(fields=fields):
                self.assertEqual(self.errors(f"---\n{fields}---\n"), [])
        for fields, line, snippet in (
            (f"license: >-\n{version}", 2, "Add a non-empty 'license' field"),
            ("license: MIT\nmetadata:\n  version: 1.0.0#1\n", 4, "got '1.0.0#1'"),
            (f"license: MIT\nlicense: MIT\n{version}", 1, "Fix the YAML"),
        ):
            with self.subTest(fields=fields):
                ((actual_line, message),) = self.errors(f"---\n{fields}---\n")
                self.assertEqual(actual_line, line)
                self.assertIn(snippet, message)


class CheckMarkdownLinksTests(unittest.TestCase):
    def test_relative_links_must_reach_a_file_in_the_repository(self) -> None:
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
                        "[Query](?tab=1)",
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
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("assets/report.md", "references/nested/guide.md"):
                file = root / "alpha" / name
                file.parent.mkdir(parents=True)
                file.write_text("[missing](gone.md)")
            self.assertEqual(len(check_markdown_links(root)), 2)
            unreadable = root / "alpha/SKILL.md"
            unreadable.mkdir()
            ((path, line, message),) = check_markdown_links(root)[:1]
            self.assertEqual((path, line), (unreadable, None))
            self.assertIn("Cannot read Markdown file", message)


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
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "alpha"
            (skill / "scripts").mkdir(parents=True)
            (skill / "scripts/run.py").write_text("""import argparse
p = argparse.ArgumentParser(description="--obsolete")
p.add_argument('-v', '--valid')
""")
            (skill / "SKILL.md").write_text("scripts/run.py --valid --help --obsolete")
            errors = check_script_references(root)
            self.assertEqual(len(errors), 1)
            self.assertIn("--obsolete", errors[0][2])
            # Other scripts declare options in quotes. A broken script is reported.
            (skill / "scripts/run.sh").write_text('case "$1" in "--fast") ;; esac')
            (skill / "scripts/bad.py").write_text("def")
            (skill / "scripts/plain.py").write_text(
                "import argparse\nargparse.ArgumentParser(add_help=False)"
            )
            for text, expected in (
                ("scripts/run.sh --fast", None),
                ("scripts/run.sh --slow", "Fix '--slow'."),
                ("scripts/bad.py", "invalid syntax"),
                ("scripts/plain.py --help", "Fix '--help'."),
            ):
                with self.subTest(text=text):
                    (skill / "SKILL.md").write_text(text)
                    messages = [m for _, _, m in check_script_references(root)]
                    self.assertEqual(len(messages), expected is not None)
                    self.assertIn(expected or "", "".join(messages))


class ImageTests(unittest.TestCase):
    def test_icons_and_svgs_are_usable(self) -> None:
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
                        '  icon_small: "assets/small.svg" # comment',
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
                        '  icon_small: "assets/unclosed.svg',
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
            self.assertIn("The referenced icon file does not exist.", by_line[5])
            yaml_path.unlink()
            yaml_path.mkdir()
            ((_, _, message),) = check_openai_yaml_icons(skills_dir)
            self.assertIn("Cannot read openai.yaml", message)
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
        images = ROOT / "docs" / "images"
        for svg in sorted(images.glob("*.svg")):
            with self.subTest(svg=svg.name):
                self.assertEqual(validate_svg(svg), [])
        pngs = sorted(images.glob("*.png"))
        self.assertTrue(pngs)
        for png in pngs:
            with self.subTest(png=png.name):
                self.assertEqual(png.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")


class MainTests(unittest.TestCase):
    def test_the_repository_passes_and_a_bad_copy_fails(self) -> None:
        script = ROOT / "scripts/validate_skills.py"
        result = run_script(script, cwd=ROOT)
        self.assertEqual((result.returncode, result.stdout), (0, ""))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "skills/alpha").mkdir(parents=True)
            (root / "skills/alpha/SKILL.md").write_text("[x](50%.md)\n")
            row = "| [alpha](skills/alpha/README.md) | Text |\n"
            install = "/plugin install alpha@market\ncodex plugin add alpha@market\n"
            for readme, count in ((row + install, 0), ("alpha", 3), (row, 2)):
                (root / "README.md").write_text(readme)
                with self.subTest(readme=readme):
                    with patch.dict("os.environ", GITHUB_ACTIONS="false"):
                        result = run_script(script, cwd=root)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(
                        result.stdout.count("README.md: Add the skill 'alpha' to"),
                        count,
                    )
                    self.assertIn("skills/alpha/SKILL.md:1: Fix", result.stdout)
                    # Only the skills_ref results name this file without a line.
                    self.assertIn("skills/alpha/SKILL.md: ", result.stdout)
            result = run_script(script, "--github", cwd=root)
            self.assertIn("::error file=README.md::Add the skill", result.stdout)
            self.assertIn(
                "::error file=skills/alpha/SKILL.md,line=1::Fix the broken relative"
                " link '50%25.md'.",
                result.stdout,
            )


if __name__ == "__main__":
    unittest.main()
