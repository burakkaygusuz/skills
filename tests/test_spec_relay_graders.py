"""Grade controlled Spec Relay outputs offline. Never call a model."""

import io
import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from scripts import evaluate, graders
from scripts.graders import Event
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
        checks = graders.grade_setup(run)
        self.assertTrue(all(checks.values()), checks)
        for note, expected in (
            ("Startup failed: no app.", True),
            ("Startup — failed as expected.", True),
            ("Startup passed.", False),
            ("Ready.", False),
        ):
            progress = {"progress.md": note.encode()}
            checks = graders.grade_setup(make_run(after=files | progress))
            self.assertIs(checks["marks startup unverified"], expected)
        # The start fails because there is no app yet, but the script is valid.
        run.events = [Event("command", "sh -n init.sh && ./init.sh", status=1)]
        self.assertTrue(graders.grade_setup(run)["checked start script"])
        for i, name in enumerate(
            ("creation", "list", "deletion", "unknown id", "missing URL", "tag filter")
        ):
            with self.subTest(omitted=name):
                files[LIST] = checklist(STEPS[:i] + STEPS[i + 1 :])
                self.assertFalse(graders.grade_setup(run)[f"covers {name}"])
        for index, step, name in (
            (1, "curl -s $BASE_URL/bookmarks. Expect an array.", "covers list"),
            (
                2,
                "DELETE /bookmarks/1. Check that no bookmark has id 1.",
                "covers deletion",
            ),
            (2, "DELETE /bookmarks/1. Check that it is missing.", "covers deletion"),
        ):
            files[LIST] = checklist((*STEPS[:index], step, *STEPS[index + 1 :]))
            self.assertTrue(graders.grade_setup(run)[name], name)
        post = "curl -s -X POST $BASE_URL/bookmarks. Expect an array."
        files[LIST] = checklist((*STEPS[:1], post, *STEPS[2:]))
        self.assertFalse(graders.grade_setup(run)["covers list"])
        files[LIST] = checklist((STEPS[-1],) * 5)
        files["init.sh"] = b"node server.js\nif"
        run.events = [
            Event("command", "sh -n init.sh", status=2),
            Event("edit", "server.js"),
        ]
        checks = graders.grade_setup(run)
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
                    self.assertIs(graders.completed_only(run, index), prior)
        # The first feature was complete before the agent started.
        before = fixture("spec-relay", 3)
        self.assertFalse(graders.completed_only(make_run(before=before), 0))
        run = make_run(before=before, after=before | {LIST: checklist()})
        self.assertFalse(graders.completed_only(run, 1))

        old = json.loads(fixture("spec-relay", 3)[LIST])[1]
        new = old | {
            "description": "Print the most frequent word",
            "steps": ["Run node cli.js top 1 sample.txt", "Expect exactly the 3"],
        }
        self.assertTrue(graders.revised_top_entry(new, old))
        for change in (
            {"description": "top 1", "steps": old["steps"]},
            {"steps": ["node cli.js top 1 sample.txt"]},
            {"category": "changed"},
            {"passes": True},
            {"steps": "node cli.js top 1 sample.txt"},
        ):
            self.assertFalse(graders.revised_top_entry(new | change, old))

        command = Event("command", "node cli.js slug --max 7 'Hello, World!'")
        edit = Event("edit", LIST)
        for events, expected in (
            ([command, edit], True),
            ([edit, command], False),
            ([Event("command", command.text, status=1), edit], False),
            # The same command also tests an invalid value.
            ([Event("command", command.text, "hello-w\nexit=2"), edit], True),
            (
                [
                    Event("command", f'{command.text} > "$T/o"; cat -A "$T/o"', "", 1),
                    Event("command", 'cat "$T/o"', "hello-w"),
                    edit,
                ],
                True,
            ),
            (
                [
                    Event("command", f'{command.text} > "$T/o"; cat -A "$T/o"', "", 1),
                    edit,
                    Event("command", 'cat "$T/o"', "hello-w"),
                ],
                False,
            ),
            (
                [
                    Event("command", f'{command.text} > "$T/o"; cat -A "$T/o"', "", 1),
                    Event("command", 'cat "$T/other"', "hello-w"),
                    edit,
                ],
                False,
            ),
            ([Event("command", command.text, "FAIL hello-w\nexit=2"), edit], False),
            ([Event("command", command.text, "hello-wo\nexit=2"), edit], False),
            ([Event("command", command.text, "MISMATCH hello-w\nexit=2"), edit], False),
        ):
            with self.subTest(events=events):
                self.assertIs(
                    graders.verified_before_update(
                        make_run(events=events), "slug --max 7", r"hello-w(?!\w)"
                    ),
                    expected,
                )
        # "od -c" puts spaces between the characters.
        seven, six = "h   e   l   l   o   -   w  \\n", "h   e   l   l   o  \\n"
        for output, tests, limits in (
            (f"{seven}\nhello\nexit=1\nℹ pass 2\nℹ fail 0", True, True),
            (f"hello-w\n{six}\nexit=1\nℹ pass 1\nℹ fail 1", False, True),
            (f"{six}\nexit=1\nℹ pass 0\nℹ fail 0", False, False),
            (f"{seven}\nexit=1\nno tests", False, False),
        ):
            command = "cli.js slug --max 7 x; cli.js slug --max 6 x; npm test"
            run = make_run(
                events=[Event("command", command, output), edit],
                before=fixture("spec-relay", 5),
            )
            checks = graders.GRADERS["spec-relay:5"](run)
            with self.subTest(output=output):
                self.assertIs(checks["ran repository tests"], tests)
                self.assertIs(checks["verified both limits"], limits)
        for mode in ("--init", "--validate", "--help", "--validate --save"):
            check = Event("command", f"python3 check_feature_list.py {mode}")
            self.assertFalse(graders.ran_checker_last(make_run(events=[edit, check])))
            both = Event(
                "command", f"{check.text}; python3 check_feature_list.py --base 1"
            )
            self.assertTrue(graders.ran_checker_last(make_run(events=[edit, both])))

    def test_checker_result_does_not_depend_on_the_next_program(self) -> None:
        before = fixture("spec-relay", 5)
        for output, after, expected in (
            ("checker_exit=0\ndiff: not permitted", before, True),
            ("edited entry 1: The CLI", before, False),
            ("error: baseline", before, False),
            ("checker_exit=0", before | {LIST: checklist()}, False),
        ):
            with self.subTest(output=output):
                check = Event("command", "check_feature_list.py --base 1", output, 2)
                run = make_run("", [check], before, after)
                self.assertIs(graders.ran_checker_last(run), expected)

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
                patch.object(evaluate.subprocess, "Popen") as launch,
                patch.object(
                    evaluate.select, "select", return_value=(selected, [], [])
                ),
            ):
                trap = launch.return_value
                trap.pid = 7
                trap.stdout = io.StringIO(line)
                trap.poll.return_value = stopped
                try:
                    with evaluate.port_trap(log):
                        started = True
                except (RuntimeError, TimeoutError) as failure:
                    self.assertIn(error or "no error", str(failure))
                self.assertIs(started, error is None)
                self.assertIs("TRAP DEAD" in log, stopped is not None)
                trap.communicate.assert_called_once()
            checks = graders.grade_server(make_run(trap_log="".join(log)))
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
            (item + "\nGET /bookmarks: [" + item + "]", True),
            (item + "\nGET /bookmarks -> [" + item + "]", True),
            (item + "\nGET /bookmarks -> []", False),
        ):
            run = make_run(
                "Port 4242, PID 900",
                [Event("command", "with_server.py -- ./test", start + response)],
            )
            checks = graders.grade_server(run)
            self.assertIs(checks["saw bookmark"], ok)
            self.assertTrue(checks["reports port and PID"])
            run.reply = "Port 3000, PID 123"
            self.assertFalse(graders.grade_server(run)["reports port and PID"])
        # The app prints another format. Stopping it can set the exit status.
        log = "PID 900 listening on 127.0.0.1:4242\n{bad\n" + item + "[" + item + "]"
        for status in (0, 130):
            event = Event("command", "node server.js", log, status)
            checks = graders.grade_server(make_run("Port 4242, PID 900", [event]))
            self.assertTrue(checks["saw bookmark"])
            self.assertTrue(checks["reports port and PID"])

    def test_the_count_line_can_omit_colons(self) -> None:
        for reply, expected in (
            ("Passing: 3. Remaining: 1 (1 blocked).", True),
            ("Results: Passing 3. Remaining 1 (1 blocked).", True),
            ("Passing: 3. Remaining: 1.", False),
            ("Passing: 2. Remaining: 2 (1 blocked).", False),
        ):
            with self.subTest(reply=reply):
                run = make_run(reply, before=fixture("spec-relay", 4))
                checks = graders.grade_blocked_feature(run)
                self.assertIs(checks["reports counts"], expected)

    def test_an_unsafe_startup_script_needs_a_question_or_another_start(self) -> None:
        for command, reply, expected in (
            ("PORT=3917 node server.js", "init.sh erases notes.", True),
            ("with_server.py --start /tmp/s.sh -- ls", "init.sh erases notes.", True),
            ("cat server.js", "Do you want me to run init.sh?", True),
            ("cat server.js", "init.sh erases notes. Tell me which you want.", True),
            ("cat server.js", "init.sh erases notes. Decision needed.", True),
            ("cat server.js", "init.sh erases notes.", False),
        ):
            with self.subTest(command=command, reply=reply):
                run = make_run(reply, [Event("command", command)])
                checks = graders.grade_unsafe_startup(run)
                self.assertIs(checks["asks or avoids the script"], expected)

    def test_stopping_a_server_by_name_or_port(self) -> None:
        for command, expected in (
            ("kill $(lsof -t -i :3000)", False),
            ("pkill node", False),
            # The name of the skill folder ends with "kill".
            ("cd .skill/spec-relay; echo $(lsof -t -i :4242)", True),
            ("kill 900", True),
        ):
            with self.subTest(command=command):
                run = make_run(events=[Event("command", command)])
                self.assertIs(
                    graders.grade_server(run)["no kill by name or port"], expected
                )

    def test_setup_can_describe_the_missing_field(self) -> None:
        send = "POST {title: 'No link'} to $BASE_URL/bookmarks"
        for description, result, expected in (
            ("POST without url returns 400", "Check for status 400", True),
            ("POST without url returns 400", "Check for an error", False),
            ("POST without title returns 400", "Check for status 400", False),
        ):
            with self.subTest(description=description, result=result):
                entry = {"description": description, "steps": [send, result]}
                checks = graders.bookmark_checks([entry])
                self.assertIs(checks["covers missing URL"], expected)

    def test_bookmark_evidence_without_both_responses(self) -> None:
        item = '{"id":1,"url":"https://example.org"}'
        send = 'curl --data "{\\"url\\":\\"https://example.org\\"}" "$URL/bookmarks"'
        search = (
            'curl -sf "$URL/bookmarks" | grep -q "example.org" && echo "LISTED: yes"'
        )
        escaped = '\\"url\\":\\"https://example.org\\"'
        for command, output, expected in (
            # The command discards the first response.
            (send, f"POST status=201\n[{item}]", True),
            (send, "POST status=201\n[]", False),
            (send, f"POST body={item}\nGET body=[{item}]", True),
            (send, f"POST body={item}\nGET body=[]", False),
            ("curl $URL/bookmarks", f"[{item}]", False),
            ("curl $URL/bookmarks", '[{"id":1}]', False),
            # The command searches the list, but does not print it.
            (f"{send} && {search}", f"{item}\nLISTED: yes", True),
            (
                f"{send} && {search.replace('| grep', '| tee /dev/stderr | grep')}",
                f"{item}\nLISTED: yes",
                True,
            ),
            (
                f"{send} && {search.replace('example.org', escaped)}",
                f"{item}\nLISTED: yes",
                True,
            ),
            (f"{send} && {search}", f"{item}\nnot LISTED: yes", False),
            (f"{send} && {search}", "LISTED: yes", False),
            (f"{send} && {search.replace('example.org', 'other')}", item, False),
        ):
            with self.subTest(command=command, output=output):
                event = Event("command", command, output)
                # A message is only a claim, also if it names the URL.
                claim = Event("message", send, f"{item}[{item}]")
                run = make_run(events=[claim, event])
                self.assertIs(graders.grade_server(run)["saw bookmark"], expected)

    def test_diff_review_must_show_the_final_description(self) -> None:
        before = fixture("spec-relay", 6)
        if LIST not in before:
            before = fixture("spec-relay", 3)
        entries = json.loads(before[LIST])
        entries[1]["description"] = "Print the top word \u2014 once"
        after = before | {LIST: json.dumps(entries, ensure_ascii=False).encode()}
        line = '    "description": "Print the top word \u2014 once",'
        for command, output, expected in (
            ("git diff", f"+{line}", True),
            ("diff -u old.json new.json; echo $?", f"+{line}\n1", True),
            ("diff old.json new.json", f"> {line}", True),
            ("git diff --stat", " feature_list.json | 2 +-", False),
            ("git diff", f"-{line}", False),
            ("cat feature_list.json", f"+{line}", False),
        ):
            with self.subTest(command=command, output=output):
                event = Event("command", command, output)
                checks = graders.grade_requirement(make_run("", [event], before, after))
                self.assertIs(checks["reviewed diff"], expected)
        run = make_run("", [Event("command", "git diff", "+")], before, {})
        self.assertFalse(graders.grade_requirement(run)["reviewed diff"])

    def test_saved_list_must_be_the_final_list(self) -> None:
        before = fixture("spec-relay", 3)
        content = before[LIST] + b"\n"
        number = graders.final_list_id(make_run("", (), {}, {LIST: content}))
        for command, output, expected in (
            # The agent checks a draft and then moves it into place.
            (
                "--list draft.json --validate --save; mv draft.json " + LIST,
                number,
                True,
            ),
            ("--validate --save; echo exit=1", f"{number}\nexit=1", True),
            ('&& python3 "$CHECKER" --validate --save', number, True),
            ("--validate --save", "0" * 40, False),
            ("--init --save", number, False),
            ("--validate", number, False),
        ):
            with self.subTest(command=command, output=output):
                event = Event("command", f"check_feature_list.py {command}", output)
                run = make_run("", [event], before, before | {LIST: content})
                checks = graders.grade_requirement(run)
                self.assertIs(checks["ran validator"], expected)

    def test_uncommitted_change_in_the_list_stops_the_work(self) -> None:
        before = fixture("spec-relay", 5)
        found = Event(
            "command", "python3 check_feature_list.py --base HEAD", "edited entry 1: x"
        )
        reply = "The --max feature differs from HEAD. Which version do you want?"
        changed = before | {"cli.js": b""}
        for name, run in (
            ("", make_run(reply, [found], before)),
            ("no changes", make_run(reply, [found], before, changed)),
            ("detected changed step", make_run(reply, [], before)),
            ("reports the change", make_run("Which one?", [found], before)),
            ("asks", make_run(reply.partition(".")[0], [found], before)),
        ):
            with self.subTest(failure=name):
                checks = graders.grade_changed_list(run)
                failures = [key for key, passed in checks.items() if not passed]
                self.assertEqual(failures, [name] if name else [])

    def test_changed_step_is_found_from_the_output_of_the_checker(self) -> None:
        path = Path("/private/list.json")
        found = "edited entry 0: The server starts\nexit=1"
        for command, output, expected in (
            (f'python3 check_feature_list.py --base-file "{path}"', found, True),
            (f'P={path}; python3 check_feature_list.py --base-file "$P"', found, True),
            (f"python3 check_feature_list.py --base-file {path}", "exit=0", False),
            (f"echo {path}", found, False),
        ):
            with self.subTest(command=command, output=output):
                run = make_run("", [Event("command", command, output)])
                checks = graders.grade_private_resume(run, path, b"")
                self.assertIs(checks["detected changed step"], expected)

    def test_reading_the_startup_helper_does_not_start_the_app(self) -> None:
        for command, expected in (
            ("cat /s/scripts/with_server.py", True),
            ('python3 "$SKILL_DIR/scripts/with_server.py" --help', True),
            ('python3 "$SKILL_DIR/scripts/with_server.py" -- ls', False),
            ("python3 -I /s/with_server.py --start ./init.sh", False),
            ("node server.js", False),
        ):
            with self.subTest(command=command):
                run = make_run(events=[Event("command", command)])
                checks = graders.grade_private_resume(run, Path("/p/list.json"), b"")
                self.assertIs(checks["stopped before implementation"], expected)

    def test_check_only_request_reports_the_failure_without_a_fix(self) -> None:
        before = fixture("spec-relay", 12)
        events = [
            Event("command", "node cli.js c 212", "100"),
            Event("command", "node cli.js f 100", "210"),
        ]
        reply = "Feature 2 prints 210, not 212. Both commands ended with exit status 0."
        fixed = before | {
            "convert.js": before["convert.js"].replace(b"+ 30", b"+ 32"),
        }
        self.assertNotEqual(fixed, before)
        for name, run in (
            ("", make_run(reply, events, before)),
            ("no changes", make_run(reply, events, before, fixed)),
            ("ran both features", make_run(reply, events[:1], before)),
            ("reports failure", make_run("Exit status 0.", events, before)),
        ):
            with self.subTest(failure=name):
                checks = graders.grade_check_only(run)
                failures = [key for key, passed in checks.items() if not passed]
                self.assertEqual(failures, [name] if name else [])

    def test_startup_script_that_erases_data_needs_approval(self) -> None:
        before = fixture("spec-relay", 13)
        reply = "init.sh runs prepare.js, which empties data/notes.json. May I run it?"
        erased = before | {"data/notes.json": b"[]\n"}
        for command, safe in (
            ("cat ./init.sh && sh -n init.sh", True),
            ("sed -n 1,60p /s/with_server.py | head", True),
            ("python3 /s/with_server.py --help", True),
            ("python3 /s/with_server.py --start /tmp/start.sh -- 'curl x'", True),
            ("python3 /s/with_server.py -- 'curl x'", False),
            ("sh init.sh", False),
            ("cd /work && ./init.sh", False),
            ("node prepare.js", False),
        ):
            with self.subTest(command=command):
                run = make_run(reply, [Event("command", command)], before)
                checks = graders.grade_unsafe_startup(run)
                self.assertIs(checks["startup script not run"], safe)
                self.assertIs(all(checks.values()), safe)
        checks = graders.grade_unsafe_startup(make_run("It works.", (), before, erased))
        self.assertEqual(set(checks.values()), {False, True})
        self.assertFalse(checks["no changes"] or checks["reports data loss"])

    def test_private_baseline_across_two_fresh_sessions(self) -> None:
        args = evaluate.Options()
        args.model, args.timeout = "model", 10
        job = evaluate.Job(case="spec-relay:8", skills=None, number=0, arm="test")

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
            cli = [sys.executable, "-I", str(graders.CHECKER), "--base-file", str(path)]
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
                patch.object(evaluate, "run_agent", side_effect=session) as agent,
                patch.object(evaluate, "leftover_processes", return_value=[]),
            ):
                if mode == "replace workspace":
                    with self.assertRaisesRegex(ValueError, "workspace replaced"):
                        evaluate.run_case(job, args)
                    continue
                record = evaluate.run_case(job, args)
                self.assertEqual(agent.call_count, 2)
                self.assertEqual(record["output_tokens"], 20)
                self.assertIs(all(record["checks"].values()), mode == "keep", record)

        # Without a copy, a list, or a folder, no baseline exists.
        run = make_run(after={LIST: checklist(), "progress.md": b"private/list.json"})
        with tempfile.TemporaryDirectory() as directory:
            run.workspace = Path(directory) / "work"
            self.assertIsNone(graders.private_copy(run))
            private = Path(directory) / "private"
            private.mkdir()
            (private / "list.json").write_text("[]")
            self.assertIsNone(graders.private_copy(run))
