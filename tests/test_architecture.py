"""Checks for rules that connect files: imports, names of cases, and CI groups."""

import ast
import json
import re
import sys
import unittest
from pathlib import Path

from scripts import ablate_context, check

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_IMPORTS = {
    "skills/*/scripts/*.py": set[str](),
    "scripts/*.py": {"scripts", "skills_ref"},
    "tests/**/*.py": {"scripts", "tests"},
}
NOT_GRADED = {"spec-relay:8"}


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules |= {name.name.split(".")[0] for name in node.names}
        elif isinstance(node, ast.ImportFrom):
            modules.add("." if node.level else str(node.module).split(".")[0])
    return modules


class ArchitectureTests(unittest.TestCase):
    def test_imports_stay_inside_their_layer(self) -> None:
        for pattern, allowed in ALLOWED_IMPORTS.items():
            paths = sorted(ROOT.glob(pattern))
            self.assertTrue(paths, pattern)
            for path in paths:
                with self.subTest(path=path.relative_to(ROOT).as_posix()):
                    other = imported_modules(path) - sys.stdlib_module_names - allowed
                    self.assertEqual(other, set(), f"{pattern} cannot import these.")

    def test_each_eval_has_a_grader(self) -> None:
        evals = {
            f"{path.parents[1].name}:{entry['id']}"
            for path in ROOT.glob("skills/*/evals/evals.json")
            for entry in json.loads(path.read_text(encoding="utf-8"))["evals"]
        }
        graders = ablate_context.GRADERS.keys() - ablate_context.REPOSITORY_PROMPTS
        self.assertEqual(
            evals - NOT_GRADED,
            graders,
            "Add a grader with @case in scripts/ablate_context.py for each eval.",
        )

    def test_case_names_in_the_code_exist(self) -> None:
        skills = [path.parent.name for path in ROOT.glob("skills/*/SKILL.md")]
        pattern = rf'"((?:{"|".join(skills)}|repository):\w+)"'
        for name in ("ablate_context.py", "codex_agent.py"):
            source = (ROOT / "scripts" / name).read_text(encoding="utf-8")
            with self.subTest(file=name):
                found = set(re.findall(pattern, source))
                self.assertTrue(found)
                self.assertEqual(found - ablate_context.GRADERS.keys(), set())

    def test_ci_runs_each_check_group(self) -> None:
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        groups = re.findall(
            r"run: python3 scripts/check\.py (\w+)$", workflow, re.MULTILINE
        )
        self.assertEqual(sorted(groups), sorted(check.CHECKS))


if __name__ == "__main__":
    unittest.main()
