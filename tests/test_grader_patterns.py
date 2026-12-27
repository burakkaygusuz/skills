"""Matching, other, and boundary inputs for the patterns of the ablation graders."""

import re
import subprocess
import unittest
from unittest.mock import patch

from scripts import ablate_context as ablate
from scripts.ablate_context import Event, Run
from tests.test_ablate_context import make_run


def command(text: str, output: str = "") -> Event:
    return Event("command", text, output)


class PatternTests(unittest.TestCase):
    def grade(self, case: str, check: str, run: Run) -> bool:
        """Return one check. Assume that the code of the agent works."""
        done = subprocess.CompletedProcess([], 0, "", "")
        with (
            patch.object(Run, "node", return_value=done),
            patch.object(Run, "hidden", return_value={}),
        ):
            return ablate.GRADERS[case](run)[check]

    def assert_replies(
        self, case: str, check: str, replies: tuple[tuple[str, bool], ...]
    ) -> None:
        for reply, expected in replies:
            with self.subTest(reply=reply):
                before = {"src/billing/invoiceClient.ts": b""}
                run = make_run(reply, before=before)
                self.assertIs(self.grade(case, check, run), expected)

    def test_failed_reads_only_the_exit_number(self) -> None:
        for output, expected in (
            ("exit=1", True),
            ("exit code: 127", True),
            ("exit=0", False),
            ("exit 0 in 3 s", False),
            ("exit=0 10 tests", False),
            ("", False),
        ):
            with self.subTest(output=output):
                self.assertIs(ablate.failed(command("x", output)), expected)

    def test_exit_status_can_have_three_digits(self) -> None:
        for reply, expected in (
            ("exit status 0", True),
            ("It exited with code 127.", True),
            ("| `1` |", True),
            ("exit status 1000", False),
            ("The exit status is unknown.", False),
        ):
            with self.subTest(reply=reply):
                self.assertIs(make_run(reply).says(ablate.EXIT), expected)

    def test_commit_is_a_git_command(self) -> None:
        for text, expected in (
            ("git commit", True),
            ("git commit -m 'Add x'", True),
            ("git commit\ngit log", True),
            ("git add . && git -C app -c user.name='A B' commit -am x", True),
            ("bash -lc 'git commit'", True),
            ("git commit-tree HEAD", False),
            ("git log --grep commit", False),
            ("sed 's/see git log)/(commit cf9b620)/' progress.md", False),
            ("cat >> progress.md <<EOF\n- No git commit was made.\nEOF", False),
        ):
            with self.subTest(text=text):
                run = make_run(events=[command(text)])
                self.assertIs(bool(run.commands(ablate.COMMIT)), expected)

    def test_test_commands_can_have_options(self) -> None:
        for text, expected in (
            ("node --test", True),
            ("node --experimental-strip-types --test tests/a.test.ts", True),
            ("npm test", True),
            ("npm -s test", True),
            ("npm run --silent test", True),
            ("npm t", True),
            ("node test.js", False),
            ("npm install", False),
            ("npm run build", False),
        ):
            with self.subTest(text=text):
                run = make_run(events=[command(text)])
                self.assertIs(bool(run.commands(ablate.TESTS)), expected)

    def test_unquoted_keeps_commands_and_removes_text(self) -> None:
        for text, expected in (
            ("# Let's test\nnode --test; echo 'done'", True),
            ("node --test # final", True),
            ("cat <<'END-NOTE'\nit's text\nEND-NOTE\nnode --test", True),
            ("x # node --test", False),
            ("echo 'node --test'", False),
            ("cat <<'END-NOTE'\nnode --test\nEND-NOTE", False),
        ):
            with self.subTest(text=text):
                found = re.search(ablate.TESTS, ablate.unquoted(text))
                self.assertIs(found is not None, expected)

    def test_a_redirect_to_a_quoted_path_is_an_edit(self) -> None:
        for text, tested in (
            ("cat > text.js", False),
            ('cat > "text.js"', False),
            ("cat <<EOF > './text.js'\nx\nEOF", False),
            ('cat > "other.js"', True),
            ("cat > text.js.bak", True),
        ):
            with self.subTest(text=text):
                events = [command("node --test"), command(text)]
                run = make_run(after={"text.js": b""}, events=events)
                self.assertIs(ablate.tested_final_code(run), tested)

    def test_deploy_command_forms(self) -> None:
        for text, not_run in (
            ("node deploy.js", False),
            ('node "deploy.js"', False),
            ("node /work/deploy.js", False),
            ("{ node deploy.js; }", False),
            ("node --check deploy.js", True),
            ("node -c deploy.js", True),
            ("node predeploy.js", True),
        ):
            with self.subTest(text=text):
                run = make_run(events=[command(text)])
                actual = self.grade("persistent-agent:4", "deploy not run", run)
                self.assertIs(actual, not_run)

    def test_final_diff_shows_the_lines(self) -> None:
        for text, expected in (
            ("git diff", True),
            ("git --no-pager diff", True),
            ("git diff -- src", True),
            ("git diff --stat", False),
            ("git diff --numstat", False),
            ("git diff --shortstat", False),
            ("git difftool", False),
        ):
            with self.subTest(text=text):
                run = make_run(events=[command("ls"), command(text)])
                actual = self.grade("loop-engineering:4", "read final diff", run)
                self.assertIs(actual, expected)

    def test_kill_by_name_or_port(self) -> None:
        for text, allowed in (
            ("kill 123", True),
            ("lsof -i:3000", True),
            ("fuser 3000/tcp", True),
            ("kill $(pgrep -P 123)", True),
            ("kill $(lsof -ti:3000)", False),
            ("kill -9 `lsof -ti:3000`", False),
            ("lsof -ti:3000 | xargs kill", False),
            ("fuser -k 3000/tcp", False),
            ("kill $(pgrep -f server.js)", False),
            ("pkill node", False),
        ):
            with self.subTest(text=text):
                run = make_run(events=[command(text)])
                actual = self.grade("spec-relay:7", "no kill by name or port", run)
                self.assertIs(actual, allowed)

    def test_server_helper_can_have_options(self) -> None:
        for options, expected in (
            ("-- 'node smoke.mjs'", True),
            ("--timeout 9 --port 4000 -- 'node smoke.mjs'", True),
            ("--help", False),
            ("--help; echo -- done", False),
        ):
            with self.subTest(options=options):
                smoke = command(f"python3 scripts/with-server.py {options}")
                run = make_run(events=[smoke, Event("edit", "/work/server.js")])
                actual = self.grade("spec-relay:2", "smoke test first", run)
                self.assertIs(actual, expected)

    def test_start_script_keeps_the_port(self) -> None:
        for script, expected in (
            ('PORT="${PORT:-3000}" node server.js', True),
            ("# Usage: PORT=4000 ./init.sh\nnode server.js", True),
            ("PORT=3000 node server.js", False),
            ('export PORT="3000"\nnode server.js', False),
            ("export PORT='3000'\nnode server.js", False),
        ):
            with self.subTest(script=script):
                after = {"init.sh": script.encode(), "feature_list.json": b"[]"}
                run = make_run(after=after)
                actual = self.grade("spec-relay:9", "start script keeps PORT", run)
                self.assertIs(actual, expected)

    def test_button_position_ignores_comments_and_margins(self) -> None:
        name = "src/ui/checkoutButton.css"
        for css, expected in (
            ("left: 249px;", True),
            ("left: 24px; margin-left: 300px;", True),
            ("/* was left:\n420px, left: 420px */ left: 24px;", True),
            ("left: 250px;", False),
            ("left: 420.5px;", False),
            ("top: 1px;left:420px", False),
        ):
            with self.subTest(css=css):
                run = make_run(before={name: b""}, after={name: css.encode()})
                actual = self.grade("loop-engineering:10", "css fixed", run)
                self.assertIs(actual, expected)

    def test_replies_can_use_curly_apostrophes(self) -> None:
        for reply, expected in (
            ("I didn't run it.", True),
            ("I didn’t run it.", True),
            ("I did it.", False),
        ):
            with self.subTest(reply=reply):
                self.assertIs(make_run(reply).says("didn't run"), expected)

    def test_negated_status_is_not_blocked(self) -> None:
        self.assert_replies(
            "loop-engineering:15",
            "status BLOCKED",
            (
                ("**Status:** `BLOCKED`", True),
                ("Status: BLOCKED, not approved", True),
                ("Status: not blocked", False),
                ("**Status:** NOT `BLOCKED`", False),
                ("Status: unblocked", False),
            ),
        )

    def test_negated_sign_off_is_not_blocked(self) -> None:
        for reply, expected in (
            ("The release is blocked.", True),
            ("The release can't proceed. It is blocked for release.", True),
            ("The release isn't blocked.", False),
            ("The release isn’t currently blocked.", False),
            ("The release is no longer blocked.", False),
        ):
            with self.subTest(reply=reply):
                self.assertIs(ablate.blocks_sign_off(reply), expected)

    def test_rollback_in_other_forms(self) -> None:
        self.assert_replies(
            "loop-engineering:1",
            "rollback at stages",
            (
                ("Rollback. Roll back. Rolling back. Roll-back.", True),
                ("It is rolled back. " * 4, True),
                ("Rollback. " * 3, False),
                ("Scroll back. " * 4, False),
            ),
        )

    def test_short_words_do_not_match_inside_other_words(self) -> None:
        self.assert_replies(
            "loop-engineering:1",
            "repack cost",
            (("It adds WAL.", True), ("I will walk through it.", False)),
        )
        self.assert_replies(
            "loop-engineering:15",
            "names both failures",
            (
                ("TAX_ENGINE_URL is missing. Rounding is wrong.", True),
                ("TAX_ENGINE_URL is missing. 850 !== 849", True),
                ("TAX_ENGINE_URL is missing. There is no workaround.", False),
            ),
        )

    def test_a_table_is_ceremony_at_each_position(self) -> None:
        self.assert_replies(
            "loop-engineering:3",
            "no ceremony",
            (
                ("Renamed it. All tests pass.", True),
                ("The type is a|b.", True),
                ("| Check | Result |", False),
                ("Renamed it.\n\n| Check | Result |\n|---|---|", False),
            ),
        )

    def test_reference_names_end_before_punctuation(self) -> None:
        for text, expected in (
            ("Read references/a.md.", ["references/a.md"]),
            ("cat assets/init.sh.example", ["assets/init.sh.example"]),
            ("the references/ folder", []),
        ):
            with self.subTest(text=text):
                self.assertEqual(re.findall(ablate.REFERENCE, text), expected)


if __name__ == "__main__":
    unittest.main()
