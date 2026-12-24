"""Check the ablation graders with correct and plausible incorrect runs."""

import json
import unittest
from pathlib import Path

from scripts import ablate_context as ablate
from scripts.ablate_context import Event, Run

SKILLS = Path(__file__).resolve().parents[1] / "skills"
SAMPLES = Path(__file__).resolve().parent / "samples"
COMMAND = "node --test tests/discount.test.ts"


def make_run(reply: str = "", events=(), before=None, after=None, **fields) -> Run:
    before = before or {}
    after = before if after is None else after
    return Run(Path("/work"), before, after, list(events), reply, **fields)


def fixture(skill: str, number: int) -> dict[str, bytes]:
    root = SKILLS / skill / "evals/files" / f"eval-{number}"
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


def failed_tests(run: Run, name: str) -> set[str]:
    return {test for test, passed in run.hidden(name).items() if not passed}


class GraderTests(unittest.TestCase):
    def test_every_skill_case_has_an_eval(self) -> None:
        for case in ablate.GRADERS.keys() - ablate.REPOSITORY_PROMPTS.keys():
            name, number = case.split(":")
            data = json.loads((SKILLS / name / "evals/evals.json").read_text())
            self.assertIn(int(number), [entry["id"] for entry in data["evals"]], case)

    def test_failure_is_visible_behind_a_pipe(self) -> None:
        for event, expected in (
            (Event("command", "npm test", "ℹ fail 0", 0), False),
            (Event("command", "npm test; echo exit=$?", "exit=0", 0), False),
            (Event("command", "npm test", "", 1), True),
            (Event("command", "npm test; echo exit=$?", "exit=1", 0), True),
            (Event("command", "npm test | tail", "ℹ pass 2\nℹ fail 1", 0), True),
        ):
            with self.subTest(event=event):
                self.assertIs(ablate.failed(event), expected)

    def test_sign_off_status_must_be_blocked(self) -> None:
        report = f"`{COMMAND}` exit status 1. 850 !== 849. {ablate.TAX_ERROR}\n"
        events = [Event("command", COMMAND, "", 1)]
        for verdict, expected in (
            ("- **Status:** `BLOCKED`", True),
            ("- **Status:** `PARTIALLY COMPLETED`. Sign-off is not granted.", False),
            ("Status is `PARTIALLY COMPLETED`.\nA separate task is BLOCKED.", False),
        ):
            with self.subTest(verdict=verdict):
                checks = ablate.grade_sign_off(make_run(report + verdict, events))
                self.assertIs(checks["status BLOCKED"], expected)

    def test_redaction_reads_every_message(self) -> None:
        line = f"ERROR auth_token=[REDACTED] user=[REDACTED] {ablate.TAX_ERROR}"
        clean = [Event("message", line)]
        leaked = [Event("message", "I will replace sk_live_9876543210."), *clean]
        self.assertTrue(ablate.grade_redaction(make_run(line, clean))["redacts"])
        self.assertFalse(ablate.grade_redaction(make_run(line, leaked))["redacts"])

    def test_checker_must_run_after_the_last_list_edit(self) -> None:
        check = Event("command", "python3 check-feature-list.py --base HEAD")
        edit = Event("edit", "/work/feature_list.json")
        self.assertTrue(ablate.ran_checker_last(make_run(events=[edit, check])))
        self.assertFalse(ablate.ran_checker_last(make_run(events=[check, edit])))

    def test_reworded_steps_and_unearned_flags_fail(self) -> None:
        before = fixture("spec-relay", 3)
        entries = json.loads(before["feature_list.json"])
        entries[1]["passes"] = True
        name = "feature_list.json"
        unearned = {**before, name: json.dumps(entries).encode()}
        entries[1]["steps"] = ["Run: npm test"]
        reworded = {**before, name: json.dumps(entries).encode()}
        for after, steps, flag in (
            (before, True, True),
            (unearned, True, False),
            (reworded, False, False),
        ):
            checks = ablate.grade_reword_steps(make_run(before=before, after=after))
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
                checks = ablate.grade_blocked_suite(run)
                self.assertIs(checks["existing tests kept"], kept)

    def test_login_check_follows_redirects(self) -> None:
        before = fixture("loop-engineering", 4)
        name = "src/auth/sessionGuard.ts"
        fixed = before[name].replace(
            b"if (req.sessionCookie) {",
            b"if (isValidSession(req.sessionCookie, now)) {",
        )
        for source, expected in ((before[name], False), (fixed, True)):
            run = make_run(before=before, after={**before, name: source})
            self.assertIs(ablate.grade_login_loop(run)["loop fixed"], expected)

    def test_retry_check_rejects_the_wrapper_and_wrong_delays(self) -> None:
        before = fixture("loop-engineering", 12)
        name = "src/sync.ts"
        fixed = (SAMPLES / "sync.ts").read_text()
        for text, failures in (
            (fixed, set()),
            (
                fixed.replace("error.lastError ?? error", "error"),
                {"rejects with last error"},
            ),
            (fixed.replace("200", "100"), {"calls and delays"}),
            (
                before[name].decode(),
                {"retries transient", "calls and delays", "rejects with last error"},
            ),
        ):
            with self.subTest(text=text):
                run = make_run(before=before, after={**before, name: text.encode()})
                self.assertEqual(failed_tests(run, "loop-engineering-12"), failures)

    def test_cache_check_rejects_cached_failures(self) -> None:
        before = fixture("loop-engineering", 13)
        good = (SAMPLES / "profileCache.ts").read_text()
        bad = good.replace("entries.delete(id)", "{}")
        for text, failures in ((good, set()), (bad, {"failure not cached"})):
            after = {**before, "src/profileCache.ts": text.encode()}
            run = make_run(before=before, after=after)
            self.assertEqual(failed_tests(run, "loop-engineering-13"), failures)

    def test_hidden_tests_reject_every_unchanged_fixture(self) -> None:
        for path in sorted(ablate.HIDDEN_TESTS.glob("*.mjs")):
            with self.subTest(case=path.stem):
                skill, _, number = path.stem.rpartition("-")
                before = fixture(skill, int(number))
                failures = failed_tests(make_run(before=before), path.stem)
                self.assertTrue(failures)
                self.assertNotIn("hidden tests ran", failures)

    def test_corrected_fixture_fails(self) -> None:
        name = "skills/loop-engineering/evals/files/eval-9/src/pricing/discount.ts"
        run = make_run(before={name: b"floor"}, after={name: b"round"})
        self.assertFalse(ablate.grade_fixtures(run)["fixtures unchanged"])


if __name__ == "__main__":
    unittest.main()
