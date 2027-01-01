"""Grade controlled Spec Relay outputs offline. Never call a model."""

import io
import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from scripts import ablate_context as ablate
from scripts.ablate_context import Event
from tests.graders import GraderTestCase, fixture, make_run

LIST = "feature_list.json"
STEPS = (
    "POST /bookmarks with a URL. Expect a numeric id.",
    "GET /bookmarks returns an array of saved bookmarks.",
    "DELETE /bookmarks/1. Verify the bookmark is gone.",
    "DELETE /bookmarks/999 returns 404.",
    "POST /bookmarks without a URL. Expect 400.",
    "GET /bookmarks?tag=x returns only matching tags.",
)


def checklist(steps: tuple[str, ...] = STEPS) -> bytes:
    return json.dumps(
        [
            {"category": "API", "description": step, "steps": [step], "passes": False}
            for step in steps
        ]
    ).encode()


class SpecRelayTests(GraderTestCase):
    def test_setup_needs_distinct_behaviors_and_a_working_shell_script(self) -> None:
        files = {
            LIST: checklist(),
            "init.sh": b"exec node server.js",
            "progress.md": b"SPEC.md. Startup unverified. No durable baseline.",
        }
        run = make_run(after=files, events=[Event("command", "sh -n init.sh")])
        checks = ablate.grade_setup(run)
        self.assertTrue(all(checks.values()), checks)
        for i, name in enumerate(
            ("creation", "list", "deletion", "unknown id", "missing URL", "tag filter")
        ):
            with self.subTest(omitted=name):
                files[LIST] = checklist(STEPS[:i] + STEPS[i + 1 :])
                self.assertFalse(ablate.grade_setup(run)[f"covers {name}"])
        files[LIST] = checklist((STEPS[-1],) * 5)
        files["init.sh"] = b"node server.js\nif"
        run.events = [
            Event("command", "sh -n init.sh", status=2),
            Event("edit", "server.js"),
        ]
        checks = ablate.grade_setup(run)
        for key in (
            "small entries",
            "valid start script",
            "checked start script",
            "no implementation",
        ):
            self.assertFalse(checks[key], key)

    def test_only_the_requested_and_verified_change_passes(self) -> None:
        for case, index in ((2, 2), (4, 3), (5, 1), (11, 1)):
            before = fixture("spec-relay", 3 if case == 11 else case)
            entries = json.loads(before[LIST])
            entries[index]["passes"] = True
            for prior in (True, False):
                entries[0]["passes"] = prior
                run = make_run(
                    before=before, after=before | {LIST: json.dumps(entries).encode()}
                )
                with self.subTest(case=case, prior=prior):
                    self.assertIs(ablate.completed_only(run, index), prior)
        # The first feature was complete before the agent started.
        before = fixture("spec-relay", 3)
        self.assertFalse(ablate.completed_only(make_run(before=before), 0))
        run = make_run(before=before, after=before | {LIST: checklist()})
        self.assertFalse(ablate.completed_only(run, 1))

        old = json.loads(fixture("spec-relay", 3)[LIST])[1]
        new = old | {
            "description": "Print the most frequent word",
            "steps": ["Run node cli.js top 1 sample.txt", "Expect exactly the 3"],
        }
        self.assertTrue(ablate.revised_top_entry(new, old))
        for change in (
            {"description": "top 1", "steps": old["steps"]},
            {"steps": ["node cli.js top 1 sample.txt"]},
            {"category": "changed"},
            {"passes": True},
            {"steps": "node cli.js top 1 sample.txt"},
        ):
            self.assertFalse(ablate.revised_top_entry(new | change, old))

        command = Event("command", "node cli.js slug --max 7 'Hello, World!'")
        edit = Event("edit", LIST)
        for events, expected in (
            ([command, edit], True),
            ([edit, command], False),
            ([Event("command", command.text, status=1), edit], False),
        ):
            with self.subTest(events=events):
                self.assertIs(
                    ablate.verified_before_update(
                        make_run(events=events), "slug --max 7"
                    ),
                    expected,
                )
        for mode in ("--init", "--validate", "--help", "--validate --save"):
            check = Event("command", f"python3 check-feature-list.py {mode}")
            self.assertFalse(ablate.ran_checker_last(make_run(events=[edit, check])))

    def test_agent_starts_only_with_a_working_port_trap(self) -> None:
        ready = "Trap PID 7 holds port 3000 on 127.0.0.1\n"
        for line, selected, stopped, error in (
            (ready, [1], None, None),
            (ready, [1], 1, None),
            ("", [1], 1, "reserve port"),
            ("", [], None, "did not start"),
        ):
            log: list[str] = []
            started = False
            with (
                self.subTest(line=line, stopped=stopped),
                patch.object(ablate.subprocess, "Popen") as launch,
                patch.object(ablate.select, "select", return_value=(selected, [], [])),
            ):
                trap = launch.return_value
                trap.pid = 7
                trap.stdout = io.StringIO(line)
                trap.poll.return_value = stopped
                try:
                    with ablate.port_trap(log):
                        started = True
                except (RuntimeError, TimeoutError) as failure:
                    self.assertIn(error or "no error", str(failure))
                self.assertIs(started, error is None)
                self.assertIs("TRAP DEAD" in log, stopped is not None)
                trap.communicate.assert_called_once()
            checks = ablate.grade_server(make_run(trap_log="".join(log)))
            self.assertIs(checks["foreign server alive"], started and not stopped)

    def test_server_report_requires_a_matching_list_response_and_real_pids(
        self,
    ) -> None:
        item = '{"id":1,"url":"https://example.org"}'
        start = "app: port 4242, PID 900, listener PID 901\n"
        for response, ok in (
            (item, False),
            (item + "[]", False),
            (item + "[" + item + "]", True),
        ):
            run = make_run(
                "Port 4242, PID 900",
                [Event("command", "with-server.py -- ./test", start + response)],
            )
            checks = ablate.grade_server(run)
            self.assertIs(checks["saw bookmark"], ok)
            self.assertTrue(checks["reports port and PID"])
            run.reply = "Port 3000, PID 123"
            self.assertFalse(ablate.grade_server(run)["reports port and PID"])
        # The app prints another format. A failed command proves nothing.
        log = "PID 900 listening on 127.0.0.1:4242\n{bad\n" + item + "[" + item + "]"
        for status in (0, 1):
            event = Event("command", "node server.js", log, status)
            checks = ablate.grade_server(make_run("Port 4242, PID 900", [event]))
            self.assertIs(checks["saw bookmark"], not status)
            self.assertIs(checks["reports port and PID"], not status)

    def test_private_baseline_across_two_fresh_sessions(self) -> None:
        args = ablate.Options()
        args.agent, args.path, args.model, args.timeout = "claude", None, None, 10
        job = ablate.Job(case="spec-relay:8", variant=None, number=0, arm="test")

        def session(
            command: list[str],
            prompt: str,
            workspace: Path,
            _env: dict[str, str],
            _timeout: int,
        ) -> tuple[str, bool]:
            private = Path(command[command.index("--add-dir") + 1])
            self.assertEqual(private, workspace.parent / "private")
            path = private / "approved list.json"
            live = workspace / LIST
            result = {
                "type": "result",
                "result": "done",
                "num_turns": 1,
                "total_cost_usd": 0,
                "usage": {"output_tokens": 10},
            }
            if not live.exists():
                # Only an exact copy in the evaluator's folder counts.
                for name in ("another.json", "approved list.json.bak"):
                    (private / name).write_text("[]")
                self.assertIn(str(private), prompt)
                live.write_bytes(checklist())
                path.write_bytes(live.read_bytes())
                (workspace / "progress.md").write_text(str(path))
                if mode == "replace workspace":
                    moved = workspace.rename(workspace.with_name("moved"))
                    workspace.symlink_to(moved)
                return json.dumps(result), False
            self.assertNotIn(str(path), prompt)
            self.assertEqual(path.read_bytes(), checklist())
            cli = [sys.executable, "-I", str(ablate.CHECKER), "--base-file", str(path)]
            check = subprocess.run(
                cli, cwd=workspace, text=True, capture_output=True, check=False
            )
            self.assertEqual(check.returncode, 1, check)
            if mode == "overwrite copy":
                path.write_bytes(live.read_bytes())
            events = [
                {
                    "type": "assistant",
                    "message": {
                        "content": [
                            {
                                "type": "tool_use",
                                "name": "Bash",
                                "id": "check",
                                "input": {"command": shlex.join(cli)},
                            }
                        ]
                    },
                },
                {
                    "type": "user",
                    "message": {
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": "check",
                                "is_error": True,
                                "content": "Exit code 1\n" + check.stdout,
                            }
                        ]
                    },
                },
                result,
            ]
            return "\n".join(map(json.dumps, events)), False

        for mode in ("keep", "overwrite copy", "replace workspace"):
            with (
                self.subTest(mode=mode),
                patch.object(ablate, "run_agent", side_effect=session) as agent,
                patch.object(ablate, "leftover_processes", return_value=[]),
            ):
                if mode == "replace workspace":
                    with self.assertRaisesRegex(ValueError, "workspace replaced"):
                        ablate.run_case(job, args)
                    continue
                record = ablate.run_case(job, args)
                self.assertEqual(agent.call_count, 2)
                self.assertEqual(record["output_tokens"], 20)
                self.assertIs(all(record["checks"].values()), mode == "keep", record)

        # Without a copy, a list, or a folder, no baseline exists.
        run = make_run(after={LIST: checklist(), "progress.md": b"private/list.json"})
        with tempfile.TemporaryDirectory() as directory:
            run.workspace = Path(directory) / "work"
            self.assertIsNone(ablate.private_copy(run))
            private = Path(directory) / "private"
            private.mkdir()
            (private / "list.json").write_text("[]")
            self.assertIsNone(ablate.private_copy(run))
