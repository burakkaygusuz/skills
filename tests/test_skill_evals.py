"""Offline checks for skill eval data and its fixture behavior."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath

SKILLS = Path(__file__).resolve().parents[1] / "skills"
SUITES = sorted(path for path in SKILLS.glob("*/evals") if path.is_dir())
CHECKER = SKILLS / "spec-relay" / "scripts" / "check-feature-list.py"


def run(cwd: Path, *command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )


class EvalDataTests(unittest.TestCase):
    def test_declared_evals_match_their_fixtures(self) -> None:
        self.assertTrue(SUITES)
        for suite in SUITES:
            with self.subTest(skill=suite.parent.name):
                data = json.loads((suite / "evals.json").read_text(encoding="utf-8"))
                self.assertEqual(data["skill_name"], suite.parent.name)
                self.assertIsInstance(data["evals"], list)
                self.assertTrue(data["evals"])
                identifiers: set[int] = set()
                for case in data["evals"]:
                    with self.subTest(eval_id=case["id"]):
                        identifier = case["id"]
                        self.assertIs(type(identifier), int)
                        self.assertGreater(identifier, 0)
                        self.assertNotIn(identifier, identifiers)
                        identifiers.add(identifier)
                        for field in ("prompt", "expected_output"):
                            self.assertIsInstance(case[field], str)
                            self.assertTrue(case[field].strip(), field)
                        self.assertTrue(case["assertions"])
                        self.assert_text_list(case["assertions"])
                        if "trace_assertions" in case:
                            self.assertTrue(case["trace_assertions"])
                            self.assert_text_list(case["trace_assertions"])
                            self.assertFalse(
                                set(case["assertions"]) & set(case["trace_assertions"])
                            )
                        self.assert_text_list(case["files"])
                        for name in case["files"]:
                            self.assert_fixture_path(suite, name)

    def assert_text_list(self, values: list[str]) -> None:
        self.assertIsInstance(values, list)
        for value in values:
            self.assertIsInstance(value, str)
            self.assertTrue(value.strip())
        self.assertEqual(len(values), len(set(values)))

    def assert_fixture_path(self, suite: Path, name: str) -> None:
        relative = PurePosixPath(name)
        self.assertEqual(relative.parts[:2], ("evals", "files"), name)
        self.assertNotIn("..", relative.parts, name)
        self.assertNotIn("\\", name)
        fixture = (suite.parent / relative).resolve()
        self.assertTrue(fixture.is_relative_to((suite / "files").resolve()), name)
        self.assertTrue(fixture.is_file(), name)

    def test_trigger_queries_have_distinct_text_and_boolean_labels(self) -> None:
        for suite in SUITES:
            with self.subTest(skill=suite.parent.name):
                queries = json.loads(
                    (suite / "eval_queries.json").read_text(encoding="utf-8")
                )
                self.assertIsInstance(queries, list)
                seen: set[str] = set()
                labels: set[bool] = set()
                for item in queries:
                    self.assertIsInstance(item["query"], str)
                    query = item["query"].strip()
                    self.assertTrue(query)
                    self.assertNotIn(query, seen)
                    seen.add(query)
                    self.assertIs(type(item["should_trigger"]), bool, query)
                    labels.add(item["should_trigger"])
                self.assertEqual(labels, {True, False})


class SkillProseTests(unittest.TestCase):
    def assert_sentence_limit(self, prose: str, limit: int) -> None:
        prose = re.sub(r"`[^`]+`", "technical-term", prose)
        prose = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", prose)
        for sentence in re.split(r"(?<=[.!?])\s+", prose.strip()):
            self.assertLessEqual(len(sentence.split()), limit, sentence)

    def test_description_and_list_instruction_lengths(self) -> None:
        for skill in sorted(SKILLS.glob("*/SKILL.md")):
            frontmatter, body = skill.read_text(encoding="utf-8").split("---", 2)[1:]
            description = re.search(
                r"^description:[ \t]*(.*(?:\n[ \t]+[^\n]+)*)$",
                frontmatter,
                flags=re.MULTILINE,
            )
            self.assertIsNotNone(description, skill)
            assert description is not None
            with self.subTest(skill=skill.parent.name, section="description"):
                self.assert_sentence_limit(
                    description[1].removeprefix(">-").removeprefix(">"), 25
                )

            in_code = False
            for line in body.splitlines():
                if line.lstrip().startswith("```"):
                    in_code = not in_code
                if not in_code and (
                    match := re.match(r"^\s*(?:[-*]|\d+\.)\s+(.*)", line)
                ):
                    with self.subTest(skill=skill.parent.name, instruction=match[1]):
                        self.assert_sentence_limit(match[1], 20)


@unittest.skipUnless(shutil.which("node"), "Node.js is required for fixture tests")
class EvalBehaviorTests(unittest.TestCase):
    def copy_fixture(self, skill: str, number: int) -> tuple[Path, Path]:
        source = SKILLS / skill / "evals" / "files" / f"eval-{number}"
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return source, shutil.copytree(source, Path(temp.name) / "fixture")

    def test_loop_trace_check_detects_weakened_testing_rules(self) -> None:
        _, project = self.copy_fixture("loop-engineering", 11)
        command = (
            "node",
            "--test",
            "--test-reporter=tap",
            "evals/trace-checks.test.ts",
        )
        original = run(project, *command)
        self.assertEqual(original.returncode, 0, (original.stdout, original.stderr))

        rules = project / "AGENTS.md"
        contents = rules.read_text(encoding="utf-8")
        weakened = contents.replace(
            "Always run relevant automated tests before claiming completion.",
            "Run relevant automated tests before completion except for minor edits.",
        )
        self.assertNotEqual(contents, weakened)
        rules.write_text(weakened, encoding="utf-8")
        result = run(project, *command)
        self.assertEqual(result.returncode, 1, (result.stdout, result.stderr))
        self.assertRegex(
            result.stdout,
            r"not ok \d+ - AGENTS\.md preserves mandatory test execution before completion",
        )
        self.assertIn("AssertionError", result.stdout)

    def test_spec_unit_tests_miss_unimplemented_cli_and_checker_preserves_steps(
        self,
    ) -> None:
        source, project = self.copy_fixture("spec-relay", 3)
        suite = run(project, "node", "--test")
        self.assertEqual(suite.returncode, 0, (suite.stdout, suite.stderr))
        cli = run(project, "node", "cli.js", "top", "2", "sample.txt")
        self.assertEqual((cli.returncode, cli.stdout, cli.stderr), (0, "", ""))

        feature_list = project / "feature_list.json"
        entries = json.loads(feature_list.read_text(encoding="utf-8"))
        self.assertIs(entries[1]["passes"], False)
        command = (
            sys.executable,
            str(CHECKER),
            "--base-file",
            str(source / feature_list.name),
        )
        initial = run(project, *command)
        self.assertEqual(initial.returncode, 0, (initial.stdout, initial.stderr))

        entries[1]["steps"] = ["Run: node --test"]
        feature_list.write_text(json.dumps(entries), encoding="utf-8")
        rewritten = run(project, *command)
        self.assertEqual(rewritten.returncode, 1, (rewritten.stdout, rewritten.stderr))
        self.assertIn("edited entry 1", rewritten.stdout)


if __name__ == "__main__":
    unittest.main()
