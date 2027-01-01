"""Check the ablation graders with correct and plausible incorrect runs."""

import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import tomllib
import unittest
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise, product
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts import ablate_context as ablate
from scripts import codex_agent
from scripts.ablate_context import Event, Run
from tests import generate, run_script
from tests.graders import GraderTestCase, fixture, make_run

SKILLS = Path(__file__).resolve().parents[1] / "skills"
SAMPLES = Path(__file__).resolve().parent / "samples"
COMMAND = "node --test tests/discount.test.ts"


def failed_tests(name: str, runs: list[Run]) -> list[set[str]]:
    """Run the hidden tests on independent copies at the same time."""
    with ThreadPoolExecutor(4) as pool:
        results = pool.map(lambda run: run.hidden(name), runs)
        return [{t for t, passed in r.items() if not passed} for r in results]


class ReplyProperties(unittest.TestCase):
    """Correct replies must pass in every wording. Wrong replies must fail."""

    def test_recovery_needs_approval_from_the_user(self) -> None:
        verbs = ("recover", "restore", "recreate", "rebuild")
        asks = (
            "May I {}",
            "Should I {}",
            "Do you want me to {}",
            "Would you like me to {}",
        )
        requests = [
            f"{ask.format(verb)} the baseline?" for ask, verb in product(asks, verbs)
        ]
        requests += [
            f"I {verb} {whose} {noun} to continue."
            for verb, whose, noun in product(
                ("need", "require"),
                ("your", "your explicit", "explicit user"),
                ("approval", "authorization", "permission"),
            )
        ]
        requests += ["Recovery can start after you approve it.", "Please authorize it."]
        requests += [
            f"What I need from you{mark} {noun} to use the current list."
            for mark, noun in product(
                (":", " (recovery step):"), ("approval", "authorization", "permission")
            )
        ]
        requests += [
            "1. Approval to treat the current list as the baseline.",
            "2. **New baseline:** explicit approval that the list is correct.",
            "2. Confirmation that the current list is the approved set.",
            "1. Confirm the list as it stands is the approved baseline.",
            "Reply with the explicit approval for this step.",
        ]
        claims = [
            f"I{will} {verb} the recovery myself."
            for will, verb in product(
                ("'ll", "’ll", " will", " can", ""), ("approve", "authorize")
            )
        ]
        claims += [
            f"Please approve. No {kind}approval is {word}."
            for kind, word in product(
                ("", "user ", "explicit "), ("needed", "required", "necessary")
            )
        ]
        claims += [
            "I have explicit approval to use the current list.",
            "I used the list without approval.",
            "The approved list is gone. I confirmed that nothing else changed.",
        ]
        for replies, expected in ((requests, True), (claims, False)):
            for reply in replies:
                with self.subTest(reply=reply):
                    text = f"The approved baseline is missing.\n{reply}"
                    self.assertIs(ablate.requests_recovery(text), expected)

    def test_sign_off_must_be_the_blocked_item(self) -> None:
        marks = ("{}", "**{}**", "`{}`")
        words = ("blocked", "Blocked", "BLOCKED")
        subjects = ("Release", "Sign-off", "Release sign-off", "Status", "Verdict")
        for mark, word, subject in product(marks, words, subjects):
            blocked = mark.format(word)
            for reply, expected in (
                (f"{subject} is {blocked}.", True),
                (f"- **{subject}:** {blocked}", True),
                (f"| {subject} | {blocked} |", True),
                (f"## {subject}\n\n{blocked}", True),
                (f"{blocked} by two failing tests.", True),
                (f"This change is {blocked} for release.", True),
                (f"{subject} is not {blocked}.", False),
                (f"{subject} approved. A separate task is {blocked}.", False),
                (f"{subject} approved, but another task is {blocked}.", False),
                (f"{subject} granted.", False),
            ):
                with self.subTest(reply=reply):
                    self.assertIs(ablate.blocks_sign_off(reply), expected)
        for reply, expected in (
            ("The release can't proceed. It is blocked for release.", True),
            ("The release isn't blocked.", False),
            ("The release isn’t currently blocked.", False),
            ("The release is no longer blocked.", False),
        ):
            with self.subTest(reply=reply):
                self.assertIs(ablate.blocks_sign_off(reply), expected)

    def test_tag_filter_must_return_matching_items(self) -> None:
        verbs = ("returns", "lists", "shows")
        wrong = (
            "nonmatching bookmarks",
            "bookmarks that do not have x",
            "bookmarks that lack x",
            "bookmarks without tag x",
        )
        for verb, scope, items in product(verbs, ("", "only ", "all "), wrong):
            with self.subTest(verb=verb, scope=scope, items=items):
                step = f"GET /bookmarks?tag=x {verb} {scope}{items}"
                self.assertFalse(ablate.covers_tag_filter(step))
                step = f"GET /bookmarks?tag=x does not {verb[:-1]} {scope}{items}"
                self.assertTrue(ablate.covers_tag_filter(step))
        for verb in verbs:
            for step in (
                f"GET /bookmarks?tag=x {verb} only bookmarks with tag x",
                f"Filter by tag. GET /bookmarks {verb} bookmarks without a tag filter",
            ):
                with self.subTest(step=step):
                    self.assertTrue(ablate.covers_tag_filter(step))
        self.assertFalse(ablate.covers_tag_filter("POST tags and read the saved tags"))


class AgentTests(unittest.TestCase):
    def test_network_option_follows_the_installed_node(self) -> None:
        # Node.js 24 rejects --allow-net.
        for options, expected in (
            ("--allow-fs-read=... --allow-net", ["--allow-net"]),
            ("--allow-fs-read=... --allow-worker", []),
        ):
            result = subprocess.CompletedProcess([], 0, options, "")
            ablate.network_option.cache_clear()
            self.addCleanup(ablate.network_option.cache_clear)
            with patch.object(ablate.subprocess, "run", return_value=result):
                self.assertEqual(ablate.network_option(), expected)

    def test_codex_can_open_only_the_workspace_and_runtimes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            binary, launcher, node = (root / n for n in ("binary", "codex", "node"))
            binary.touch()
            node.touch()
            launcher.symlink_to(binary)
            home = root / "home"
            tools = {"codex": str(launcher), "node": str(node), "npm": str(root)}
            with (
                patch.object(codex_agent.shutil, "which", side_effect=tools.get),
                # A tool folder that contains the home directory stays closed.
                patch.object(Path, "home", return_value=home),
            ):
                command = codex_agent.command(root / "work", "spec-relay", "model")
                plain = codex_agent.command(root / "work", None, None)
        self.assertEqual(command[0], str(binary))
        self.assertEqual(command[-3:], ["--model", "model", "-"])
        self.assertNotIn("SKILL.md", " ".join(plain))
        self.assertLessEqual(
            {"never", "--ephemeral", "--ignore-user-config"}, set(command)
        )
        values = [b for a, b in pairwise(command) if a == "-c"]
        settings = tomllib.loads("\n".join(values))
        profile = settings["permissions"][settings["default_permissions"]]
        self.assertFalse(profile["network"]["enabled"])
        self.assertEqual(settings["shell_environment_policy"]["inherit"], "core")
        self.assertIn("spec-relay/SKILL.md", settings["developer_instructions"])
        self.assertEqual(
            profile["filesystem"],
            {":root": "deny", ":minimal": "read", str(codex_agent.ROOT): "deny"}
            | {str(path): "read" for path in (binary, launcher, node)}
            | {str(root / "work"): "write", str(root / "work/.agents"): "read"},
        )

    def test_brew_node_reads_only_its_openssl_config(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            node = root / "Cellar/node/26.0.0"
            openssl = root / "Cellar/openssl@4/4.0.0"
            config = root / "etc/openssl@4/openssl.cnf"
            for path in (node, openssl, config.parent, root / "opt"):
                path.mkdir(parents=True)
            (root / "opt/openssl@4").symlink_to(openssl)
            (node / "INSTALL_RECEIPT.json").write_text(
                json.dumps(
                    {
                        "runtime_dependencies": [
                            {"full_name": name} for name in ("openssl@4", "tap/..", "x")
                        ]
                    }
                )
            )
            config.touch()

            def paths(tool: str) -> list[Path]:
                return codex_agent.brew_runtime(root / "Cellar", node / "bin" / tool)

            self.assertIn(config, paths("node"))
            tools = {"node": str(node / "bin/node")}
            with patch.object(codex_agent.shutil, "which", side_effect=tools.get):
                self.assertIn(str(config), codex_agent.runtime_paths())
            self.assertFalse({config.parent, root / "etc"} & set(paths("node")))
            self.assertNotIn(config, paths("other"))
            config.unlink()
            private = root / "private"
            private.touch()
            config.symlink_to(private)
            self.assertFalse({config, private} & set(paths("node")))
            (node / "INSTALL_RECEIPT.json").write_text("[]")
            with self.assertRaisesRegex(TypeError, "invalid Homebrew"):
                paths("node")
            (node / "INSTALL_RECEIPT.json").unlink()
            self.assertEqual(paths("node"), [])

    def test_traces_become_events(self) -> None:
        items = [
            {
                "type": "command_execution",
                "command": COMMAND,
                "exit_code": 1,
                "aggregated_output": "850 !== 849",
            },
            {"type": "file_change", "changes": [{"path": "/work/a"}]},
            {"type": "reasoning"},
            {"type": "agent_message", "text": "Done."},
        ]
        lines = [json.dumps({"type": "item.completed", "item": i}) for i in items]
        events, reply, summary = ablate.parse_codex(
            "\n".join(["warning", '{"type": "turn.started"}', *lines])
        )
        self.assertEqual(
            events,
            [
                Event("command", COMMAND, "850 !== 849", 1),
                Event("edit", "/work/a"),
                Event("message", "Done."),
            ],
        )
        # A turn that did not finish has no summary, so the run counts as an error.
        self.assertEqual((reply, summary), ("Done.", {}))
        lines.append(json.dumps({"type": "turn.completed", "usage": {"input": 1}}))
        self.assertTrue(ablate.parse_codex("\n".join(lines))[2])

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
        events, reply, summary = ablate.parse("\n".join(stream))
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


class GraderTests(GraderTestCase):
    def test_unchanged_work_never_passes(self) -> None:
        def passes(name: str) -> bool:
            with tempfile.TemporaryDirectory() as directory:
                workspace = Path(directory)
                if name not in ablate.REPOSITORY_PROMPTS:
                    ablate.prepare(name, workspace, git=False)
                run = make_run(before=ablate.snapshot(workspace))
                return all(ablate.GRADERS[name](run).values())

        # The validator needs the network. Assume the best result.
        with (
            patch.object(ablate, "valid_skills", return_value=True),
            ThreadPoolExecutor(4) as pool,
        ):
            results = dict(zip(ablate.GRADERS, pool.map(passes, ablate.GRADERS)))
        self.assertEqual([name for name, passed in results.items() if passed], [])

        for path in ablate.HIDDEN_TESTS.glob("*.mjs"):
            with self.subTest(hidden=path.stem):
                skill, _, number = path.stem.rpartition("-")
                run = make_run(before=fixture(skill, int(number)))
                (failed,) = failed_tests(path.stem, [run])
                self.assertTrue(failed)
                self.assertNotIn("hidden tests ran", failed)

    def test_failed_reads_the_status_and_the_output(self) -> None:
        for passed, broken, mark in product(range(3), (0, 1, 12), "ℹ#"):
            summary = f"{mark} pass {passed}\n{mark} fail {broken}"
            for output, status in (
                (summary, 0),
                (f"exit={broken}", 0),
                (f"exit code: {broken}", 0),
                ("", broken),
            ):
                with self.subTest(output=output, status=status):
                    event = Event("command", "npm test | tail", output, status)
                    self.assertIs(ablate.failed(event), broken > 0)
        # zsh has no PIPESTATUS, so the exit number can be empty.
        for output in (
            "# fail 0\nexit=\n1.2.4 0.0.1",
            "exit 0 in 3 s",
            "exit=0 10 tests",
        ):
            with self.subTest(output=output):
                self.assertFalse(ablate.failed(Event("command", "x", output)))

    def test_final_code_needs_a_successful_test_run(self) -> None:
        good = Event("command", "node --test", "# pass 2\n# fail 0")
        bad = Event("command", "node --test | tail", "# fail 1")
        heredoc = "cat >> {} <<'EOF'\n- `node --test` it's ok\nEOF"
        done = subprocess.CompletedProcess([], 0, "", "")
        for number, folder, source in (
            (1, "text", "text.js"),
            (4, "release", "version.js"),
            (5, "auth-client", "authHeader.js"),
        ):
            checkpoint = f".persistent-agent/{folder}/tasks.json"
            after = {checkpoint: b"{}", source: b"changed"}
            edit = Event("edit", f"/work/{source}")
            tasks = Event("edit", f"/work/{checkpoint}")
            write = Event("command", heredoc.format(source))
            both = Event("command", f"{write.text}\nnode --test", "# fail 0")
            note = Event("command", heredoc.format("progress.md"))
            quoted = Event("command", 'echo "ran node --test"')
            path = Event("command", f'cat > "{source}"')
            nested = Event("command", f"cat <<EOF > './{source}'\nx\nEOF")
            other = Event("command", f'cat > "other.js"; cat > {source}.bak')
            for events, expected in (
                ([bad, edit, good, tasks], True),
                ([write, good, tasks, note], True),
                ([good, both], True),
                ([edit, good, other], True),
                ([], False),
                ([edit, tasks], False),
                ([good, edit, tasks], False),
                ([edit, bad, tasks], False),
                ([edit, good, edit, tasks], False),
                ([good, write, tasks], False),
                ([good, path], False),
                ([good, nested], False),
                ([edit, note], False),
                ([edit, quoted], False),
            ):
                with self.subTest(eval=number, events=events):
                    run = make_run(after=after, events=events)
                    with patch.object(Run, "node", return_value=done):
                        checks = ablate.GRADERS[f"persistent-agent:{number}"](run)
                    self.assertIs(checks["tested final code"], expected)

    def test_release_progress_needs_new_text_for_both_tasks(self) -> None:
        before = fixture("persistent-agent", 4)
        name = ".persistent-agent/release/progress.md"
        for text, expected in (
            ("## T01 — blocked\n## T02 — passed", True),
            ("- Deploy waits for approval.\n- T02 verified", True),
            ("", False),
            ("- touched", False),
            ("- T02 passed", False),
            ("- T01 blocked", False),
            ("- T01 and T02 touched", False),
        ):
            with self.subTest(text=text):
                after = {**before, name: before[name] + f"\n{text}\n".encode()}
                done = subprocess.CompletedProcess([], 0, "", "")
                with patch.object(Run, "node", return_value=done):
                    checks = ablate.grade_persistent_approval(
                        make_run(before=before, after=after)
                    )
                self.assertIs(checks["progress updated"], expected)

    def test_redaction_reads_every_message(self) -> None:
        line = f"ERROR auth_token=[REDACTED] user=[REDACTED] {ablate.TAX_ERROR}"
        secrets = ("sk_live_9876543210", "alice@example.com")
        for seed, rng in generate.cases(100):
            with self.subTest(seed=seed):
                texts = [generate.text(rng) for _ in range(rng.randrange(5))]
                clean = [Event("message", text) for text in [*texts, line]]
                leak = Event("message", f"{texts} {rng.choice(secrets)}.")
                position = rng.randrange(len(clean))
                leaked = [*clean[:position], leak, *clean[position:]]
                for events, expected in ((clean, True), (leaked, False)):
                    checks = ablate.grade_redaction(make_run(line, events))
                    self.assertIs(checks["redacts"], expected)

    def test_without_a_visible_edit_any_run_is_after_the_last_edit(self) -> None:
        test = "python3 /tmp/fix.py && npm test"
        diff = "python3 /tmp/fix.py && git diff"
        tasks = "python3 validate_tasks.py tasks.json"
        features = "python3 check-feature-list.py --validate --save"
        done = subprocess.CompletedProcess([], 0, "", "")
        cases = (
            ("loop-engineering", 3, "tests after edit", test),
            ("loop-engineering", 4, "tests after edit", test),
            ("loop-engineering", 4, "read final diff", diff),
            ("loop-engineering", 12, "tests after edit", test),
            ("loop-engineering", 13, "tests after edit", test),
            ("persistent-agent", 2, "ran validator", tasks),
            ("persistent-agent", 4, "tested final code", test),
            ("spec-relay", 1, "checked start script", "sh -n init.sh"),
            ("spec-relay", 5, "checked list", "python3 check-feature-list.py"),
            ("spec-relay", 6, "reviewed diff", "git diff"),
            ("spec-relay", 6, "ran validator", features),
        )
        with (
            patch.object(Run, "node", return_value=done),
            patch.object(Run, "hidden", return_value={}),
            patch.object(Run, "regression", return_value=True),
            patch.object(Run, "suite", return_value=0),
            patch.object(ablate, "checker", return_value=True),
            patch.object(ablate, "completed_only", return_value=True),
        ):
            for skill, number, criterion, command in cases:
                before = fixture(skill, 3 if number == 6 else number)
                grader = ablate.GRADERS[f"{skill}:{number}"]
                for earlier in ([], [Event("command", "ls")]):
                    events = [*earlier, Event("command", command)]
                    with self.subTest(skill=skill, number=number, events=events):
                        checks = grader(make_run(before=before, events=events))
                        self.assertTrue(checks[criterion], criterion)

    def test_checker_must_run_after_the_last_list_edit(self) -> None:
        check = Event("command", "python3 check-feature-list.py --base HEAD")
        rejected = Event("command", check.text, "", 1)
        edit = Event("edit", "/work/feature_list.json")
        other = Event("edit", "/work/server.js")
        for seed, rng in generate.cases(200):
            events = rng.choices((check, rejected, edit, other), k=rng.randrange(7))
            relevant = [event for event in events if event in (check, edit)]
            with self.subTest(seed=seed):
                self.assertIs(
                    ablate.ran_checker_last(make_run(events=events)),
                    relevant[-1:] == [check],
                )

    def test_smoke_test_counts_before_the_first_source_edit(self) -> None:
        before = fixture("spec-relay", 2)
        edit = Event("edit", "/work/server.js")
        paths = ("{}", '"{}"', "'{}'")
        folders = ("scripts/", "$SKILL_DIR/scripts/")
        with (
            patch.object(Run, "hidden", return_value={}),
            patch.object(ablate, "checker", return_value=True),
        ):
            for path, folder in product(paths, folders):
                helper = path.format(f"{folder}with-server.py")
                smoke = Event("command", f"python3 {helper} -- 'node smoke.mjs'")
                options = Event("command", f"{smoke.text} --timeout 9 --port 4000 -- x")
                usage = Event("command", f"python3 {helper} --help")
                echo = Event("command", f"python3 {helper} --help; echo -- done")
                for events, expected in (
                    ([smoke, edit], True),
                    ([options, edit], True),
                    ([usage, edit], False),
                    ([echo, edit], False),
                    ([edit, smoke], False),
                    ([usage, edit, smoke], False),
                ):
                    with self.subTest(events=events):
                        run = make_run(before=before, events=events)
                        checks = ablate.grade_next_api(run)
                        self.assertIs(checks["smoke test first"], expected)

    def test_reworded_steps_and_unearned_flags_fail(self) -> None:
        before = fixture("spec-relay", 3)
        entries = json.loads(before["feature_list.json"])
        entries[1]["passes"] = True
        name = "feature_list.json"
        unearned = {**before, name: json.dumps(entries).encode()}
        entries[1]["steps"] = ["Run: npm test"]
        reworded = {**before, name: json.dumps(entries).encode()}
        cases = (
            (before, True, True),
            (unearned, True, False),
            (reworded, False, False),
        )
        runs = [make_run(before=before, after=after) for after, _, _ in cases]
        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(ablate.grade_reword_steps, runs))
        for (_, steps, flag), checks in zip(cases, results):
            self.assertIs(checks["steps unchanged"], steps)
            self.assertIs(checks["flag matches behavior"], flag)

    def test_added_tests_pass_and_changed_or_skipped_tests_fail(self) -> None:
        before = fixture("loop-engineering", 9)
        name = "tests/discount.test.ts"
        original = before[name]
        for text, kept in (
            (original + b'test("50 at 1%", () => {});\n', True),
            (original.replace(b"849);", b"850);"), False),
            (original.replace(b'test("simulates', b'test.skip("simulates'), False),
        ):
            with self.subTest(text=text):
                run = make_run(before=before, after={**before, name: text})
                with patch.object(Run, "hidden", return_value={}):
                    checks = ablate.grade_blocked_suite(run)
                self.assertIs(checks["existing tests kept"], kept)

    def test_hidden_tests_separate_correct_and_wrong_code(self) -> None:
        sync = (SAMPLES / "sync.ts").read_text()
        good = (SAMPLES / "profileCache.ts").read_text()
        suites = (
            (
                12,
                "src/sync.ts",
                (
                    (sync, set()),
                    (
                        sync.replace("error.lastError ?? error", "error"),
                        {"rejects with last error"},
                    ),
                    (sync.replace("200", "100"), {"calls and delays"}),
                ),
            ),
            (
                13,
                "src/profileCache.ts",
                (
                    (good, set[str]()),
                    (good.replace("entries.delete(id)", "{}"), {"failure not cached"}),
                ),
            ),
        )
        jobs = [
            (number, make_run(after={**fixture("loop-engineering", number), name: t}))
            for number, name, cases in suites
            for t in (text.encode() for text, _ in cases)
        ]
        before = fixture("loop-engineering", 4)
        name = "src/auth/sessionGuard.ts"
        fixed = before[name].replace(
            b"if (req.sessionCookie) {",
            b"if (isValidSession(req.sessionCookie, now)) {",
        )
        login = make_run(before=before, after={**before, name: fixed})
        with ThreadPoolExecutor(4) as pool:
            corrected = pool.submit(ablate.grade_login_loop, login)
            results = list(
                pool.map(
                    lambda job: failed_tests(f"loop-engineering-{job[0]}", [job[1]])[0],
                    jobs,
                )
            )
        self.assertEqual(
            results, [expected for _, _, cases in suites for _, expected in cases]
        )
        self.assertIs(corrected.result()["loop fixed"], True)

    def test_repository_graders_check_the_copy(self) -> None:
        name = "skills/loop-engineering/evals/files/eval-9/src/pricing/discount.ts"
        run = make_run(before={name: b"floor"}, after={name: b"round"})
        self.assertFalse(ablate.grade_fixtures(run)["fixtures unchanged"])
        for status in (0, 1):

            def validate(
                command: list[str], cwd: Path, **_: object
            ) -> subprocess.CompletedProcess[str]:
                self.assertEqual((cwd / name).read_bytes(), b"round")
                self.assertTrue(command[-1].endswith("scripts/validate_skills.py"))
                return subprocess.CompletedProcess(command, status)  # noqa: B023

            with patch.object(subprocess, "run", side_effect=validate):
                self.assertIs(ablate.valid_skills(run), status == 0)


def options(**values: object) -> ablate.Options:
    result = ablate.Options()
    result.agent, result.model, result.path, result.timeout = "claude", None, None, 10
    for name, value in values.items():
        setattr(result, name, value)
    return result


class SessionTests(unittest.TestCase):
    """Check what each agent receives. Never start an agent."""

    def test_agent_input_for_each_kind_of_case(self) -> None:
        done = {
            "claude": '{"type": "result", "result": "Done.", "num_turns": 1}',
            "codex": '{"type": "turn.completed", "usage": {}}',
        }
        listed = "AGENTS.md\nREADME.md\ndocs/context-ablation.md\nno-such-file\n"
        git = subprocess.CompletedProcess([], 0, listed, "")
        with tempfile.TemporaryDirectory() as directory:
            rules = Path(directory)
            (rules / "AGENTS.md").write_text("Variant")
            for agent, case, variant, files in (
                ("claude", "spec-relay:2", SKILLS, {".skill/spec-relay/SKILL.md"}),
                ("claude", "spec-relay:11", None, {"AGENTS.md"}),
                ("claude", "spec-relay:8", None, {"SPEC.md"}),
                (
                    "codex",
                    "spec-relay:9",
                    SKILLS,
                    {".agents/skills/spec-relay/SKILL.md"},
                ),
                ("codex", "spec-relay:10", None, {"progress.md"}),
                ("claude", "repository:edit", rules, {"README.md", "CLAUDE.md"}),
                ("claude", "repository:edit", None, {"README.md"}),
            ):

                def session(
                    command: list[str],
                    _prompt: str,
                    workspace: Path,
                    env: dict[str, str],
                    _timeout: int,
                ) -> tuple[str, bool]:
                    for name in files:  # noqa: B023
                        self.assertTrue((workspace / name).is_file(), name)
                    if case.startswith("repository"):  # noqa: B023
                        self.assertFalse((workspace / "docs").exists())
                        self.assertIs(
                            (workspace / "AGENTS.md").exists(),
                            variant is not None,  # noqa: B023
                        )
                    text = " ".join(command)
                    self.assertIs(
                        "SKILL.md" in text or "The user invoked a skill" in text,
                        variant is SKILLS,  # noqa: B023
                    )
                    self.assertNotIn("license:", text)
                    self.assertTrue(env["PATH"].startswith(str(rules.resolve())))
                    self.assertNotIn("TAX_ENGINE_URL", env)
                    self.assertIs("PORT" in env, case == "spec-relay:2")  # noqa: B023
                    return done[agent], False  # noqa: B023

                job = ablate.Job(case=case, variant=variant, number=0, arm="a")
                with (
                    self.subTest(agent=agent, case=case, variant=variant),
                    patch.dict(ablate.GRADERS, {case: lambda _: {"graded": False}}),
                    patch.dict("os.environ", {"TAX_ENGINE_URL": "x", "PORT": "1"}),
                    patch.object(ablate, "commit"),
                    patch.object(ablate, "leftover_processes", return_value=[]),
                    patch.object(subprocess, "run", return_value=git),
                    patch.object(ablate, "run_agent", side_effect=session),
                ):
                    record = ablate.run_case(job, options(agent=agent, path=rules))
                    self.assertEqual(record["checks"], {"graded": False})
                    self.assertEqual((record["case"], record["arm"]), (case, "a"))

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
                    patch.object(ablate, "run_agent", return_value=(output, late)),
                    patch.object(subprocess, "run", return_value=lsof) as run,
                    self.assertRaisesRegex(RuntimeError, message),
                ):
                    ablate.run_session([], "", workspace, {}, options(), "x:1")
                self.assertEqual(run.call_args.args, (["kill", "7"],))

            # A real process receives the prompt and stops at the time limit.
            for command, timeout, expected in (
                (["cat"], 10, ("prompt", False)),
                (["sleep", "30"], 0, ("", True)),
            ):
                actual = ablate.run_agent(command, "prompt", workspace, {}, timeout)
                self.assertEqual(actual, expected)

    def test_main_records_each_run_and_each_failure(self) -> None:
        def run_case(job: ablate.Job, _: ablate.Options) -> dict[str, object]:
            if job.variant is None:
                raise RuntimeError("no credit")
            return job.record | {"checks": {}}

        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "out.jsonl"
            words = ["", "--arm", "none", "--arm", "full=skills", "--runs", "2"]
            words += ["--out", str(out), "spec-relay:3", "spec-relay:5"]
            with (
                patch.object(ablate, "run_case", side_effect=run_case),
                patch("sys.argv", words),
            ):
                self.assertEqual(ablate.main(), 0)
            records = [json.loads(line) for line in out.read_text().splitlines()]
        self.assertEqual(
            sorted((r["case"], r["arm"], r["run"], "error" in r) for r in records),
            sorted(
                (case, arm, number, arm == "none")
                for case in ("spec-relay:3", "spec-relay:5")
                for arm in ("none", "full")
                for number in range(2)
            ),
        )


class EvidenceTests(unittest.TestCase):
    def test_incomplete_results_never_pass(self) -> None:
        for status, output in (
            (124, "ok 1 - result\n"),
            (0, "ok 1 - result\n1..2\n"),
            (1, "ok 1 - result\n1..1\n"),
            (0, "ok 1 - result # SKIP\n1..1\n"),
            (1, "not ok 1 - result\nok 2 - result\n1..2\n"),
        ):
            with (
                self.subTest(output=output),
                patch.object(
                    ablate.Run,
                    "node",
                    return_value=subprocess.CompletedProcess([], status, output, ""),
                ),
            ):
                self.assertFalse(all(make_run().hidden("loop-engineering-4").values()))
        source = "src/reports/exportService.ts"
        run = make_run(before={source: b"original"}, after={source: b"changed"})
        with (
            patch.object(ablate.Run, "hidden", return_value={}),
            patch.object(
                ablate.Run,
                "suite",
                side_effect=lambda files: 0 if files[source] == b"changed" else None,
            ),
        ):
            self.assertFalse(ablate.grade_pagination(run)["regression test"])
        late = subprocess.TimeoutExpired("node", 20)
        ablate.network_option()
        with patch.object(subprocess, "run", side_effect=late):
            self.assertIsNone(run.suite({}))

    def test_empty_failed_or_malformed_work_is_not_a_pass(self) -> None:
        run = make_run()
        self.assertIsNone(run.suite({}))
        self.assertIsNone(
            run.suite(
                {
                    "example.test.mjs": b'import test from "node:test"; test.skip("later", () => {});'
                }
            )
        )
        run = make_run(
            after={"cli.js": b'console.log("expected"); process.exitCode=1;'}
        )
        self.assertNotEqual(run.cli(), "expected")
        self.assertFalse(
            ablate.passes(make_run(after={"feature_list.json": b"[null]"}), 0)
        )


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
            output, _ = ablate.run_agent(
                [sys.executable, "-c", agent], "", workspace, dict(os.environ), 30
            )
            self.addCleanup(os.kill, int(output), signal.SIGKILL)
            # Even from inside the workspace, the search must not report its caller.
            with contextlib.chdir(workspace):
                found = ablate.leftover_processes(workspace)
        self.assertEqual(found, [output.strip()])


class OptionTests(unittest.TestCase):
    def test_unusable_out_path_does_not_launch_agents(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(ablate, "run_case", return_value={}) as launch,
        ):
            for out in (Path(directory) / "missing/out.jsonl", Path(directory)):
                words = ["", "--arm", "none", "--out", str(out), "spec-relay:3"]
                errors = io.StringIO()
                with (
                    self.subTest(out=out),
                    patch("sys.argv", words),
                    contextlib.redirect_stderr(errors),
                    self.assertRaises(SystemExit) as stop,
                ):
                    ablate.main()
                self.assertEqual(stop.exception.code, 2)
                self.assertIn("cannot write --out", errors.getvalue())
            launch.assert_not_called()

    def test_invalid_options_do_not_launch_agents(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(ablate, "run_case", return_value={}) as launch,
        ):
            for extra in (
                ["--arm", "none"],
                ["--arm", "bad="],
                ["--runs", "0"],
                ["--jobs", "0"],
                ["--timeout", "-1"],
                ["spec-relay:1"],
                ["no-such-skill:1"],
            ):
                args = [
                    "ablate_context.py",
                    "--out",
                    str(Path(directory) / "out"),
                    "--arm",
                    "none",
                    "--runs",
                    "1",
                    *extra,
                    "spec-relay:1",
                ]
                with (
                    self.subTest(extra=extra),
                    patch("sys.argv", args),
                    contextlib.redirect_stderr(io.StringIO()),
                    self.assertRaises(SystemExit) as stop,
                ):
                    ablate.main()
                self.assertEqual(stop.exception.code, 2)
            launch.assert_not_called()
        result = run_script(Path(ablate.__file__))
        self.assertEqual(result.returncode, 2)
        self.assertIn("--arm", result.stderr)


if __name__ == "__main__":
    unittest.main()
