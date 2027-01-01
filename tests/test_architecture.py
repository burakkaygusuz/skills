"""Checks for rules that connect files: imports, names of cases, and CI groups."""

import ast
import json
import re
import subprocess
import sys
import unittest
from itertools import pairwise
from pathlib import Path

from scripts import ablate_context, check

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_IMPORTS = {
    "skills/*/scripts/**/*.py": set[str](),
    "scripts/**/*.py": {"scripts", "skills_ref"},
    "tests/**/*.py": {"scripts", "tests"},
}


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
        for name in (
            "check.py",
            "package_skills.py",
            "validate_skills.py",
            "codex_agent.py",
            "eval_inputs.py",
        ):
            with self.subTest(name=name):
                self.assertNotIn("scripts", imported_modules(ROOT / "scripts" / name))

    def test_installed_scripts_start_alone_and_use_python_39_syntax(self) -> None:
        paths = sorted(ROOT.glob("skills/*/scripts/**/*.py"))
        # The other tests load the scripts. This test starts each one as users do.
        started = [
            subprocess.Popen(
                [sys.executable, "-I", str(path), "--help"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for path in paths
        ]
        for path, process in zip(paths, started):
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                output, errors = process.communicate(timeout=30)
                self.assertEqual((process.returncode, errors), (0, ""))
                self.assertIn("usage:", output)
                ast.parse(
                    path.read_text(encoding="utf-8"),
                    filename=str(path),
                    feature_version=(3, 9),
                )

    def test_names_of_cases_suites_and_ci_groups_match(self) -> None:
        source = (ROOT / "scripts/ablate_context.py").read_text(encoding="utf-8")
        # Find run.hidden("name") and pool.submit(run.hidden, "name").
        referenced = {
            name.value
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call)
            for function, name in pairwise((node.func, *node.args))
            if isinstance(function, ast.Attribute)
            and function.attr == "hidden"
            and isinstance(name, ast.Constant)
        }
        files = {path.stem for path in ablate_context.HIDDEN_TESTS.glob("*.mjs")}
        self.assertEqual(referenced, files)

        evals = {
            f"{path.parents[1].name}:{entry['id']}"
            for path in ROOT.glob("skills/*/evals/evals.json")
            for entry in json.loads(path.read_text(encoding="utf-8"))["evals"]
        }
        graders = ablate_context.GRADERS.keys() - ablate_context.REPOSITORY_PROMPTS
        self.assertEqual(
            evals,
            graders,
            "Add a grader with @case in scripts/ablate_context.py for each eval.",
        )
        with self.assertRaisesRegex(ValueError, "already has a grader"):
            ablate_context.case("spec-relay:1")(lambda _: {})

        skills = [path.parent.name for path in ROOT.glob("skills/*/SKILL.md")]
        pattern = rf'"((?:{"|".join(skills)}|repository):\w+)"'
        for name in ("ablate_context.py", "codex_agent.py"):
            source = (ROOT / "scripts" / name).read_text(encoding="utf-8")
            with self.subTest(file=name):
                found = set(re.findall(pattern, source))
                self.assertTrue(found)
                self.assertEqual(found - ablate_context.GRADERS.keys(), set())

        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        groups = re.findall(
            r"run: python3 scripts/check\.py (\w+)$", workflow, re.MULTILINE
        )
        self.assertEqual(sorted(groups), sorted(check.CHECKS))


if __name__ == "__main__":
    unittest.main()
