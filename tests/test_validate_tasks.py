"""Tests for the persistent-agent tasks.json validator."""

from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PATH = (
    Path(__file__).resolve().parents[1]
    / "skills/persistent-agent/scripts/validate_tasks.py"
)
spec = importlib.util.spec_from_file_location("validate_tasks", PATH)
assert spec is not None and spec.loader is not None
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


def make_task(**overrides: object) -> dict[str, object]:
    """Return a valid pending task with optional field overrides."""
    task: dict[str, object] = {
        "id": "T01",
        "outcome": "Export filtered inventory",
        "depends_on": [],
        "acceptance": ["Only matching rows appear in CSV"],
        "status": "pending",
        "evidence": [],
        "blocker": None,
    }
    task.update(overrides)
    return task


def make_doc(**overrides: object) -> dict[str, object]:
    """Return a valid minimal tasks.json document with optional overrides."""
    doc: dict[str, object] = {
        "version": 1,
        "project": "inventory",
        "goal": "Export filtered inventory",
        "tasks": [make_task()],
    }
    doc.update(overrides)
    return doc


def full_doc() -> dict[str, object]:
    """Return a valid document exercising optional fields and all statuses."""
    return {
        "version": 1,
        "project": "inventory",
        "goal": "Ship filtered CSV export",
        "constraints": ["Preserve existing CSV columns", ""],
        "setup": ["Use the documented local test fixture"],
        "baseline": "python3 -m unittest passes",
        "tasks": [
            make_task(
                id="T01",
                outcome="Filter query works",
                status="passed",
                evidence=["unit test: 3 passed (logs/t01.txt)"],
                blocker=None,
            ),
            make_task(
                id="T02",
                outcome="CSV writer uses active filter",
                depends_on=["T01"],
                status="in_progress",
                evidence=[],
                blocker=None,
            ),
            make_task(
                id="T03",
                outcome="Upload export to production bucket",
                depends_on=["T01"],
                status="blocked",
                evidence=[],
                blocker="Waiting for explicit user approval to upload",
            ),
            make_task(
                id="T04",
                outcome="Verify end-to-end download flow",
                depends_on=["T02", "T03"],
                status="pending",
                evidence=[],
                blocker=None,
            ),
        ],
    }


class SchemaValidationTests(unittest.TestCase):
    def test_valid_full_and_minimal_schemas(self) -> None:
        self.assertEqual(validator.validate_tasks_data(make_doc()), [])
        self.assertEqual(validator.validate_tasks_data(full_doc()), [])
        self.assertEqual(validator.validate_tasks_data(make_doc(tasks=[])), [])
        minimal_optional = make_doc(constraints=[], setup=[], baseline="")
        self.assertEqual(validator.validate_tasks_data(minimal_optional), [])

    def test_valid_deep_acyclic_dag_and_diamond(self) -> None:
        chain_len = 1500
        chain = [
            make_task(
                id=f"T{i:04d}",
                depends_on=[f"T{i - 1:04d}"] if i > 0 else [],
            )
            for i in range(chain_len)
        ]
        self.assertEqual(validator.validate_tasks_data(make_doc(tasks=chain)), [])

        diamond = [
            make_task(id="A", depends_on=[]),
            make_task(id="B", depends_on=["A"]),
            make_task(id="C", depends_on=["A"]),
            make_task(id="D", depends_on=["B", "C"]),
        ]
        self.assertEqual(validator.validate_tasks_data(make_doc(tasks=diamond)), [])

    def test_non_object_root_rejected(self) -> None:
        for bad in ([], "text", 123, None, True):
            with self.subTest(bad=bad):
                errors = validator.validate_tasks_data(bad)
                self.assertEqual(errors, ["Top-level JSON value must be an object"])

    def test_missing_required_top_level_fields(self) -> None:
        for key in ("version", "project", "goal", "tasks"):
            with self.subTest(key=key):
                doc = make_doc()
                del doc[key]
                errors = validator.validate_tasks_data(doc)
                self.assertTrue(
                    any(
                        f"Missing required top-level fields: {key}" in e for e in errors
                    ),
                    errors,
                )

    def test_boolean_and_wrong_version_rejected(self) -> None:
        for bad in (True, False, 0, 2, 1.0, "1", None):
            with self.subTest(bad=bad):
                errors = validator.validate_tasks_data(make_doc(version=bad))
                self.assertEqual(errors, ["version must be integer 1"])

    def test_empty_or_non_string_project_and_goal_rejected(self) -> None:
        for field in ("project", "goal"):
            for bad in ("", "   \t\n", 123, None, []):
                with self.subTest(field=field, bad=bad):
                    errors = validator.validate_tasks_data(make_doc(**{field: bad}))
                    self.assertEqual(errors, [f"{field} must be a non-empty string"])

    def test_bad_optional_field_types_rejected(self) -> None:
        for field in ("constraints", "setup"):
            for bad in ("not-a-list", {}, None, 123):
                with self.subTest(field=field, bad=bad):
                    errors = validator.validate_tasks_data(make_doc(**{field: bad}))
                    self.assertEqual(errors, [f"{field} must be a list of strings"])
            errors = validator.validate_tasks_data(make_doc(**{field: ["ok", 42]}))
            self.assertEqual(errors, [f"{field}[1] must be a string"])

        for bad in (123, [], {}, None, True):
            with self.subTest(field="baseline", bad=bad):
                errors = validator.validate_tasks_data(make_doc(baseline=bad))
                self.assertEqual(errors, ["baseline must be a string"])

    def test_non_list_tasks_and_non_object_task_entry(self) -> None:
        for bad in ({}, "tasks", None, 123):
            with self.subTest(bad=bad):
                errors = validator.validate_tasks_data(make_doc(tasks=bad))
                self.assertEqual(errors, ["tasks must be a list of task objects"])

        errors = validator.validate_tasks_data(make_doc(tasks=["bad", make_task()]))
        self.assertEqual(errors, ["tasks[0] must be a JSON object"])

    def test_missing_required_task_fields(self) -> None:
        required = (
            "id",
            "outcome",
            "depends_on",
            "acceptance",
            "status",
            "evidence",
            "blocker",
        )
        for key in required:
            with self.subTest(key=key):
                task = make_task()
                del task[key]
                errors = validator.validate_tasks_data(make_doc(tasks=[task]))
                self.assertTrue(
                    any("missing required keys" in e and key in e for e in errors),
                    errors,
                )

    def test_empty_or_invalid_task_fields(self) -> None:
        for field in ("id", "outcome"):
            for bad in ("", "   ", 123, None):
                with self.subTest(field=field, bad=bad):
                    task = make_task(**{field: bad})
                    errors = validator.validate_tasks_data(make_doc(tasks=[task]))
                    self.assertTrue(
                        any(
                            f".{field} must be a non-empty string" in e for e in errors
                        ),
                        errors,
                    )

        for field in ("depends_on", "acceptance", "evidence"):
            for bad in ("str", {}, None):
                with self.subTest(field=field, bad=bad):
                    task = make_task(**{field: bad})
                    errors = validator.validate_tasks_data(make_doc(tasks=[task]))
                    self.assertTrue(
                        any(f".{field} must be a list of strings" in e for e in errors),
                        errors,
                    )
            for bad_item in ("", "  \t", 99):
                with self.subTest(field=field, bad_item=bad_item):
                    task = make_task(**{field: [bad_item]})
                    errors = validator.validate_tasks_data(make_doc(tasks=[task]))
                    expected = (
                        "must be a non-empty string"
                        if isinstance(bad_item, str)
                        else "must be a string"
                    )
                    self.assertTrue(
                        any(f".{field}[0] {expected}" in e for e in errors),
                        errors,
                    )

    def test_empty_acceptance_rejected_for_every_status(self) -> None:
        for overrides in (
            {"status": "pending"},
            {"status": "in_progress"},
            {"status": "passed", "evidence": ["test: ok"]},
            {"status": "blocked", "blocker": "Needs approval"},
        ):
            with self.subTest(status=overrides["status"]):
                task = make_task(acceptance=[], **overrides)
                self.assertEqual(
                    validator.validate_tasks_data(make_doc(tasks=[task])),
                    ["task 'T01'.acceptance must include at least one check"],
                )


class ReferenceTests(unittest.TestCase):
    """The agent text must describe the schema that the script enforces."""

    skill = PATH.parents[1]
    reference = (skill / "references/checkpoint-format.md").read_text(encoding="utf-8")

    def test_example_is_valid(self) -> None:
        examples = re.findall(r"```json\n(.*?)```", self.reference, re.DOTALL)
        self.assertTrue(examples)
        for example in examples:
            self.assertEqual(validator.validate_tasks_data(json.loads(example)), [])

    def test_field_tables_match_the_required_keys(self) -> None:
        top, task = re.findall(
            r"\| Field \|.*?\n\n", self.reference + "\n\n", re.DOTALL
        )
        for table, required, optional in (
            (
                top,
                validator.REQUIRED_TOP_LEVEL_KEYS,
                (*validator.OPTIONAL_STR_LIST_KEYS, "baseline"),
            ),
            (task, validator.REQUIRED_TASK_KEYS, ()),
        ):
            rows = dict(re.findall(r"^\| `(\w+)` \| (Yes|No) \|", table, re.MULTILINE))
            self.assertEqual(
                rows, dict.fromkeys(required, "Yes") | dict.fromkeys(optional, "No")
            )

    def test_status_table_matches_the_valid_statuses(self) -> None:
        text = (self.skill / "SKILL.md").read_text(encoding="utf-8")
        table = text.partition("### Task statuses")[2].partition("###")[0]
        statuses = re.findall(r"^\| `(\w+)` \|", table, re.MULTILINE)
        self.assertEqual(sorted(statuses), sorted(validator.VALID_STATUSES))


class GraphAndStatusTests(unittest.TestCase):
    def test_duplicate_task_ids_rejected(self) -> None:
        doc = make_doc(tasks=[make_task(id="T01"), make_task(id="T01")])
        errors = validator.validate_tasks_data(doc)
        self.assertTrue(any("Duplicate task id 'T01'" in e for e in errors), errors)
        self.assertTrue(any("tasks[0]" in e and "tasks[1]" in e for e in errors))

    def test_missing_depends_on_rejected(self) -> None:
        doc = make_doc(tasks=[make_task(id="T01", depends_on=["T99"])])
        errors = validator.validate_tasks_data(doc)
        self.assertEqual(
            errors,
            ["task 'T01'.depends_on references unknown task id 'T99'"],
        )

    def test_unknown_dependency_reported_once(self) -> None:
        for depends_on in (["T99"], ["T99", "T99"]):
            with self.subTest(depends_on=depends_on):
                task = make_task(status="in_progress", depends_on=depends_on)
                self.assertEqual(
                    validator.validate_tasks_data(make_doc(tasks=[task])),
                    ["task 'T01'.depends_on references unknown task id 'T99'"],
                )

    def test_in_progress_requires_passed_dependencies(self) -> None:
        active = make_task(id="T02", status="in_progress", depends_on=["T01"])
        for status, blocker in (("pending", None), ("blocked", "Needs approval")):
            dependency = make_task(status=status, blocker=blocker)
            for tasks in ([dependency, active], [active, dependency]):
                with self.subTest(status=status, first=tasks[0]["id"]):
                    self.assertEqual(
                        validator.validate_tasks_data(make_doc(tasks=tasks)),
                        [
                            (
                                "task 'T02' has status 'in_progress' but its dependency "
                                f"'T01' has status '{status}', not 'passed'"
                            )
                        ],
                    )

        with self.subTest(status="done"):
            errors = validator.validate_tasks_data(
                make_doc(tasks=[make_task(status="done"), active])
            )
            self.assertEqual(len(errors), 1)
            self.assertIn("task 'T01'.status must be one of:", errors[0])

    def test_passed_task_can_depend_on_reopened_task(self) -> None:
        passed = make_task(
            id="T02", status="passed", depends_on=["T01"], evidence=["test: ok"]
        )
        for status, blocker in (
            ("pending", None),
            ("in_progress", None),
            ("blocked", "Needs approval"),
        ):
            with self.subTest(status=status):
                reopened = make_task(status=status, blocker=blocker)
                self.assertEqual(
                    validator.validate_tasks_data(make_doc(tasks=[reopened, passed])),
                    [],
                )

    def test_self_loop_rejected(self) -> None:
        doc = make_doc(tasks=[make_task(id="T01", depends_on=["T01"])])
        errors = validator.validate_tasks_data(doc)
        self.assertEqual(
            errors,
            ["Dependency graph contains a cycle: T01 -> T01"],
        )

    def test_multi_node_cycle_rejected(self) -> None:
        doc = make_doc(
            tasks=[
                make_task(id="T01", depends_on=[]),
                make_task(id="T02", depends_on=["T04"]),
                make_task(id="T03", depends_on=["T02"]),
                make_task(id="T04", depends_on=["T03"]),
            ]
        )
        errors = validator.validate_tasks_data(doc)
        self.assertEqual(len(errors), 1)
        self.assertIn("Dependency graph contains a cycle:", errors[0])
        for node in ("T02", "T03", "T04"):
            self.assertIn(node, errors[0])

    def test_invalid_status_and_multiple_in_progress(self) -> None:
        for bad in ("done", "failed", "", 123, None, True):
            with self.subTest(bad=bad):
                errors = validator.validate_tasks_data(
                    make_doc(tasks=[make_task(status=bad)])
                )
                self.assertEqual(len(errors), 1)
                self.assertIn(".status must be one of:", errors[0])

        doc = make_doc(
            tasks=[
                make_task(id="T01", status="in_progress"),
                make_task(id="T02", status="in_progress"),
            ]
        )
        errors = validator.validate_tasks_data(doc)
        self.assertEqual(len(errors), 1)
        self.assertIn("At most one task may be 'in_progress'", errors[0])
        self.assertIn("T01", errors[0])
        self.assertIn("T02", errors[0])

    def test_passed_requires_non_empty_evidence(self) -> None:
        empty_ev = make_task(status="passed", evidence=[])
        errors = validator.validate_tasks_data(make_doc(tasks=[empty_ev]))
        self.assertEqual(
            errors,
            [
                "task 'T01' has status 'passed' and must include at least one non-empty evidence entry"
            ],
        )

        blank_ev = make_task(status="passed", evidence=["   "])
        errors = validator.validate_tasks_data(make_doc(tasks=[blank_ev]))
        self.assertTrue(
            any("evidence[0] must be a non-empty string" in e for e in errors),
            errors,
        )
        self.assertTrue(
            any("status 'passed' and must include at least one" in e for e in errors),
            errors,
        )

    def test_blocked_requires_non_empty_blocker(self) -> None:
        for bad in (None, "", "   \n"):
            with self.subTest(bad=bad):
                task = make_task(status="blocked", blocker=bad)
                errors = validator.validate_tasks_data(make_doc(tasks=[task]))
                self.assertTrue(
                    any(
                        "status 'blocked' and must include a non-empty string blocker"
                        in e
                        for e in errors
                    ),
                    errors,
                )

        bad_type = make_task(status="blocked", blocker=123)
        errors = validator.validate_tasks_data(make_doc(tasks=[bad_type]))
        self.assertTrue(
            any(".blocker must be null or a non-empty string" in e for e in errors),
            errors,
        )

    def test_pending_and_in_progress_reject_non_null_blocker(self) -> None:
        for status in ("pending", "in_progress"):
            for blocker in ("waiting on review", "  ", 42):
                with self.subTest(status=status, blocker=blocker):
                    task = make_task(status=status, blocker=blocker)
                    errors = validator.validate_tasks_data(make_doc(tasks=[task]))
                    self.assertTrue(
                        any(
                            f"status '{status}' and must have blocker: null" in e
                            for e in errors
                        ),
                        errors,
                    )

    def test_multiple_errors_reported_together(self) -> None:
        doc = copy.deepcopy(make_doc())
        doc["version"] = True
        doc["tasks"] = [
            make_task(id="T01", status="passed", evidence=[], blocker=None),
            make_task(id="T02", status="blocked", blocker=None, depends_on=["T99"]),
        ]
        errors = validator.validate_tasks_data(doc)
        self.assertEqual(len(errors), 4)


class FileAndCliTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_file_errors(self) -> None:
        missing = self.root / "missing.json"
        self.assertEqual(
            validator.validate_tasks_file(missing),
            [f"File not found: {missing}"],
        )

        directory = self.root / "folder"
        directory.mkdir()
        self.assertEqual(
            validator.validate_tasks_file(directory),
            [f"Path is not a file: {directory}"],
        )

        bad_utf8 = self.root / "bad_utf8.json"
        bad_utf8.write_bytes(b"\xff\xfe")
        errors = validator.validate_tasks_file(bad_utf8)
        self.assertEqual(len(errors), 1)
        self.assertIn("not valid UTF-8", errors[0])

        bad_json = self.root / "bad.json"
        bad_json.write_text("{not valid json", encoding="utf-8")
        errors = validator.validate_tasks_file(bad_json)
        self.assertEqual(len(errors), 1)
        self.assertIn("Invalid JSON", errors[0])

    def test_cli_exit_codes_and_diagnostics(self) -> None:
        valid_path = self.root / "tasks.json"
        valid_path.write_text(json.dumps(full_doc()), encoding="utf-8")

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = validator.main([str(valid_path)])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().strip(), f"OK: {valid_path}")
        self.assertEqual(err.getvalue(), "")

        invalid_path = self.root / "invalid.json"
        invalid_path.write_text(json.dumps(make_doc(version=2)), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = validator.main([str(invalid_path)])
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("ERROR: version must be integer 1", err.getvalue())

        out, err = io.StringIO(), io.StringIO()
        with (
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as caught,
        ):
            validator.main([])
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("usage:", err.getvalue())

    def test_cli_subprocess_execution(self) -> None:
        valid_path = self.root / "tasks.json"
        valid_path.write_text(json.dumps(make_doc()), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(PATH), str(valid_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"OK: {valid_path}", result.stdout)


if __name__ == "__main__":
    unittest.main()
