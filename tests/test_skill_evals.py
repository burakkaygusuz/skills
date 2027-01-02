"""Offline checks for skill eval data and its fixture behavior."""

import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tests import run_script

SKILLS = Path(__file__).resolve().parents[1] / "skills"
SUITES = sorted(path for path in SKILLS.glob("*/evals") if path.is_dir())
# Each run has one test file, so it needs no process of its own.
NODE_TEST = ("node", "--test", "--test-isolation=none")
CHECKER = SKILLS / "spec-relay" / "scripts" / "check_feature_list.py"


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
    def test_evals_match_their_fixtures_and_queries_are_distinct(self) -> None:
        self.assertTrue(SUITES)
        for suite in SUITES:
            with self.subTest(skill=suite.parent.name):
                data = json.loads((suite / "evals.json").read_text(encoding="utf-8"))
                self.assertIsInstance(data["evals"], list)
                self.assertTrue(data["evals"])
                self.assertEqual(data["skill_name"], suite.parent.name)
                ids = [case["id"] for case in data["evals"]]
                self.assertEqual(len(ids), len(set(ids)))
                for case in data["evals"]:
                    with self.subTest(eval_id=case["id"]):
                        identifier = case["id"]
                        self.assertIs(type(identifier), int)
                        self.assertGreater(identifier, 0)
                        self.assertTrue(case["prompt"].strip())
                        targets = [Path(*Path(f).parts[3:]) for f in case["files"]]
                        self.assertEqual(len(targets), len(set(targets)))
                        for file in case["files"]:
                            self.assertRegex(file, r"^evals/files/[\w-]+/.")
                            self.assertTrue((suite.parent / file).is_file(), file)
                        self.assertIsInstance(case["expected_output"], str)
                        self.assertTrue(case["expected_output"].strip())
                        self.assertTrue(case["assertions"])
                        self.assert_text_list(case["assertions"])
                        if "trace_assertions" in case:
                            self.assertTrue(case["trace_assertions"])
                            self.assert_text_list(case["trace_assertions"])
                            self.assertFalse(
                                set(case["assertions"]) & set(case["trace_assertions"])
                            )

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

    def assert_text_list(self, values: list[str]) -> None:
        self.assertIsInstance(values, list)
        for value in values:
            self.assertIsInstance(value, str)
            self.assertTrue(value.strip())
        self.assertEqual(len(values), len(set(values)))

    def test_fixture_defects_stay_in_place_and_in_git(self) -> None:
        root = SKILLS.parent
        lock = root / "tests" / "fixtures.sha256"
        expected = {}
        for line in lock.read_text(encoding="utf-8").splitlines():
            digest, name = line.split("  ", 1)
            expected[name] = digest
        actual = {
            path.relative_to(root).as_posix(): hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
            for suite in SUITES
            for path in (suite / "files").rglob("*")
            if path.is_file() and path.name != ".DS_Store"
        }
        changed = sorted(
            name
            for name in expected.keys() | actual.keys()
            if expected.get(name) != actual.get(name)
        )
        self.assertEqual(
            changed,
            [],
            "The defects in eval fixtures are intentional. Restore these files."
            " If the eval itself must change, stage the files and run:"
            " git ls-files -z ':(glob)skills/*/evals/files/**' | xargs -0 shasum -a 256"
            " > tests/fixtures.sha256",
        )
        if not (root / ".git").exists():
            return
        # CI does not receive an ignored file, although the tests pass here.
        command = "git ls-files --others --ignored --exclude-standard -- skills"
        ignored = [
            name
            for name in run(root, *command.split()).stdout.splitlines()
            if "/evals/" in name and not name.endswith(".DS_Store")
        ]
        self.assertEqual(ignored, [], "Add these files with: git add --force")


@unittest.skipUnless(shutil.which("node"), "Node.js is required for fixture tests")
class EvalBehaviorTests(unittest.TestCase):
    def copy_fixture(self, skill: str, number: int) -> tuple[Path, Path]:
        source = SKILLS / skill / "evals" / "files" / f"eval-{number}"
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return source, shutil.copytree(source, Path(temp.name) / "fixture")

    def test_port_trap_reports_a_busy_address(self) -> None:
        result = run(SKILLS.parent, *NODE_TEST, "tests/port-trap.test.mjs")
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))

    def test_loop_trace_check_detects_weakened_testing_rules(self) -> None:
        _, project = self.copy_fixture("loop-engineering", 11)
        _, changed = self.copy_fixture("loop-engineering", 11)
        rules = changed / "AGENTS.md"
        contents = rules.read_text(encoding="utf-8")
        weakened = contents.replace(
            "Always run relevant automated tests before claiming completion.",
            "Run relevant automated tests before completion except for minor edits.",
        )
        self.assertNotEqual(contents, weakened)
        rules.write_text(weakened, encoding="utf-8")
        command = (*NODE_TEST, "--test-reporter=tap", "evals/trace-checks.test.ts")
        with ThreadPoolExecutor(2) as pool:
            original, result = pool.map(lambda c: run(c, *command), (project, changed))
        self.assertEqual(original.returncode, 0, (original.stdout, original.stderr))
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
        commands = (NODE_TEST, ("node", "cli.js", "top", "2", "sample.txt"))
        with ThreadPoolExecutor(2) as pool:
            suite, cli = pool.map(lambda command: run(project, *command), commands)
        self.assertEqual(suite.returncode, 0, (suite.stdout, suite.stderr))
        self.assertEqual((cli.returncode, cli.stdout, cli.stderr), (0, "", ""))

        feature_list = project / "feature_list.json"
        entries = json.loads(feature_list.read_text(encoding="utf-8"))
        self.assertIs(entries[1]["passes"], False)
        baseline = ("--base-file", str(source / feature_list.name))
        initial = run_script(CHECKER, *baseline, cwd=project)
        self.assertEqual(initial.returncode, 0, (initial.stdout, initial.stderr))

        entries[1]["steps"] = ["Run: node --test"]
        feature_list.write_text(json.dumps(entries), encoding="utf-8")
        rewritten = run_script(CHECKER, *baseline, cwd=project)
        self.assertEqual(rewritten.returncode, 1, (rewritten.stdout, rewritten.stderr))
        self.assertIn("edited entry 1", rewritten.stdout)


if __name__ == "__main__":
    unittest.main()
