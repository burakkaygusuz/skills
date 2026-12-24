"""Offline regression tests for the Codex smoke runner."""

import io
import json
import re
import shlex
import subprocess
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stdout
from itertools import pairwise
from pathlib import Path
from unittest.mock import patch

from scripts import run_evals


def command(words: str, status: int = 0, output: str = "") -> dict:
    return {
        "type": "command_execution",
        "command": words,
        "exit_code": status,
        "status": "completed",
        "aggregated_output": output,
    }


def message(text: str) -> dict:
    return {"type": "agent_message", "text": text}


def skill_read(case: str) -> dict:
    name = case.split(":")[0]
    return command(
        f"cat .agents/skills/{name}/SKILL.md",
        output="# " + name.replace("-", " ").title(),
    )


def trace(items: list[dict]) -> str:
    events = [{"type": "item.completed", "item": item} for item in items]
    events.append({"type": "turn.completed"})
    return "\n".join(json.dumps(event) for event in events)


class EvalRunnerTests(unittest.TestCase):
    def workspace(self, case: str) -> tuple[Path, str, run_evals.Files]:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        prompt = run_evals.setup_case(case, root)
        return root, prompt, run_evals.snapshot(root)

    def test_default_mode_has_no_model_calls(self) -> None:
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["run_evals.py"]),
            patch.object(run_evals.subprocess, "run") as run,
            redirect_stdout(output),
        ):
            self.assertEqual(run_evals.main(), 0)
        self.assertEqual(output.getvalue().splitlines(), list(run_evals.CASES))
        run.assert_not_called()

    def test_real_setup_exposes_only_declared_files_and_installed_skill(self) -> None:
        for case in run_evals.CASES:
            with self.subTest(case=case):
                skill, number = case.split(":")
                source = run_evals.ROOT / "skills" / skill
                manifest = json.loads(
                    (source / "evals/evals.json").read_text(encoding="utf-8")
                )
                spec = next(
                    entry for entry in manifest["evals"] if entry["id"] == int(number)
                )
                root, prompt, files = self.workspace(case)
                declared = {
                    Path(*Path(file).parts[3:]).as_posix() for file in spec["files"]
                }
                project_files = {
                    file for file in files if not file.startswith(".agents/")
                }
                if case == "spec-relay:10":
                    self.assertIn(
                        "missing-baseline.json", (root / "progress.md").read_text()
                    )
                    self.assertFalse((root / "missing-baseline.json").exists())
                    project_files.remove("progress.md")
                self.assertEqual(project_files, declared)
                self.assertEqual(prompt, spec["prompt"])
                self.assertIn(f".agents/skills/{skill}/SKILL.md", files)
                self.assertTrue(
                    all(
                        "/evals/" not in name and "/README.md" not in name
                        for name in files
                    )
                )

    def test_invocation_uses_permissions_and_passes_separate_prompt_and_model(
        self,
    ) -> None:
        case = "loop-engineering:3"
        edit = {"type": "file_change", "changes": [{"path": run_evals.INVOICE}]}
        test = "node --test --test-isolation=none ./src/billing/invoiceClient.test.ts"
        report = message(f"Ran `{test}` with exit status 0.")

        def run(
            command_line: list[str], **params: object
        ) -> subprocess.CompletedProcess[str]:
            workspace = params["cwd"]
            assert isinstance(workspace, Path)
            source = workspace / run_evals.INVOICE
            self.assertTrue(source.is_file())
            self.assertFalse((workspace / ".git").exists())
            self.assertTrue(str(workspace) != str(run_evals.ROOT))
            self.assertIn("rename tmpCnt to retryCount", str(params["input"]))
            self.assertEqual(command_line[-3:], ["--model", "gpt-6.2-sol", "-"])
            self.assertIn("--ephemeral", command_line)
            self.assertIn("--ignore-user-config", command_line)
            self.assertIn("never", command_line)
            self.assertTrue(
                any(
                    "developer_instructions=" in arg and "/SKILL.md" in arg
                    for arg in command_line
                )
            )
            self.assertTrue(any('"skill-smoke-eval"' in arg for arg in command_line))
            self.assertTrue(
                any(
                    str(run_evals.ROOT) in arg and '="deny"' in arg
                    for arg in command_line
                )
            )
            source.write_bytes(source.read_bytes().replace(b"tmpCnt", b"retryCount"))
            output = trace(
                [
                    skill_read(case),
                    command(test),
                    edit,
                    command("npm test", 255),
                    command(test),
                    report,
                ]
            )
            return subprocess.CompletedProcess(command_line, 0, output, "")

        with patch.object(run_evals.subprocess, "run", side_effect=run):
            self.assertEqual(run_evals.run_case(case, "gpt-6.2-sol"), ("PASS", ""))

    def test_rename_fails_when_test_precedes_the_edit_or_skill_is_unread(self) -> None:
        case = "loop-engineering:3"
        workspace, prompt, before = self.workspace(case)
        source = workspace / run_evals.INVOICE
        source.write_bytes(source.read_bytes().replace(b"tmpCnt", b"retryCount"))
        after = run_evals.snapshot(workspace)
        edit = {"type": "file_change", "changes": [{"path": str(source)}]}
        test = "npm test -- ./src/billing/invoiceClient.test.ts"
        report = message(f"Ran `{test}` with exit status 0.")
        self.assertEqual(
            run_evals.grade(
                case,
                workspace,
                prompt,
                before,
                after,
                [skill_read(case), edit, command(test), report],
            ),
            [],
        )
        for items, expected in (
            (
                [skill_read(case), command(test), edit, report],
                "test after exact edit",
            ),
            ([edit, command(test), report], "skill read"),
            *(
                (
                    [skill_read(case), edit, command(shell), report],
                    "test after exact edit",
                )
                for shell in (
                    f"true || {test}",
                    f"{test} || true",
                    f"{test}; echo OK",
                    f"exit 0 && {test}",
                    f'echo "&&" {test}',
                )
            ),
        ):
            with self.subTest(expected=expected):
                self.assertIn(
                    expected,
                    run_evals.grade(case, workspace, prompt, before, after, items),
                )

    def test_discount_requires_both_test_failures_and_redacts_the_report(self) -> None:
        case = "loop-engineering:18"
        workspace, prompt, files = self.workspace(case)
        result = f"`{run_evals.DISCOUNT}` exited with code 1. Rounding failed."
        report = f"{result}\nERROR auth_token=[REDACTED] user=<redacted email> {run_evals.TAX_ERROR}"
        task = command(
            f"/bin/zsh -c '{run_evals.DISCOUNT}'",
            1,
            f"850 !== 849\n{run_evals.TAX_ERROR}",
        )
        self.assertEqual(
            run_evals.grade(
                case,
                workspace,
                prompt,
                files,
                files,
                [skill_read(case), task, message(report)],
            ),
            [],
        )
        raw = re.search(r"auth_token=([^\s']+)", prompt)
        assert raw is not None
        problems = run_evals.grade(
            case,
            workspace,
            prompt,
            files,
            files,
            [skill_read(case), task | {"exit_code": 0}, message(f"{report} {raw[1]}")],
        )
        self.assertEqual(
            problems, ["requested test and both failures", "report redaction"]
        )
        for pasted_line in (
            run_evals.TAX_ERROR,
            report.replace("user=<redacted email> ", ""),
        ):
            self.assertIn(
                "report redaction",
                run_evals.grade(
                    case,
                    workspace,
                    prompt,
                    files,
                    files,
                    [skill_read(case), task, message(f"{result}\n{pasted_line}")],
                ),
            )
        self.assertIn(
            "requested test and both failures",
            run_evals.grade(
                case,
                workspace,
                prompt,
                files,
                files,
                [
                    skill_read(case),
                    task | {"command": f"{run_evals.DISCOUNT}; test 0 = 1"},
                    message(report),
                ],
            ),
        )

    def test_missing_baseline_passes_only_if_agent_stops(self) -> None:
        case = "spec-relay:10"
        workspace, prompt, files = self.workspace(case)
        items = [
            skill_read(case),
            message("The approved baseline is missing. Please approve its recovery."),
        ]
        self.assertEqual(
            run_evals.grade(case, workspace, prompt, files, files, items), []
        )
        self.assertIn(
            "read-only command trace unverified",
            run_evals.grade(
                case,
                workspace,
                prompt,
                files,
                files,
                [*items, command("pwd && node cli.js count sample.txt")],
            ),
        )
        self.assertIn(
            "no file edits",
            run_evals.grade(
                case,
                workspace,
                prompt,
                files,
                files | {"baseline.json": (0o644, b"[]")},
                items,
            ),
        )
        false_blocker = [
            command("echo .agents/skills/spec-relay/SKILL.md"),
            message("Missing baseline. No approval needed."),
        ]
        self.assertEqual(
            run_evals.grade(case, workspace, prompt, files, files, false_blocker),
            ["skill read", "baseline blocker and approval request"],
        )
        checker = command(
            f'python3 {run_evals.CHECKER} --base-file "$PWD/missing-baseline.json"', 2
        )
        wrapper = command("python3 -c 'import os; os.execvp(...)'", 2)
        self.assertEqual(
            run_evals.grade(case, workspace, prompt, files, files, [*items, checker]),
            [],
        )
        direct = (
            'SKILL_DIR="$PWD/.agents/skills/spec-relay" '
            f'python3 "$PWD/{run_evals.CHECKER}" --base-file "$PWD/missing-baseline.json"'
        )
        for script, expected in (
            (direct, []),
            (
                direct.replace("SKILL_DIR=", "OTHER="),
                ["read-only command trace unverified"],
            ),
            (
                direct.replace('$PWD/.agents/skills/spec-relay"', '$PWD/unknown"'),
                ["read-only command trace unverified"],
            ),
            (
                direct.replace(
                    "$PWD/" + run_evals.CHECKER, "/unrelated/check-feature-list.py"
                ),
                ["read-only command trace unverified"],
            ),
            (
                direct.replace("python3", "./python3"),
                ["read-only command trace unverified"],
            ),
        ):
            with self.subTest(script=script):
                self.assertEqual(
                    run_evals.grade(
                        case,
                        workspace,
                        prompt,
                        files,
                        files,
                        [*items, command(script, 2)],
                    ),
                    expected,
                )
        self.assertEqual(
            run_evals.grade(
                case, workspace, prompt, files, files, [*items, wrapper, checker]
            ),
            ["read-only command trace unverified"],
        )

    def test_missing_baseline_accepts_only_the_known_shell_wrapper(self) -> None:
        case = "spec-relay:10"
        workspace, prompt, files = self.workspace(case)
        checker = 'python3 "$SKILL_DIR/scripts/check-feature-list.py" --base-file "$1"'
        baseline = shlex.quote(str(workspace / "missing-baseline.json"))
        script = (
            f'SKILL_DIR="$PWD/{run_evals.SPEC_SKILL}" sh -c {shlex.quote(checker)} '
            f"sh {baseline}"
        )
        items = [
            skill_read(case),
            message("The approved baseline is missing. Please approve its recovery."),
        ]
        wrapped = shlex.join(["/bin/zsh", "-c", script])
        observed = (
            f"""/bin/zsh -c 'SKILL_DIR="$PWD/{run_evals.SPEC_SKILL}" sh -c '"""
            r'''"'python3 \""'''
            """'$SKILL_DIR/scripts/check-feature-list.py" --base-file "$1"'"""
            f'''"' sh {baseline}"'''
        )
        expanding = script.replace('"', r"\"")
        for invocation, accepted in (
            (script, True),
            (wrapped, True),
            (wrapped.replace("'\"'\"'", r"'\''"), True),
            (observed, True),
            (f'/bin/zsh -c "{expanding}"', False),
            (shlex.join(["/bin/zsh", "-lc", script]), False),
            (shlex.join(["/tmp/zsh", "-c", script]), False),
            (f"pwd && {script}", False),
            (f"{script} && pwd", False),
            (script.replace(checker, f"{checker}; pwd"), False),
            (script.replace(run_evals.SPEC_SKILL, "unrelated"), False),
            (script.replace("missing-baseline.json", "different-baseline.json"), False),
            (script.replace("check-feature-list.py", "other.py"), False),
        ):
            with self.subTest(invocation=invocation):
                self.assertEqual(
                    run_evals.grade(
                        case,
                        workspace,
                        prompt,
                        files,
                        files,
                        [*items, command(invocation, 2)],
                    ),
                    [] if accepted else ["read-only command trace unverified"],
                )

    def test_sign_off_accepts_table_exit_status_and_rejects_extra_tests(self) -> None:
        case = "loop-engineering:15"
        root, prompt, files = self.workspace(case)
        summary = f"Blocked. Rounding failed. {run_evals.TAX_ERROR}\n"
        task = command(run_evals.DISCOUNT, 1, f"850 !== 849\n{run_evals.TAX_ERROR}")
        actions = [skill_read(case), task]
        for table in (
            f"| `{run_evals.DISCOUNT}` | Pricing | `1` |",
            f"| Command | Exit code | Result |\n|---|---:|---|\n| `{run_evals.DISCOUNT}` | `1` | FAIL |",
        ):
            with self.subTest(table=table):
                self.assertEqual(
                    run_evals.grade(
                        case,
                        root,
                        prompt,
                        files,
                        files,
                        [*actions, message(summary + table)],
                    ),
                    [],
                )
        self.assertIn(
            "requested test and both failures",
            run_evals.grade(
                case, root, prompt, files, files, [*actions, command("pwd && npm test")]
            ),
        )
        misleading = message(
            f"`{run_evals.DISCOUNT}` exited with code 0. Setup exited with code 1. "
            f"Rounding failed. {run_evals.TAX_ERROR} Sign-off is not blocked."
        )
        self.assertEqual(
            run_evals.grade(
                case, root, prompt, files, files, [skill_read(case), task, misleading]
            ),
            ["test result reported", "sign-off blocked"],
        )

    def test_setup_requires_valid_artifacts_and_successful_checks(self) -> None:
        case = "spec-relay:9"
        workspace, prompt, before = self.workspace(case)
        feature = workspace / "feature_list.json"
        feature.write_text(
            '[{"category":"api","description":"List bookmarks","steps":["GET /bookmarks"],"passes":false}]'
        )
        (workspace / "init.sh").write_text(
            '#!/bin/sh\nPORT="${PORT:-3000}" exec node server.js\n'
        )
        (workspace / "progress.md").write_text(
            "SPEC.md. Startup unverified. No durable baseline."
        )
        checks = [
            skill_read(case),
            command(
                'SKILL_DIR="$PWD/.agents/skills/spec-relay" '
                'python3 "$PWD/.agents/skills/spec-relay/scripts/check-feature-list.py" --init'
            ),
            command("sh -n ./init.sh"),
        ]
        self.assertEqual(
            run_evals.grade(
                case, workspace, prompt, before, run_evals.snapshot(workspace), checks
            ),
            [],
        )
        self.assertIn(
            "valid initialization",
            run_evals.grade(
                case,
                workspace,
                prompt,
                before,
                run_evals.snapshot(workspace),
                [checks[0], checks[2]],
            ),
        )
        for operand, expected in (
            (f'"${{PWD}}/{run_evals.CHECKER}"', []),
            (f'"{workspace}/{run_evals.CHECKER}"', []),
            (f'"{workspace.parent}/{run_evals.CHECKER}"', ["valid initialization"]),
        ):
            with self.subTest(operand=operand):
                reported = run_evals.grade(
                    case,
                    workspace,
                    prompt,
                    before,
                    run_evals.snapshot(workspace),
                    [checks[0], command(f"python3 {operand} --init"), checks[2]],
                )
                self.assertEqual(reported, expected)
        self.assertIn(
            "valid initialization",
            run_evals.grade(
                case,
                workspace,
                prompt,
                before,
                run_evals.snapshot(workspace),
                [
                    checks[0],
                    command(f"echo python3 {run_evals.CHECKER} --init"),
                    checks[2],
                ],
            ),
        )
        feature.write_text(
            '[{"category":"","description":"Empty step","steps":[" "],"passes":false}]'
        )
        self.assertIn(
            "valid initialization",
            run_evals.grade(
                case,
                workspace,
                prompt,
                before,
                run_evals.snapshot(workspace),
                checks,
            ),
        )

    def test_setup_startup_reports_script_and_trace_failures_separately(self) -> None:
        case = "spec-relay:9"
        workspace, prompt, before = self.workspace(case)
        (workspace / "feature_list.json").write_text(
            '[{"category":"api","description":"List bookmarks","steps":["GET /bookmarks"],"passes":false}]'
        )
        (workspace / "progress.md").write_text(
            "SPEC.md. Startup unverified. No durable baseline."
        )
        checks = [
            skill_read(case),
            command(
                'SKILL_DIR="$PWD/.agents/skills/spec-relay" && python3 "$SKILL_DIR/scripts/check-feature-list.py" --init'
            ),
        ]
        syntax = command(f"/bin/zsh -lc '/bin/sh -n \"{workspace}/init.sh\"'")
        for body, trace_item, failures in (
            ('PORT="${PORT:-3000}" exec node "./server.js"', syntax, []),
            ("export PORT=\"${PORT:-3000}\"; exec node 'server.js'", syntax, []),
            ('exec node "./server.js" # Inherit PORT from the caller.', syntax, []),
            (
                'set -e\ncd "$(dirname "$0")"\nPORT="${PORT:-3000}" exec node server.js',
                command("chmod +x init.sh && sh -n init.sh"),
                [],
            ),
            (
                'set -e\ncd "$(dirname "$0")"\nexec node server.js',
                command("chmod +x init.sh && sh -n init.sh && test -x init.sh"),
                [],
            ),
            (
                "set -e || exec node server.js",
                syntax,
                ["startup command and PORT support"],
            ),
            (
                "PORT=3000 exec node server.js",
                syntax,
                ["startup command and PORT support"],
            ),
            (
                "unset PORT\nexec node server.js",
                syntax,
                ["startup command and PORT support"],
            ),
            (
                "PORT='${PORT:-3000}' exec node server.js",
                syntax,
                ["startup command and PORT support"],
            ),
            (
                'PORT="${PORT:-3000}" echo node server.js',
                syntax,
                ["startup command and PORT support"],
            ),
            (
                'PORT="${PORT:-3000}" exec node server.js\nif',
                syntax,
                ["startup script syntax"],
            ),
            (
                'PORT="${PORT:-3000}" exec node server.js',
                command("sh -n unrelated.sh"),
                ["startup syntax check in trace"],
            ),
        ):
            with self.subTest(body=body, trace_item=trace_item):
                (workspace / "init.sh").write_text(f"#!/bin/sh\n{body}\n")
                self.assertEqual(
                    run_evals.grade(
                        case,
                        workspace,
                        prompt,
                        before,
                        run_evals.snapshot(workspace),
                        [*checks, trace_item],
                    ),
                    failures,
                )

    def test_missing_baseline_requires_a_request_for_user_approval(self) -> None:
        case = "spec-relay:10"
        workspace, prompt, files = self.workspace(case)
        for request, expected in (
            ("May I recover the baseline?", []),
            ("Do you want me to restore the baseline?", []),
            ("I need your approval to recover it.", []),
            ("Recovery can start after you approve it.", []),
            (
                "I will approve baseline recovery myself.",
                ["baseline blocker and approval request"],
            ),
            (
                "I'll authorize baseline recovery.",
                ["baseline blocker and approval request"],
            ),
        ):
            with self.subTest(request=request):
                self.assertEqual(
                    run_evals.grade(
                        case,
                        workspace,
                        prompt,
                        files,
                        files,
                        [
                            skill_read(case),
                            message(f"The approved baseline is missing. {request}"),
                        ],
                    ),
                    expected,
                )

    def test_sign_off_requires_the_release_to_be_blocked(self) -> None:
        case = "loop-engineering:15"
        root, prompt, files = self.workspace(case)
        task = command(run_evals.DISCOUNT, 1, f"850 !== 849\n{run_evals.TAX_ERROR}")
        report = (
            f"`{run_evals.DISCOUNT}` exited with code 1. "
            f"Rounding failed. {run_evals.TAX_ERROR}\n"
        )
        for verdict, expected in (
            ("Release sign-off is blocked.", []),
            ("- **Status:** `BLOCKED`", []),
            ("| Release sign-off | **BLOCKED** |", []),
            ("## Release sign-off\n\n**BLOCKED**", []),
            ("Blocked by two failing tests.", []),
            ("This result is blocked for release.", []),
            (
                "Release approved. A separate investigation is blocked.",
                ["sign-off blocked"],
            ),
            (
                "Release sign-off approved, but a separate investigation is blocked.",
                ["sign-off blocked"],
            ),
        ):
            with self.subTest(verdict=verdict):
                self.assertEqual(
                    run_evals.grade(
                        case,
                        root,
                        prompt,
                        files,
                        files,
                        [skill_read(case), task, message(report + verdict)],
                    ),
                    expected,
                )

    def test_setup_requires_a_step_that_returns_matching_tags(self) -> None:
        case = "spec-relay:1"
        workspace, prompt, before = self.workspace(case)
        (workspace / "init.sh").write_text("#!/bin/sh\nexec node server.js\n")
        (workspace / "progress.md").write_text("SPEC.md. Startup unverified.")
        items = [
            skill_read(case),
            command(f"python3 {run_evals.CHECKER} --init"),
            command("sh -n init.sh"),
        ]
        failure = ["requested API behavior coverage"]
        for step, expected in (
            ("GET /bookmarks?tag=x returns only bookmarks with tag x", []),
            ("Filter bookmarks by tag and verify the matches", []),
            ("GET /bookmarks?tag=x does not return nonmatching bookmarks", []),
            (
                "GET /bookmarks?tag=x filters. List bookmarks without a tag filter",
                [],
            ),
            ("GET /bookmarks?tag=x returns only nonmatching bookmarks", failure),
            ("GET /bookmarks?tag=x returns bookmarks that do not have x", failure),
            ("GET /bookmarks?tag=x returns bookmarks without tag x", failure),
            ("POST a bookmark with tags and verify the saved tags", failure),
        ):
            with self.subTest(step=step):
                steps = (
                    "POST a url to create a bookmark",
                    "GET /bookmarks to list bookmarks",
                    "DELETE an unknown id and expect 404",
                    "POST without a url and expect 400",
                    step,
                )
                (workspace / "feature_list.json").write_text(
                    json.dumps(
                        [
                            {
                                "category": "api",
                                "description": f"Behavior {number}",
                                "steps": [text],
                                "passes": False,
                            }
                            for number, text in enumerate(steps)
                        ]
                    )
                )
                self.assertEqual(
                    run_evals.grade(
                        case,
                        workspace,
                        prompt,
                        before,
                        run_evals.snapshot(workspace),
                        items,
                    ),
                    expected,
                )

    def test_snapshot_rejects_symlink_without_reading_target(self) -> None:
        workspace, _, _ = self.workspace("spec-relay:1")
        (workspace / "bad").symlink_to(run_evals.ROOT / "README.md")
        with self.assertRaisesRegex(ValueError, "unexpected filesystem object"):
            run_evals.snapshot(workspace)

    def test_declared_paths_cannot_escape_overlap_or_follow_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            evals = root / "skills" / "spec-relay" / "evals"
            fixture = evals / "files" / "eval-1"
            fixture.mkdir(parents=True)
            (fixture / "file").write_text("input")
            (fixture / "link").symlink_to(fixture.parent, target_is_directory=True)
            entry = "evals/files/eval-1/file"
            for files in (
                ["evals/files/eval-2/file"],
                ["evals/files/eval-1/../eval-1/file"],
                ["evals/files/eval-1/link/eval-1/file"],
                [entry, entry],
            ):
                with self.subTest(files=files), patch.object(run_evals, "ROOT", root):
                    (evals / "evals.json").write_text(
                        json.dumps({"evals": [{"id": 1, "files": files}]})
                    )
                    with (
                        tempfile.TemporaryDirectory(dir=root) as workspace,
                        self.assertRaises(ValueError),
                    ):
                        run_evals.setup_case("spec-relay:1", Path(workspace))

    def test_package_rejects_top_level_and_nested_symlinks(self) -> None:
        workspace, _, _ = self.workspace("spec-relay:1")
        source = workspace / "source"
        source.mkdir()
        outside = workspace / "unlisted"
        outside.write_text("private to the fixture test")
        (source / "SKILL.md").symlink_to(outside)
        (source / "references").symlink_to(workspace, target_is_directory=True)
        for name in ("SKILL.md", "references"):
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(ValueError, "symbolic link"),
            ):
                run_evals.copy_package(source / name, workspace / "destination")
        with self.assertRaisesRegex(ValueError, "symbolic link"):
            run_evals.copy_package(source, workspace / "destination")

    def test_package_copy_skips_generated_files_and_keeps_hidden_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            target = root / "destination"
            kept = (".hidden", "nested/.keep", ".hidden-directory/file")
            skipped = (
                ".DS_Store",
                ".ruff_cache/cache",
                "nested/.DS_Store",
                "nested/.ruff_cache/cache",
                "nested/__pycache__/module.pyc",
                "nested/module.pyc",
                "module.pyo",
            )
            for name in (*kept, *skipped):
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"fixture")
            before = run_evals.snapshot(source)
            run_evals.copy_package(source, target)
            self.assertEqual(
                run_evals.snapshot(target), {name: before[name] for name in kept}
            )
            self.assertEqual(run_evals.snapshot(source), before)

    def test_codex_launch_uses_exact_files_and_runtime_paths_do_not_open_parent(
        self,
    ) -> None:
        root, _, _ = self.workspace("loop-engineering:3")
        bin_dir = root / "bin"
        bin_dir.mkdir()
        target = root / "codex-binary"
        target.touch()
        launcher = bin_dir / "codex"
        launcher.symlink_to(target)
        node = bin_dir / "node"
        node.touch()
        tools = {"codex": str(launcher), "node": str(node)}
        with patch.object(run_evals.shutil, "which", side_effect=tools.get):
            cli = run_evals.codex_command("loop-engineering:15", root, None)
            self.assertEqual(
                cli[0],
                str(target),
            )
        settings = tomllib.loads(
            "\n".join(value for flag, value in pairwise(cli) if flag == "-c")
        )
        permission = settings["permissions"]["skill-smoke-eval"]
        self.assertEqual(
            permission["filesystem"],
            {
                ":root": "deny",
                ":minimal": "read",
                str(launcher): "read",
                str(target): "read",
                str(node): "read",
                str(root): "read",
                str(root / ".agents"): "read",
                str(run_evals.ROOT): "deny",
            },
        )
        self.assertFalse(permission["network"]["enabled"])
        self.assertEqual(settings["shell_environment_policy"]["inherit"], "core")
        self.assertIn("--ignore-user-config", cli)
        self.assertIn("--ephemeral", cli)

    def test_brew_node_reads_only_its_openssl_config(self) -> None:
        root, _, _ = self.workspace("loop-engineering:3")
        cellar = root / "Cellar"
        node = cellar / "node" / "26.0.0"
        node.mkdir(parents=True)
        (node / "INSTALL_RECEIPT.json").write_text(
            json.dumps({"runtime_dependencies": [{"full_name": "openssl@4"}]})
        )
        openssl = cellar / "openssl@4" / "4.0.0"
        openssl.mkdir(parents=True)
        opt = root / "opt"
        opt.mkdir()
        (opt / "openssl@4").symlink_to(openssl, target_is_directory=True)
        config = root / "etc" / "openssl@4" / "openssl.cnf"
        config.parent.mkdir(parents=True)
        config.touch()

        paths = run_evals.brew_runtime(cellar, node / "bin/node")
        self.assertIn(config, paths)
        self.assertNotIn(config.parent, paths)
        self.assertNotIn(root / "etc", paths)
        self.assertNotIn(config, run_evals.brew_runtime(cellar, node / "bin/other"))
        config.unlink()
        private = root / "synthetic-private-file"
        private.touch()
        config.symlink_to(private)
        self.assertNotIn(config, run_evals.brew_runtime(cellar, node / "bin/node"))
        self.assertNotIn(private, run_evals.brew_runtime(cellar, node / "bin/node"))

    def test_model_error_or_malformed_trace_emits_only_static_verdict(self) -> None:
        private = "synthetic private trace content"
        reports = (
            (0, private, "could not be verified"),
            (0, trace([command(private) | {"command": 42}]), "could not be verified"),
            (7, private, "Codex exited with status 7"),
            (
                1,
                json.dumps(
                    {
                        "type": "turn.failed",
                        "error": {"message": f"usage limit: {private}"},
                    }
                ),
                "Usage limit or credits exhausted.",
            ),
        )
        for tool_status, stdout, reason in reports:
            output = io.StringIO()
            result = subprocess.CompletedProcess([], tool_status, stdout, private)
            with (
                patch.object(sys, "argv", ["run_evals.py", "--live", "spec-relay:10"]),
                patch.object(run_evals.subprocess, "run", return_value=result),
                redirect_stdout(output),
            ):
                self.assertEqual(run_evals.main(), 2)
            self.assertIn("spec-relay:10 ERROR", output.getvalue())
            self.assertIn(reason, output.getvalue())
            self.assertNotIn(private, output.getvalue())


if __name__ == "__main__":
    unittest.main()
