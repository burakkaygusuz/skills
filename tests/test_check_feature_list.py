"""Property and regression tests for the feature list checker."""

import contextlib
import copy
import io
import itertools
import json
import os
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import generate, load_script, run_script

PATH = (
    Path(__file__).resolve().parents[1]
    / "skills/spec-relay/scripts/check_feature_list.py"
)
checker = load_script(PATH)

# JSON values that a careless comparison can treat as equal.
CONFUSABLE = (
    ("false", "0"),
    ("true", "1"),
    ("1", "1.0"),
    ("null", "false"),
    ('"1"', "1"),
    ("[]", "{}"),
    ("[1, 2]", "[2, 1]"),
    ("1.00000000000000001", "1.00000000000000002"),
    ('{"k": null}', "{}"),
    ('{"passes": false}', '{"passes": true}'),
)


def entry(**changes: object) -> dict[str, object]:
    return {
        "category": "functional",
        "description": "Open the page",
        "steps": ["Follow the link"],
        "passes": False,
    } | changes


def nest(rng: random.Random, value: str) -> str:
    """Put a JSON value at a random depth of an entry that is otherwise valid."""
    for _ in range(rng.randrange(4)):
        value = rng.choice(("[0, %s]", '{"k": %s}', '[{"k": %s}]')) % value
    return json.dumps([entry(extra="HERE")]).replace('"HERE"', value)


def load(text: str) -> object:
    return checker.load(text, "list")


class ComparisonProperties(unittest.TestCase):
    def test_only_flag_edits_and_equivalent_json_are_no_change(self) -> None:
        for seed, rng in generate.cases(200):
            with self.subTest(seed=seed):
                old = generate.entries(rng)
                new = [item | {"passes": rng.random() < 0.5} for item in old]
                same = json.dumps(
                    new,
                    indent=rng.choice((None, 2)),
                    sort_keys=rng.random() < 0.5,
                    ensure_ascii=rng.random() < 0.5,
                )
                errors = checker.change_errors(load(json.dumps(old)), load(same))
                self.assertEqual(errors, [])
        for seed, rng in generate.cases(50):
            for pair in CONFUSABLE:
                with self.subTest(seed=seed, pair=pair):
                    state = rng.getstate()
                    old = load(nest(rng, pair[0]))
                    rng.setstate(state)
                    new = load(nest(rng, pair[1]))
                    self.assertTrue(checker.change_errors(old, new))
                    self.assertTrue(checker.change_errors(new, old))

    def test_each_changed_entry_is_named(self) -> None:
        for seed, rng in generate.cases(200):
            with self.subTest(seed=seed):
                full = generate.entries(rng, low=2)
                picked = rng.sample(range(len(full)), rng.randint(1, len(full) - 1))
                part = [e for i, e in enumerate(full) if i not in picked]
                for kind, old, new in (("added", part, full), ("removed", full, part)):
                    self.assertEqual(
                        checker.change_errors(old, new),
                        [
                            f"{kind} entry {i}: {full[i]['description']}"
                            for i in sorted(picked)
                        ],
                    )
        for seed, rng in generate.cases(200):
            with self.subTest(seed=seed):
                old = generate.entries(rng, low=2)
                new = copy.deepcopy(old)
                index = rng.randrange(len(new))
                field = rng.choice(("category", "description", "steps", "extra"))
                new[index][field] = "changed"
                self.assertEqual(
                    checker.change_errors(old, new),
                    [f"edited entry {index}: {new[index]['description']}"],
                )
                first, second = sorted(rng.sample(range(len(old)), 2))
                new = copy.deepcopy(old)
                new[first], new[second] = new[second], new[first]
                self.assertEqual(
                    checker.change_errors(old, new),
                    [
                        f"reordered entry {i}: {new[i]['description']}"
                        for i in (first, second)
                    ],
                )
        short = [entry(description="A")]
        long = [entry(description="B"), entry(description="C")]
        self.assertCountEqual(
            checker.change_errors(short, long),
            ["edited entry 0: B", "added entry 1: C"],
        )
        self.assertCountEqual(
            checker.change_errors(long, short),
            ["edited entry 0: A", "removed entry 1: C"],
        )

    def test_ambiguous_json_and_invalid_fields_are_reported(self) -> None:
        faults = (
            ('{"a": 1, "a": 1}', "duplicate key 'a'"),
            (r'{"step": 1, "\u0073tep": 2}', "duplicate key 'step'"),
            ("NaN", "invalid constant NaN"),
            ("Infinity", "invalid constant Infinity"),
            ("-Infinity", "invalid constant -Infinity"),
            (r'"\ud83d"', "isolated UTF-16 surrogate"),
            (r'{"\ude00": 1}', "isolated UTF-16 surrogate"),
            ("[{", "is not valid JSON"),
        )
        for seed, rng in generate.cases(50):
            for fault, message in faults:
                with (
                    self.subTest(seed=seed, fault=fault),
                    self.assertRaisesRegex(ValueError, message),
                ):
                    load(nest(rng, fault))
        for seed, rng in generate.cases(200):
            with self.subTest(seed=seed):
                items = generate.entries(rng)
                self.assertEqual(checker.schema_errors(items), [])
                index = rng.randrange(len(items))
                blank = "".join(rng.choices(" \t\n\u2003", k=rng.randrange(4)))
                field, bad = rng.choice(
                    (
                        ("category", blank),
                        ("description", blank),
                        ("steps", ["Open", blank]),
                        ("steps", []),
                        ("steps", [1]),
                        ("passes", rng.choice((0, 1, None, "true"))),
                    )
                )
                items[index][field] = bad
                errors = checker.schema_errors(items)
                self.assertEqual(len(errors), 1)
                self.assertTrue(errors[0].startswith(f"entry {index}: {field} must"))
        for bad in ({}, [], ["entry"]):
            self.assertEqual(len(checker.schema_errors(bad)), 1)


class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        self.root = Path(temp.name).resolve()
        os.chdir(self.root)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        environment = patch.dict(os.environ, env, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        self.current = self.root / "feature_list.json"
        self.write(entry())

    def write(self, *entries: dict[str, object]) -> None:
        self.current.write_text(json.dumps(entries), encoding="utf-8")

    def check(self, status: int, message: str, *args: str) -> str:
        """Run the checker. Return its output after a check of the status."""
        out, err = io.StringIO(), io.StringIO()
        with (
            patch("sys.argv", ["check_feature_list.py", *args]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            try:
                result = checker.main()
            except SystemExit as stop:
                result = stop.code
        self.assertEqual(result, status, (out.getvalue(), err.getvalue()))
        used, unused = (err, out) if status == 2 else (out, err)
        self.assertIn(message, used.getvalue())
        self.assertEqual(unused.getvalue(), "")
        return out.getvalue().strip()

    def test_revision_keeps_earned_flags_and_resets_changed_entries(self) -> None:
        previous = self.root / "previous.json"
        a, b, c = (
            entry(passes=True),
            entry(description="B"),
            entry(description="C", passes=True),
        )
        self.write(a, b, c)
        previous.write_bytes(self.current.read_bytes())
        edited = c | {"steps": ["Changed"]}
        for order in itertools.permutations([a, b, edited, entry(description="D")]):
            for flags in itertools.product((True, False), repeat=4):
                self.write(
                    *(item | {"passes": flag} for item, flag in zip(order, flags))
                )
                self.check(0, "", "--validate")
                expected = tuple(item is a for item in order)
                self.check(
                    int(flags != expected),
                    "",
                    "--validate",
                    "--previous-file",
                    str(previous),
                )
        first = entry(passes=True)
        second = entry(description="Second")
        self.write(first, second)
        previous.write_bytes(self.current.read_bytes())
        args = ("--validate", "--previous-file", str(previous))
        self.write(second, first, entry(description="Added"))
        self.check(0, "", *args)
        self.write(second, entry())
        self.check(1, "keep the previous", *args, "--save")
        self.write(second, first, first)
        self.check(1, "must start as false", *args, "--save")
        self.write(entry(passes=True, steps=["Edited"]))
        self.check(1, "must start as false", *args)
        self.check(
            2, "separate file", "--validate", "--previous-file", str(self.current)
        )
        self.check(2, "needs --validate", "--previous-file", str(previous))

    def git(self, *args: str, input: str | None = None) -> str:
        return subprocess.run(
            ["git", *args], input=input, capture_output=True, text=True, check=True
        ).stdout.strip()

    def revision(self) -> str:
        """Commit the current list without a change to HEAD."""
        self.git("add", "--", str(self.current))
        author = ("-c", "user.name=Test", "-c", "user.email=test@example.invalid")
        return self.git(*author, "commit-tree", self.git("write-tree"), input="List\n")

    def plant(self, path: Path) -> Path:
        """Write a program that leaves a marker when it runs."""
        path.parent.mkdir(exist_ok=True)
        marker = self.root / "planted-program-ran"
        path.write_text(f"#!/bin/sh\n: > '{marker}'\nexit 1\n", encoding="utf-8")
        path.chmod(0o755)
        return marker

    def test_damaged_files_never_crash_the_checker(self) -> None:
        snapshot = self.root / "before.json"
        for seed, rng in generate.cases(300):
            valid = json.dumps(generate.entries(rng)).encode()
            damaged = bytearray(valid)
            for _ in range(rng.randint(1, 4)):
                start = rng.randrange(len(damaged))
                piece = rng.choice(
                    (
                        b"",
                        b"\xff",
                        b"[" * 9999,
                        b"9" * 5000,
                        b"1e9999999999999999999",
                        b'"',
                    )
                )
                damaged[start : start + rng.randrange(9)] = piece
                damaged = damaged or bytearray(b"[")
            for list_text, base_text in ((damaged, valid), (valid, damaged)):
                self.current.write_bytes(list_text)
                snapshot.write_bytes(base_text)
                with (
                    self.subTest(seed=seed),
                    patch("sys.argv", ["checker", "--base-file", str(snapshot)]),
                    contextlib.redirect_stdout(io.StringIO()),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    try:
                        status = checker.main()
                    except SystemExit as stop:
                        status = stop.code
                    self.assertIn(status, (0, 1, 2))

    def test_modes_and_input_errors_have_distinct_statuses(self) -> None:
        self.check(0, "", "--init")
        self.write(entry(passes=True))
        self.check(0, "", "--validate")
        self.check(1, "entry 0: passes must start as false", "--init")
        self.check(2, "not allowed with argument", "--validate", "--init")
        self.check(2, "--save needs --init or --validate", "--save")

        snapshot = self.root / "before.json"
        compare = ("--base-file", str(snapshot))
        self.check(2, "error: baseline:", *compare)
        for text in ('[{"a": 1, "a": 1}]', json.dumps([entry(steps=[" "])]), "[{"):
            snapshot.write_text(text)
            self.check(2, "error: baseline:", *compare)
        self.write(entry(category=" "))
        self.check(1, "entry 0: category must be a non-blank string", *compare)
        snapshot.unlink()
        self.write(entry())
        snapshot.hardlink_to(self.current)
        self.check(2, "must be a separate file", *compare)
        self.current.unlink()
        self.check(2, "error: feature_list.json:", "--validate")
        self.current.write_bytes(b"\xff")
        self.check(2, "invalid start byte", "--validate")
        example = PATH.parents[1] / "assets/feature-list.example.json"
        result = run_script(PATH, "--init", "--list", str(example))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

        with patch.object(checker, "change_errors", side_effect=RecursionError):
            self.write(entry())
            snapshot.write_bytes(self.current.read_bytes())
            self.check(2, "nested too deeply to compare", "--base-file", str(snapshot))
        with patch.object(json, "loads", side_effect=RecursionError):
            self.check(2, "is nested too deeply", "--validate")

    def test_pinned_git_revision_remains_distinct_from_head(self) -> None:
        self.git("init", "--quiet", "--template=")
        self.current = self.root / "nested folder" / self.current.name
        self.current.parent.mkdir()
        self.write(entry())
        pinned = self.revision()
        self.write(entry(description="Different HEAD"))
        replacement = self.revision()
        self.git("update-ref", "HEAD", replacement)
        self.git("replace", pinned, replacement)
        self.write(entry(passes=True))
        args = ("--list", str(self.current.relative_to(self.root)), "--base")
        self.check(0, "", *args, pinned)
        self.check(1, "edited entry 0: Open the page", *args, "HEAD")
        self.check(2, "Use --base-file PATH with a pre-edit", *args, "missing")
        self.check(2, "expected a git revision", *args, "HEAD:other.json")

    def test_saved_baseline_needs_no_commit_and_survives_garbage_collection(
        self,
    ) -> None:
        with patch.dict(os.environ, GIT_CEILING_DIRECTORIES=str(self.root.parent)):
            message = "the list is valid, but Git cannot"
            self.check(2, message, "--init", "--save")
        with patch.dict(os.environ, PATH=str(self.root / "empty")):
            self.check(2, "Git is not available")

        self.git("init", "--quiet", "--template=")
        # A repository hook must not run when the checker saves the list.
        marker = self.plant(self.root / ".git/hooks/reference-transaction")
        first = self.check(0, "", "--init", "--save")
        self.assertFalse(marker.exists())
        shutil.rmtree(self.root / ".git/hooks")
        self.git("gc", "--quiet", "--prune=now")
        self.assertEqual(self.git("status", "--short"), "?? feature_list.json")
        self.assertEqual(self.git("for-each-ref", "refs/heads", "refs/tags"), "")

        self.write(entry(passes=True))
        self.check(0, "", "--base", first)
        self.check(1, "start as false", "--init", "--save")
        self.write(entry(description="Read the title"))
        self.check(1, "edited entry 0", "--base", first)
        second = self.check(0, "", "--validate", "--save")
        self.check(0, "", "--base", second)
        self.check(1, "edited entry 0", "--base", first)
        self.assertEqual(
            self.git("for-each-ref", "--format=%(objectname)").split(),
            sorted((first, second)),
        )

    @unittest.skipIf(os.name == "nt", "The planted program is a shell script")
    def test_git_program_from_the_project_is_not_run(self) -> None:
        marker = self.plant(self.root / "bin/git")
        self.plant(self.root / "git")
        for directory in (".", "bin", str(self.root / "bin")):
            path = os.pathsep.join((directory, os.environ["PATH"]))
            with self.subTest(directory=directory), patch.dict(os.environ, PATH=path):
                self.check(2, "is not a trusted Git program")
                self.assertFalse(marker.exists())

    @unittest.skipIf(os.name == "nt", "The planted program is a shell script")
    def test_repository_config_cannot_start_a_program(self) -> None:
        self.git("init", "--quiet", "--template=")
        pinned = self.revision()
        blob = self.git("rev-parse", f"{pinned}:{self.current.name}")
        (self.root / ".git/objects" / blob[:2] / blob[2:]).unlink()
        marker = self.plant(self.root / "upload-pack")
        for key, value in {
            "core.repositoryFormatVersion": "1",
            "extensions.partialClone": "origin",
            "remote.origin.promisor": "true",
            "remote.origin.url": str(self.root),
            "remote.origin.uploadpack": str(self.root / "upload-pack"),
        }.items():
            self.git("config", key, value)
        embedded = self.root / "embedded"
        shutil.copytree(self.root / ".git", embedded)
        shutil.copy(self.current, embedded)
        self.git("config", "--file", "embedded/config", "core.worktree", str(embedded))
        for path in (self.current, embedded / self.current.name):
            with self.subTest(path=path.relative_to(self.root)):
                message = "Use --base-file PATH"
                self.check(2, message, "--list", str(path), "--base", pinned)
                self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
