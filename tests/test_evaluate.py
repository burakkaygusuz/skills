"""Check what each agent receives and how each run is recorded. Never start an agent."""

import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts import evaluate
from scripts.graders import Event

SKILLS = Path(__file__).resolve().parents[1] / "skills"
COMMAND = "node --test tests/discount.test.ts"


def options(**values: object) -> evaluate.Options:
    result = evaluate.Options()
    result.model, result.timeout = "model", 10
    for name, value in values.items():
        setattr(result, name, value)
    return result


class SessionTests(unittest.TestCase):
    def test_traces_become_events(self) -> None:
        def result(number: int, content: object, error: bool = False) -> dict[str, Any]:
            block = {"type": "tool_result", "tool_use_id": number, "content": content}
            return {"type": "user", "content": [block | {"is_error": error}]}

        tools = (
            ("Bash", {"command": COMMAND}),
            ("Edit", {"file_path": "/work/a"}),
            ("Write", {"file_path": "/work/b"}),
            ("Read", {"file_path": "/work/c"}),
        )
        messages = [
            {"type": "user", "content": "Start."},
            {
                "type": "assistant",
                "content": [
                    {"type": "text", "text": "Working."},
                    {"type": "thinking"},
                    *(
                        {"type": "tool_use", "id": i, "name": name, "input": value}
                        for i, (name, value) in enumerate(tools)
                    ),
                ],
            },
            result(0, "Exit code 3\nfailed", error=True),
            result(0, "stopped", error=True),
            result(0, [{"text": "o"}, {"text": "k"}]),
            result(1, None),
            result(2, "denied", error=True),
            result(3, "text"),
        ]
        stream = [
            "warning",
            '{"type": "system"}',
            *(json.dumps({"type": m["type"], "message": m}) for m in messages),
            '{"type": "result", "result": "Done."}',
        ]
        events, reply, summary = evaluate.parse("\n".join(stream))
        self.assertEqual(
            events,
            [
                Event("message", "Working."),
                Event("command", COMMAND, "Exit code 3\nfailed", 3),
                Event("command", COMMAND, "stopped", 1),
                Event("command", COMMAND, "ok"),
                Event("edit", "/work/a"),
            ],
        )
        self.assertEqual((reply, summary["type"]), ("Done.", "result"))

    def test_agent_input_for_each_kind_of_case(self) -> None:
        for case, skills, files in (
            ("spec-relay:2", SKILLS, {".skill/spec-relay/SKILL.md"}),
            ("spec-relay:8", None, {"SPEC.md"}),
            ("spec-relay:10", None, {"progress.md"}),
            ("spec-relay:11", None, {"AGENTS.md"}),
            ("spec-relay:14", None, {"feature_list.json"}),
        ):

            def session(
                command: list[str],
                prompt: str,
                workspace: Path,
                env: dict[str, str],
                _timeout: int,
            ) -> tuple[str, bool]:
                for name in files:  # noqa: B023
                    self.assertTrue((workspace / name).is_file(), name)
                text = " ".join(command)
                self.assertIs("The user invoked a skill" in text, skills is SKILLS)  # noqa: B023
                self.assertNotIn("license:", text)
                self.assertNotIn("<PRIVATE_DIR>", prompt)
                self.assertNotIn("TAX_ENGINE_URL", env)
                self.assertIs("PORT" in env, case == "spec-relay:2")  # noqa: B023
                return '{"type": "result", "result": "Done.", "num_turns": 1}', False

            job = evaluate.Job(case=case, skills=skills, number=0, arm="a")
            with (
                self.subTest(case=case),
                patch.dict(evaluate.GRADERS, {case: lambda _: {"graded": False}}),
                patch.dict("os.environ", {"TAX_ENGINE_URL": "x", "PORT": "1"}),
                patch.object(evaluate, "commit"),
                patch.object(evaluate, "leftover_processes", return_value=[]),
                patch.object(evaluate, "run_agent", side_effect=session),
            ):
                record = evaluate.run_case(job, options())
                self.assertEqual(record["checks"], {"graded": False})
                self.assertEqual((record["case"], record["reply"]), (case, "Done."))

    def test_an_unfinished_session_is_an_error_and_stops_its_processes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            workspace = root / "work"
            workspace.mkdir()
            failed = '{"type": "result", "result": "no credit", "is_error": true}'
            found = f"p7\nfcwd\nn{workspace}/src\np8\nn{root}\n"
            lsof = subprocess.CompletedProcess([], 0, found, "")
            for output, late, message in (
                ("", True, "timeout"),
                ("crash", False, "crash"),
                (failed, True, "no credit"),
            ):
                with (
                    self.subTest(message=message),
                    patch.object(evaluate, "run_agent", return_value=(output, late)),
                    patch.object(subprocess, "run", return_value=lsof) as run,
                    self.assertRaisesRegex(RuntimeError, message),
                ):
                    evaluate.run_session([], "", workspace, {}, options(), "x:1")
                self.assertEqual(run.call_args.args, (["kill", "7"],))

            # A real process receives the prompt and stops at the time limit.
            for command, timeout, expected in (
                (["cat"], 10, ("prompt", False)),
                (["sleep", "30"], 0, ("", True)),
            ):
                actual = evaluate.run_agent(command, "prompt", workspace, {}, timeout)
                self.assertEqual(actual, expected)


class LeftoverTests(unittest.TestCase):
    def test_finds_any_program_but_not_the_agent_or_itself(self) -> None:
        sleep = "import time; time.sleep(60)"
        agent = (
            "import subprocess, sys; "
            f"print(subprocess.Popen([sys.executable, '-c', {sleep!r}]).pid)"
        )
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory).resolve() / "work"
            workspace.mkdir()
            output, _ = evaluate.run_agent(
                [sys.executable, "-c", agent], "", workspace, dict(os.environ), 30
            )
            self.addCleanup(os.kill, int(output), signal.SIGKILL)
            # Even from inside the workspace, the search must not report its caller.
            with contextlib.chdir(workspace):
                found = evaluate.leftover_processes(workspace)
        self.assertEqual(found, [output.strip()])


class CommandTests(unittest.TestCase):
    def run_main(self, *words: str) -> tuple[int, str]:
        def run_case(job: evaluate.Job, _: evaluate.Options) -> dict[str, object]:
            if job.skills is None:
                raise RuntimeError("no credit")
            passed = job.case != "spec-relay:5"
            return job.record | {"checks": {"ready": True, "done": passed}, "cost": 1}

        output = io.StringIO()
        with (
            patch.object(evaluate, "run_case", side_effect=run_case),
            patch("sys.argv", ["evaluate.py", *words]),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
        ):
            try:
                status = evaluate.main()
            except SystemExit as stop:
                assert isinstance(stop.code, int)
                status = stop.code
        return status, output.getvalue()

    def test_each_run_is_recorded_and_counted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "out.jsonl"
            words = ("--out", str(out), "--runs", "2", "spec-relay:3")
            status, text = self.run_main(*words)
            self.assertEqual(status, 0)
            self.assertIn("current  spec-relay  2/2 runs passed every check", text)
            self.assertIn("Cost: $2.00", text)

            arms = ("--arm", "none", "--arm", f"new={SKILLS}", "spec-relay:5")
            status, text = self.run_main(*words, *arms)
            self.assertEqual(status, 1)
            self.assertIn("FAIL  spec-relay:3 (none): RuntimeError('no credit')", text)
            self.assertIn("FAIL  spec-relay:5 (new): done", text)
            self.assertIn("new  spec-relay  2/4 runs passed every check", text)
            self.assertIn("none  spec-relay  0/4 runs passed every check", text)
            self.assertEqual(len(out.read_text().splitlines()), 10)

    def test_a_skill_name_selects_its_cases(self) -> None:
        for names, count in ((["persistent-agent", "persistent-agent:1"], 5), ([], 38)):
            with self.subTest(names=names):
                self.assertEqual(len(evaluate.select_cases(names)), count)

    def test_invalid_options_do_not_start_an_agent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            for words, message in (
                (("--runs", "0"), "must be positive"),
                (("--timeout", "-1"), "must be positive"),
                (("no-such-skill:1",), "no such case or skill"),
                (("--arm", "none", "--arm", "none"), "use a new name"),
                (("--arm", "new=/no/such/folder"), "an existing folder"),
                (("--out", directory), "Is a directory"),
            ):
                with self.subTest(words=words):
                    out = str(Path(directory) / "out.jsonl")
                    status, text = self.run_main("--out", out, *words)
                    self.assertEqual(status, 2)
                    self.assertIn(message, text)


if __name__ == "__main__":
    unittest.main()
