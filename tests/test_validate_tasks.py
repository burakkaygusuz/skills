"""Tests for the persistent-agent tasks.json validator."""

from __future__ import annotations

import json
import os
import re
import tempfile
import unittest
from itertools import product
from pathlib import Path
from unittest.mock import patch

from tests import load_script, run_script

PATH = (
    Path(__file__).resolve().parents[1]
    / "skills/persistent-agent/scripts/validate_tasks.py"
)
validator = load_script(PATH)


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


def task_errors(*tasks: object) -> list[str]:
    errors = validator.validate_tasks_data(make_doc(tasks=list(tasks)))
    assert isinstance(errors, list)
    return [str(error) for error in errors]


class SchemaTests(unittest.TestCase):
    def test_valid_documents(self) -> None:
        chain = [
            make_task(id=f"T{i:04d}", depends_on=[f"T{i - 1:04d}"] if i else [])
            for i in range(1500)
        ]
        diamond = [
            make_task(id="A"),
            make_task(id="B", depends_on=["A"]),
            make_task(id="C", depends_on=["A"]),
            make_task(id="D", depends_on=["B", "C"]),
        ]
        # A passed task can depend on a task that is open again.
        passed = make_task(
            id="T02", status="passed", depends_on=["T01"], evidence=["test: ok"]
        )
        for doc in (
            make_doc(),
            full_doc(),
            make_doc(tasks=[]),
            make_doc(constraints=[], setup=[], baseline=""),
            make_doc(tasks=chain),
            make_doc(tasks=diamond),
            make_doc(tasks=[make_task(), passed]),
            make_doc(tasks=[make_task(status="in_progress"), passed]),
            make_doc(
                tasks=[make_task(status="blocked", blocker="Needs approval"), passed]
            ),
        ):
            with self.subTest(tasks=str(doc["tasks"])[:200]):
                self.assertEqual(validator.validate_tasks_data(doc), [])

    def test_top_level_fields(self) -> None:
        for bad in ([], "text", 123, None, True):
            with self.subTest(root=bad):
                self.assertEqual(
                    validator.validate_tasks_data(bad),
                    ["Top-level JSON value must be an object"],
                )
        for key in ("version", "project", "goal", "tasks"):
            with self.subTest(missing=key):
                doc = make_doc()
                del doc[key]
                self.assertIn(
                    f"Missing required top-level fields: {key}",
                    validator.validate_tasks_data(doc),
                )
        blank = ("", "   \t\n", 123, None, [])
        no_list = ("not-a-list", {}, None, 123)
        cases: tuple[tuple[str, tuple[object, ...], str], ...] = (
            ("version", (True, False, 0, 2, 1.0, "1", None), " must be integer 1"),
            ("project", blank, " must be a non-empty string"),
            ("goal", blank, " must be a non-empty string"),
            ("constraints", no_list, " must be a list of strings"),
            ("constraints", (["ok", 42],), "[1] must be a string"),
            ("setup", no_list, " must be a list of strings"),
            ("setup", (["ok", 42],), "[1] must be a string"),
            ("baseline", (123, [], {}, None, True), " must be a string"),
            ("tasks", ({}, "tasks", None, 123), " must be a list of task objects"),
            ("tasks", (["bad", make_task()],), "[0] must be a JSON object"),
        )
        for field, values, message in cases:
            for bad in values:
                with self.subTest(field=field, bad=bad):
                    self.assertEqual(
                        validator.validate_tasks_data(make_doc(**{field: bad})),
                        [f"{field}{message}"],
                    )

    def test_task_fields(self) -> None:
        for key in make_task():
            with self.subTest(missing=key):
                task = make_task()
                del task[key]
                self.assertIn(
                    f"tasks[0] is missing required keys: {key}", task_errors(task)
                )
        cases: list[tuple[str, tuple[object, ...], str]] = [
            (field, ("", "   ", 123, None), " must be a non-empty string")
            for field in ("id", "outcome")
        ]
        for field in ("depends_on", "acceptance", "evidence"):
            cases += [
                (field, ("str", {}, None), " must be a list of strings"),
                (field, ([""], ["  \t"]), "[0] must be a non-empty string"),
                (field, ([99],), "[0] must be a string"),
            ]
        for field, values, message in cases:
            for bad in values:
                with self.subTest(field=field, bad=bad):
                    errors = "\n".join(task_errors(make_task(**{field: bad})))
                    self.assertIn(f".{field}{message}", errors)
        for status, evidence, blocker in (
            ("pending", [], None),
            ("in_progress", [], None),
            ("passed", ["test: ok"], None),
            ("blocked", [], "Needs approval"),
        ):
            with self.subTest(status=status):
                task = make_task(
                    acceptance=[], status=status, evidence=evidence, blocker=blocker
                )
                self.assertEqual(
                    task_errors(task),
                    ["task 'T01'.acceptance must include at least one check"],
                )

    def test_status_rules(self) -> None:
        for bad in ("done", "failed", "", 123, None, True):
            with self.subTest(status=bad):
                (error,) = task_errors(make_task(status=bad))
                self.assertIn(".status must be one of:", error)
        active = make_task(status="in_progress")
        (error,) = task_errors(active, active | {"id": "T02"})
        self.assertRegex(error, "At most one task may be 'in_progress'.*T01.*T02")

        no_evidence = (
            "task 'T01' has status 'passed' and must include at least one non-empty"
            " evidence entry"
        )
        self.assertEqual(task_errors(make_task(status="passed")), [no_evidence])
        errors = task_errors(make_task(status="passed", evidence=["   "]))
        self.assertIn(no_evidence, errors)
        self.assertIn("evidence[0] must be a non-empty string", "\n".join(errors))

        no_blocker = "status 'blocked' and must include a non-empty string blocker"
        for status, blocker, message in (
            ("blocked", None, no_blocker),
            ("blocked", "", no_blocker),
            ("blocked", "   \n", no_blocker),
            ("blocked", 123, ".blocker must be null or a non-empty string"),
            *(
                (status, blocker, f"status '{status}' and must have blocker: null")
                for status in ("pending", "in_progress")
                for blocker in ("waiting on review", "  ", 42)
            ),
        ):
            with self.subTest(status=status, blocker=blocker):
                errors = task_errors(make_task(status=status, blocker=blocker))
                self.assertIn(message, "\n".join(errors))

        # One run reports each problem.
        doc = make_doc(version=True)
        doc["tasks"] = [
            make_task(status="passed"),
            make_task(id="T02", status="blocked", depends_on=["T99"]),
        ]
        self.assertEqual(len(validator.validate_tasks_data(doc)), 4)

    def test_dependency_rules(self) -> None:
        errors = "\n".join(task_errors(make_task(), make_task()))
        self.assertRegex(errors, r"Duplicate task id 'T01'")
        self.assertRegex(errors, r"tasks\[0\].*tasks\[1\]|tasks\[1\].*tasks\[0\]")
        for status, unknown in (
            ("pending", ["T99"]),
            ("in_progress", ["T99"]),
            ("in_progress", ["T99", "T99"]),
        ):
            with self.subTest(status=status, unknown=unknown):
                self.assertEqual(
                    task_errors(make_task(status=status, depends_on=unknown)),
                    ["task 'T01'.depends_on references unknown task id 'T99'"],
                )
        active = make_task(id="T02", status="in_progress", depends_on=["T01"])
        for status, blocker in (("pending", None), ("blocked", "Needs approval")):
            dependency = make_task(status=status, blocker=blocker)
            for tasks in ([dependency, active], [active, dependency]):
                with self.subTest(status=status, first=tasks[0]["id"]):
                    self.assertEqual(
                        task_errors(*tasks),
                        [
                            (
                                "task 'T02' has status 'in_progress' but its dependency "
                                f"'T01' has status '{status}', not 'passed'"
                            )
                        ],
                    )
        # An invalid status has its own error, so the dependency adds none.
        (error,) = task_errors(make_task(status="done"), active)
        self.assertIn("task 'T01'.status must be one of:", error)

        self.assertEqual(
            task_errors(make_task(depends_on=["T01"])),
            ["Dependency graph contains a cycle: T01 -> T01"],
        )
        (error,) = task_errors(
            make_task(),
            make_task(id="T02", depends_on=["T04"]),
            make_task(id="T03", depends_on=["T02"]),
            make_task(id="T04", depends_on=["T03"]),
        )
        self.assertIn("Dependency graph contains a cycle:", error)
        for node in ("T02", "T03", "T04"):
            self.assertIn(node, error)

    def test_the_agent_text_describes_the_schema(self) -> None:
        skill = PATH.parents[1]
        reference = (skill / "references/checkpoint-format.md").read_text("utf-8")
        examples = re.findall(r"```json\n(.*?)```", reference, re.DOTALL)
        self.assertTrue(examples)
        for example in examples:
            self.assertEqual(validator.validate_tasks_data(json.loads(example)), [])

        top, task = re.findall(r"\| Field \|.*?\n\n", reference + "\n\n", re.DOTALL)
        optional = (*validator.OPTIONAL_STR_LIST_KEYS, "baseline")
        for table, expected in (
            (
                top,
                dict.fromkeys(validator.REQUIRED_TOP_LEVEL_KEYS, "Yes")
                | dict.fromkeys(optional, "No"),
            ),
            (task, dict.fromkeys(validator.REQUIRED_TASK_KEYS, "Yes")),
        ):
            rows = re.findall(r"^\| `(\w+)` +\| (Yes|No) +\|", table, re.MULTILINE)
            self.assertEqual(dict(rows), expected)

        text = (skill / "SKILL.md").read_text("utf-8")
        table = text.partition("### Task statuses")[2].partition("###")[0]
        statuses = re.findall(r"^\| `(\w+)` +\|", table, re.MULTILINE)
        self.assertEqual(sorted(statuses), sorted(validator.VALID_STATUSES))


class FileTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.target = self.root / "tasks.json"
        self.draft = self.root / "draft.json"
        self.draft.write_text(json.dumps(make_doc()))

    def test_command_reports_file_errors_and_saves_drafts(self) -> None:
        folder = self.root / "folder"
        folder.mkdir()
        bad = self.root / "bad.json"
        draft = str(self.draft)
        for content, args, status, output in (
            (b"", [str(self.root / "missing.json")], 1, "File not found: "),
            (b"", [str(folder)], 1, "Path is not a file: "),
            (b"\xff\xfe", [str(bad)], 1, "File is not valid UTF-8: "),
            (b"{not valid json", [str(bad)], 1, "Invalid JSON in "),
            (
                json.dumps(make_doc(version=2)).encode(),
                [str(bad)],
                1,
                "ERROR: version must be integer 1",
            ),
            (b"", [], 2, "usage:"),
            (b"", ["--scope-change", draft], 2, "--scope-change needs --save"),
            (b"", [draft], 0, f"OK: {draft}"),
        ):
            with self.subTest(args=args, output=output):
                bad.write_bytes(content)
                result = run_script(PATH, *args)
                self.assertEqual(result.returncode, status, result)
                shown, empty = result.stderr, result.stdout
                if not status:
                    shown, empty = empty, shown
                self.assertIn(output, shown)
                self.assertEqual(empty, "")
        with patch.object(Path, "read_text", side_effect=PermissionError("denied")):
            (error,) = validator.validate_tasks_file(self.draft)
            self.assertIn("Cannot read file", error)

        for doc in (make_doc(), make_doc(tasks=[make_task(status="in_progress")])):
            self.draft.write_text(json.dumps(doc))
            self.assertEqual(run_script(PATH, "--save", draft).returncode, 0)
            self.assertEqual(self.target.read_bytes(), self.draft.read_bytes())

    def test_rejected_drafts_keep_the_checkpoint(self) -> None:
        original = self.draft.read_bytes()
        self.target.write_bytes(original)
        for payload in (
            b"bad",
            b"{}",
            b"\xff",
            json.dumps(make_doc(goal="other")).encode(),
            b'{"goal":"other",' + original[1:],
            original.replace(b'"status":', b'"status":"passed","status":'),
            b'{"extra":NaN,' + original[1:],
            b'{"extra":Infinity,' + original[1:],
            b"[" * 2000 + b"]" * 2000,
        ):
            with self.subTest(prefix=payload[:30]):
                self.draft.write_bytes(payload)
                self.assertTrue(validator.save_tasks(self.draft, scope_change=True))
                self.assertEqual(self.target.read_bytes(), original)

        self.draft.write_text(
            json.dumps(make_doc(tasks=[make_task(status="in_progress")]))
        )
        with patch.object(Path, "replace", side_effect=OSError("failed")):
            self.assertTrue(validator.save_tasks(self.draft))
        self.assertEqual(self.target.read_bytes(), original)
        self.assertEqual(set(self.root.iterdir()), {self.draft, self.target})

        self.target.write_bytes(b"bad")
        self.assertTrue(validator.save_tasks(self.draft))
        self.assertEqual(self.target.read_bytes(), b"bad")
        self.target.unlink()
        self.target.symlink_to(self.draft)
        self.assertTrue(validator.save_tasks(self.draft))
        self.assertTrue(self.target.is_symlink())

        self.target.unlink()
        os.link(self.draft, self.target)
        for path in (self.target, self.draft):
            with self.subTest(path=path):
                content = self.draft.read_bytes()
                self.assertIn("separate regular", validator.save_tasks(path)[0])
                self.assertTrue(self.target.samefile(self.draft))
                self.assertEqual(self.target.read_bytes(), content)

    def test_scope_change_cannot_carry_a_pass_to_new_checks(self) -> None:
        task = make_task(status="passed", evidence=["CSV filter passed"])
        original = json.dumps(make_doc(tasks=[task]))
        self.target.write_text(original)
        task["acceptance"] = ["CSV excludes hidden columns"]
        self.draft.write_text(json.dumps(make_doc(tasks=[task])))
        (error,) = validator.save_tasks(self.draft, scope_change=True)
        self.assertIn("task 'T01' has new or changed checks", error)
        self.assertEqual(self.target.read_text(), original)

        # The steps in the message work.
        for status, evidence, scope_change in (
            ("pending", [], True),
            ("passed", ["Hidden columns are absent"], False),
        ):
            task |= {"status": status, "evidence": evidence}
            self.draft.write_text(json.dumps(make_doc(tasks=[task])))
            self.assertEqual(
                validator.save_tasks(self.draft, scope_change=scope_change), []
            )

    def test_no_sequence_of_saves_reuses_evidence_for_other_checks(self) -> None:
        """Follow every save from a passed task until no new state appears.

        Old evidence may stay in its task or come with a new entry. The search skips
        drafts that write evidence into a saved task without any. The validator cannot
        tell old text there from a new result. In all other drafts, no other task or
        check may ever pass.
        """
        evidence = ["Old checks passed"]
        options = [
            [None]
            + [
                make_task(id=key, acceptance=[check], status=status, evidence=proof)
                for check, status, proof in product(
                    ("old", "new"), ("pending", "passed"), ([], evidence)
                )
                if proof or status != "passed"
            ]
            for key in ("T01", "T02")
        ]
        states = [
            json.dumps(make_doc(tasks=[task for task in tasks if task]))
            for tasks in product(*options)
        ]
        passed = make_task(acceptance=["old"], status="passed", evidence=evidence)
        start = json.dumps(make_doc(tasks=[passed]))
        self.assertIn(start, states)
        reached, queue = {start}, [start]
        while queue:
            current = queue.pop()
            unproven = {
                task["id"]
                for task in json.loads(current)["tasks"]
                if not task["evidence"]
            }
            for state, scope_change in product(states, (False, True)):
                if state in reached or any(
                    task["evidence"] and task["id"] in unproven
                    for task in json.loads(state)["tasks"]
                ):
                    continue
                self.target.write_text(current)
                self.draft.write_text(state)
                if not validator.save_tasks(self.draft, scope_change=scope_change):
                    reached.add(state)
                    queue.append(state)
        for state in reached:
            for task in json.loads(state)["tasks"]:
                if task["status"] == "passed":
                    self.assertEqual(task, passed)
        # Changed checks, a new task and a removed task stay possible.
        for tasks in (
            [make_task(acceptance=["new"])],
            [passed, make_task(id="T02", acceptance=["new"])],
            [],
        ):
            self.assertIn(json.dumps(make_doc(tasks=tasks)), reached)

    def test_scope_guard_compares_by_id(self) -> None:
        for tasks in ([], [make_task(acceptance=["different"])]):
            self.target.write_text(json.dumps(make_doc()))
            self.draft.write_text(json.dumps(make_doc(tasks=tasks)))
            self.assertEqual(validator.validate_tasks_file(self.draft), [])
            (error,) = validator.save_tasks(self.draft)
            self.assertIn("ask the user to approve the change", error)
            self.assertEqual(json.loads(self.target.read_bytes()), make_doc())
            self.assertEqual(validator.save_tasks(self.draft, scope_change=True), [])
        self.target.write_text(json.dumps(make_doc()))
        self.draft.write_text(
            json.dumps(make_doc(tasks=[make_task(id="T02"), make_task()]))
        )
        self.assertEqual(validator.save_tasks(self.draft), [])


if __name__ == "__main__":
    unittest.main()
