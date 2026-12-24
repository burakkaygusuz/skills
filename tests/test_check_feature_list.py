"""CLI regression tests for the feature list checker."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECKER = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "spec-relay"
    / "scripts"
    / "check-feature-list.py"
)


def entry(**changes: object) -> dict[str, object]:
    return {
        "category": "functional",
        "description": "Open the page",
        "steps": ["Follow the link"],
        "passes": False,
    } | changes


class CheckFeatureListTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.current = self.root / "feature_list.json"
        self.snapshot = self.root / "before.json"
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("GIT_")
        }
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

    def check_list(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CHECKER), *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def git(self, *args: str, input: str | None = None) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=self.root,
            env=self.env,
            input=input,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.strip()

    def git_revision(self) -> str:
        self.git("add", "--", str(self.current.relative_to(self.root)))
        tree = self.git("write-tree")
        return self.git(
            "-c",
            "user.name=Feature List Test",
            "-c",
            "user.email=feature-list@example.invalid",
            "commit-tree",
            tree,
            input="Record a synthetic feature list\n",
        )

    def assert_result(
        self, result: subprocess.CompletedProcess[str], status: int, message: str = ""
    ) -> None:
        self.assertEqual(result.returncode, status, (result.stdout, result.stderr))
        if status == 0:
            self.assertEqual((result.stdout, result.stderr), ("", ""))
        elif status == 1:
            self.assertIn(message, result.stdout)
            self.assertEqual(result.stderr, "")
        else:
            self.assertEqual(result.stdout, "")
            self.assertIn(message, result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_init_requires_all_flags_false_while_validate_allows_true(self) -> None:
        self.current.write_text(json.dumps([entry()]), encoding="utf-8")
        self.assert_result(self.check_list("--init"), 0)
        self.current.write_text(json.dumps([entry(passes=True)]), encoding="utf-8")
        self.assert_result(self.check_list("--validate"), 0)
        self.assert_result(
            self.check_list("--init"), 1, "entry 0: passes must start as false"
        )

    def test_schema_rejects_blank_required_strings_and_other_invalid_entries(
        self,
    ) -> None:
        cases = [
            ({}, "must be an array"),
            ([], "must contain at least one entry"),
            (["entry"], "not an object"),
            ([entry(category="")], "category must be a non-blank string"),
            (
                [entry(description=" \t\u2003")],
                "description must be a non-blank string",
            ),
            ([entry(steps=["Follow the link", "\n "])], "non-blank strings"),
            ([entry(steps=[])], "steps must be a non-empty array"),
            ([entry(steps=[1])], "steps must be a non-empty array"),
            ([entry(passes=0)], "passes must be true or false"),
        ]
        for contents, message in cases:
            with self.subTest(contents=contents):
                self.current.write_text(json.dumps(contents), encoding="utf-8")
                self.assert_result(self.check_list("--validate"), 1, message)

    def test_invalid_json_is_an_input_error_in_each_mode(self) -> None:
        valid = json.dumps([entry(extra=None)])
        cases = [
            ("[{", "is not valid JSON"),
            (
                valid.replace('"passes": false', '"passes": true, "passes": false'),
                "duplicate key 'passes'",
            ),
            (
                valid.replace("null", r'[{"step": 1,"\u0073tep": 1}]'),
                "duplicate key 'step'",
            ),
            (
                valid.replace(
                    '"category": "functional"', '"category": "x", "category": "x"'
                ),
                "duplicate key 'category'",
            ),
            (valid.replace("null", "NaN"), "invalid constant NaN"),
            (valid.replace("null", "Infinity"), "invalid constant Infinity"),
            (valid.replace("null", "-Infinity"), "invalid constant -Infinity"),
        ]
        for contents, message in cases:
            with self.subTest(contents=contents):
                self.current.write_text(contents, encoding="utf-8")
                self.assert_result(self.check_list("--validate"), 2, message)
        self.current.write_text(cases[1][0], encoding="utf-8")
        for args in (
            ("--init",),
            ("--base", "HEAD"),
            ("--base-file", str(self.snapshot)),
        ):
            with self.subTest(args=args):
                self.assert_result(self.check_list(*args), 2, "duplicate key 'passes'")

    def test_missing_invalid_utf8_and_conflicting_arguments_are_input_errors(
        self,
    ) -> None:
        self.assert_result(
            self.check_list("--validate"), 2, "error: feature_list.json:"
        )
        self.current.write_bytes(b"\xff")
        self.assert_result(self.check_list("--validate"), 2, "invalid start byte")
        self.assert_result(
            self.check_list("--validate", "--init"), 2, "not allowed with argument"
        )

    def test_isolated_surrogates_are_input_errors_but_valid_pairs_compare(self) -> None:
        entries = [entry(description="Open the page \U0001f600")]
        baseline = json.dumps(entries)
        self.snapshot.write_text(baseline, encoding="utf-8")
        args = ("--base-file", str(self.snapshot))
        self.current.write_text(
            json.dumps(entries, ensure_ascii=False), encoding="utf-8"
        )
        self.assert_result(self.check_list(*args), 0)
        invalid_value = baseline.replace(r"\ud83d\ude00", r"\ud83d")
        invalid_key = baseline.replace('"category"', r'"\ude00"')
        for contents in (invalid_value, invalid_key):
            with self.subTest(contents=contents):
                self.current.write_text(contents, encoding="utf-8")
                self.assert_result(
                    self.check_list("--validate"), 2, "isolated UTF-16 surrogate"
                )
                self.assert_result(
                    self.check_list(*args), 2, "isolated UTF-16 surrogate"
                )
        self.current.write_text(baseline, encoding="utf-8")
        self.snapshot.write_text(invalid_key, encoding="utf-8")
        result = self.check_list(*args)
        self.assert_result(result, 2, "isolated UTF-16 surrogate")
        self.assertIn("error: baseline:", result.stderr)

    def test_snapshot_allows_flag_edits_and_equivalent_json(self) -> None:
        old = [entry(extra=[{"passes": False, "value": 1.5}]), entry(passes=True)]
        new = [old[0] | {"passes": True}, old[1] | {"passes": False}]
        self.snapshot.write_text(json.dumps(old), encoding="utf-8")
        self.current.write_text(
            json.dumps(new, indent=2, sort_keys=True).replace("1.5", "15e-1"),
            encoding="utf-8",
        )
        self.assert_result(self.check_list("--base-file", str(self.snapshot)), 0)

    def test_snapshot_cannot_be_missing_or_alias_the_list(self) -> None:
        self.current.write_text(json.dumps([entry()]), encoding="utf-8")
        self.assert_result(
            self.check_list("--base-file", str(self.snapshot)), 2, "error: baseline:"
        )
        self.snapshot.hardlink_to(self.current)
        self.assert_result(
            self.check_list("--base-file", str(self.snapshot)),
            2,
            "must be a separate file",
        )

    def test_current_schema_violation_and_invalid_snapshot_have_distinct_statuses(
        self,
    ) -> None:
        self.current.write_text(json.dumps([entry(category=" ")]), encoding="utf-8")
        self.assert_result(
            self.check_list("--base-file", str(self.snapshot)),
            1,
            "entry 0: category must be a non-blank string",
        )
        self.current.write_text(json.dumps([entry()]), encoding="utf-8")
        for contents, message in (
            (json.dumps([entry(steps=[" "])]), "baseline: entry 0: steps"),
            (
                '[{"extra": {"passes": true, "passes": false}}]',
                "duplicate key 'passes'",
            ),
            ("[{", "is not valid JSON"),
        ):
            with self.subTest(contents=contents):
                self.snapshot.write_text(contents, encoding="utf-8")
                result = self.check_list("--base-file", str(self.snapshot))
                self.assert_result(result, 2, message)
                self.assertIn("error: baseline:", result.stderr)

    def test_snapshot_reports_add_remove_reorder_and_required_field_edits(self) -> None:
        original = entry()
        other = entry(description="Read the title")
        cases = [
            ([original], [other, original], "added entry 0: Read the title"),
            ([other, original], [original], "removed entry 0: Read the title"),
            ([original, other], [other, original], "reordered entry 0: Read the title"),
            ([original], [other], "edited entry 0: Read the title"),
            (
                [original],
                [entry(steps=["Read the title"])],
                "edited entry 0: Open the page",
            ),
            ([original], [entry(category="visual")], "edited entry 0: Open the page"),
        ]
        for old, new, message in cases:
            with self.subTest(message=message, new=new):
                self.snapshot.write_text(json.dumps(old), encoding="utf-8")
                self.current.write_text(json.dumps(new), encoding="utf-8")
                self.assert_result(
                    self.check_list("--base-file", str(self.snapshot)), 1, message
                )

    def test_snapshot_protects_nested_values_and_unknown_keys(self) -> None:
        cases = [
            ({"extra": [{"passes": False}]}, {"extra": [{"passes": True}]}),
            ({"extra": [{"count": False}]}, {"extra": [{"count": 0}]}),
            ({"extra": [1]}, {"extra": [1.0]}),
            ({"extra": [1, 2]}, {"extra": [2, 1]}),
            ({"extra": {"known": None}}, {"extra": {"known": None, "new": None}}),
            ({"extra": {"known": None}}, {"extra": {}}),
            ({"extra": None}, {}),
            ({}, {"extra": None}),
        ]
        for old, new in cases:
            with self.subTest(old=old, new=new):
                self.snapshot.write_text(json.dumps([entry(**old)]), encoding="utf-8")
                self.current.write_text(json.dumps([entry(**new)]), encoding="utf-8")
                self.assert_result(
                    self.check_list("--base-file", str(self.snapshot)),
                    1,
                    "edited entry 0",
                )

    def test_snapshot_detects_decimal_edits_beyond_float_precision(self) -> None:
        contents = json.dumps([entry(extra=1.0)])
        self.snapshot.write_text(
            contents.replace("1.0", "1.00000000000000001"), encoding="utf-8"
        )
        self.current.write_text(
            contents.replace("1.0", "1.00000000000000002"), encoding="utf-8"
        )
        self.assert_result(
            self.check_list("--base-file", str(self.snapshot)), 1, "edited entry 0"
        )

    def test_pinned_git_revision_remains_distinct_from_head(self) -> None:
        self.git("init", "--quiet", "--template=")
        self.current = self.root / "nested folder" / self.current.name
        self.current.parent.mkdir()
        self.current.write_text(json.dumps([entry()]), encoding="utf-8")
        pinned = self.git_revision()
        self.current.write_text(
            json.dumps([entry(description="Different HEAD")]), encoding="utf-8"
        )
        replacement = self.git_revision()
        self.git("update-ref", "HEAD", replacement)
        self.git("replace", pinned, replacement)
        self.current.write_text(json.dumps([entry(passes=True)]), encoding="utf-8")
        args = ("--list", str(self.current.relative_to(self.root)))
        self.assert_result(self.check_list(*args, "--base", pinned), 0)
        self.assert_result(self.check_list(*args), 1, "edited entry 0: Open the page")
        self.assert_result(
            self.check_list(*args, "--base", "missing-revision"),
            2,
            "Use --base-file PATH with a pre-edit snapshot.",
        )
        self.assert_result(
            self.check_list(*args, "--base", "HEAD:other.json"),
            2,
            "expected a git revision",
        )

    def test_saved_baseline_needs_no_commit_and_survives_garbage_collection(
        self,
    ) -> None:
        self.git("init", "--quiet", "--template=")
        self.current.write_text(json.dumps([entry()]), encoding="utf-8")
        first = self.save("--init")
        self.git("gc", "--quiet", "--prune=now")
        self.assertEqual(self.git("status", "--short"), "?? feature_list.json")
        self.assertEqual(self.git("for-each-ref", "refs/heads", "refs/tags"), "")

        self.current.write_text(json.dumps([entry(passes=True)]), encoding="utf-8")
        self.assert_result(self.check_list("--base", first), 0)
        changed = [entry(description="Read the title")]
        self.current.write_text(json.dumps(changed), encoding="utf-8")
        self.assert_result(self.check_list("--base", first), 1, "edited entry 0")

        second = self.save("--validate")
        self.assertNotEqual(first, second)
        self.assert_result(self.check_list("--base", second), 0)
        self.assert_result(self.check_list("--base", first), 1, "edited entry 0")

    def save(self, mode: str) -> str:
        result = self.check_list(mode, "--save")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return result.stdout.strip()

    def test_save_rejects_invalid_lists_and_comparisons(self) -> None:
        self.git("init", "--quiet", "--template=")
        self.current.write_text(json.dumps([entry(passes=True)]), encoding="utf-8")
        self.assert_result(self.check_list("--init", "--save"), 1, "start as false")
        self.assertEqual(self.git("for-each-ref"), "")
        self.assert_result(
            self.check_list("--save"), 2, "--save needs --init or --validate"
        )

    def test_save_without_a_repository_is_an_input_error(self) -> None:
        self.env["GIT_CEILING_DIRECTORIES"] = str(self.root.resolve().parent)
        self.current.write_text(json.dumps([entry()]), encoding="utf-8")
        self.assert_result(
            self.check_list("--init", "--save"), 2, "the list is valid, but Git cannot"
        )

    @unittest.skipIf(os.name == "nt", "The planted program is a shell script")
    def test_save_does_not_run_repository_hooks(self) -> None:
        self.git("init", "--quiet", "--template=")
        self.current.write_text(json.dumps([entry()]), encoding="utf-8")
        marker = self.plant(self.root / ".git" / "hooks" / "reference-transaction")
        self.save("--init")
        self.assertFalse(marker.exists())

    def test_invalid_json_at_pinned_git_revision_is_a_baseline_input_error(
        self,
    ) -> None:
        self.git("init", "--quiet", "--template=")
        contents = json.dumps([entry(extra=None)])
        self.current.write_text(
            contents.replace("null", '{"x": 1, "x": 2}'), encoding="utf-8"
        )
        pinned = self.git_revision()
        self.current.write_text(json.dumps([entry()]), encoding="utf-8")
        result = self.check_list("--base", pinned)
        self.assert_result(result, 2, "duplicate key 'x'")
        self.assertIn("error: baseline:", result.stderr)

    def plant(self, path: Path) -> Path:
        """Write a program that leaves a marker when it runs."""
        path.parent.mkdir(exist_ok=True)
        marker = self.root / "planted-program-ran"
        path.write_text(f"#!/bin/sh\n: > '{marker}'\nexit 1\n", encoding="utf-8")
        path.chmod(0o755)
        return marker

    @unittest.skipIf(os.name == "nt", "The planted program is a shell script")
    def test_git_program_from_the_project_is_not_run(self) -> None:
        self.current.write_text(json.dumps([entry()]), encoding="utf-8")
        path = self.env["PATH"]
        marker = self.plant(self.root / "bin" / "git")
        self.plant(self.root / "git")
        for directory in (".", "bin", str(self.root / "bin")):
            with self.subTest(directory=directory):
                self.env["PATH"] = os.pathsep.join((directory, path))
                result = self.check_list()
                self.assertFalse(marker.exists())
                self.assert_result(result, 2, "is not a trusted Git program")

    def test_missing_git_program_is_an_input_error(self) -> None:
        self.current.write_text(json.dumps([entry()]), encoding="utf-8")
        self.env["PATH"] = str(self.root / "empty")
        self.assert_result(self.check_list(), 2, "Git is not available")

    @unittest.skipIf(os.name == "nt", "The planted program is a shell script")
    def test_repository_config_cannot_start_a_program(self) -> None:
        self.git("init", "--quiet", "--template=")
        self.current.write_text(json.dumps([entry()]), encoding="utf-8")
        pinned = self.git_revision()
        blob = self.git("rev-parse", f"{pinned}:{self.current.name}")
        (self.root / ".git" / "objects" / blob[:2] / blob[2:]).unlink()
        program = self.root / "upload-pack"
        marker = self.plant(program)
        for key, value in {
            "core.repositoryFormatVersion": "1",
            "extensions.partialClone": "origin",
            "remote.origin.promisor": "true",
            "remote.origin.url": str(self.root),
            "remote.origin.uploadpack": str(program),
        }.items():
            self.git("config", key, value)
        embedded = self.root / "embedded"
        shutil.copytree(self.root / ".git", embedded)
        shutil.copy(self.current, embedded)
        self.git("config", "--file", "embedded/config", "core.worktree", str(embedded))
        for path in (self.current, embedded / self.current.name):
            with self.subTest(path=path.relative_to(self.root)):
                marker.unlink(missing_ok=True)
                result = self.check_list("--list", str(path), "--base", pinned)
                self.assertFalse(marker.exists())
                self.assert_result(result, 2, "Use --base-file PATH")


if __name__ == "__main__":
    unittest.main()
