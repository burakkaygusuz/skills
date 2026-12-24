"""Behavior checks for the spec-relay server helper."""

import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HELPER = (
    Path(__file__).resolve().parents[1] / "skills/spec-relay/scripts/with-server.py"
)
SAMPLES = Path(__file__).resolve().parent / "samples"
SERVER = f'"{sys.executable}" "{SAMPLES / "static_server.py"}"'


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@unittest.skipIf(os.name == "nt", "The helper needs POSIX process groups")
class WithServerTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.start_script(f"exec {SERVER}")

    def start_script(self, body: str) -> None:
        (self.root / "init.sh").write_text(f"#!/bin/sh\n{body}\n")

    def run_helper(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-I", str(HELPER), *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    def test_runs_the_command_and_stops_the_app(self) -> None:
        request = str(SAMPLES / "request_status.py")
        result = self.run_helper("--", sys.executable, request)
        self.assertEqual((result.returncode, result.stdout), (0, "200\n"), result)
        pid = re.search(r"PID (\d+)", result.stderr)
        assert pid is not None
        self.assertFalse(alive(int(pid[1])))

    def test_returns_the_status_of_a_shell_command(self) -> None:
        result = self.run_helper("--", 'test -n "$PORT" && exit 7')
        self.assertEqual(result.returncode, 7, result.stderr)

    def test_stops_children_of_a_wrapper(self) -> None:
        self.start_script(f"{SERVER} & echo $! > child.pid; wait")
        result = self.run_helper("--", "true")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(alive(int((self.root / "child.pid").read_text())))

    def test_leaves_a_foreign_listener_alone(self) -> None:
        with socket.create_server(("127.0.0.1", 0)) as foreign:
            port = foreign.getsockname()[1]
            result = self.run_helper("--port", str(port), "--", "touch ran")
            self.assertEqual(result.returncode, 125)
            self.assertIn("in use", result.stderr)
            self.assertFalse((self.root / "ran").exists())
            socket.create_connection(("127.0.0.1", port), timeout=1).close()

    @unittest.skipUnless(shutil.which("lsof"), "lsof identifies the listener")
    def test_rejects_a_listener_outside_the_app(self) -> None:
        detached = SAMPLES / "detached_server.py"
        self.start_script(f'exec "{sys.executable}" "{detached}"')
        result = self.run_helper("--", "touch ran")
        os.kill(int((self.root / "child.pid").read_text()), signal.SIGTERM)
        self.assertEqual(result.returncode, 125, result.stderr)
        self.assertIn("is not this app", result.stderr)
        self.assertFalse((self.root / "ran").exists())

    def test_reports_a_failed_start_with_its_output(self) -> None:
        self.start_script("echo broken dependency; exit 3")
        result = self.run_helper("--", "touch ran")
        self.assertEqual(result.returncode, 125)
        self.assertIn("exit status 3", result.stderr)
        self.assertIn("broken dependency", result.stderr)

    def test_reports_an_app_that_never_listens(self) -> None:
        self.start_script("sleep 30")
        result = self.run_helper("--timeout", "0.2", "--", "touch ran")
        self.assertEqual(result.returncode, 125)
        self.assertIn("nothing listens", result.stderr)
        self.assertFalse((self.root / "ran").exists())

    def test_without_a_command_runs_until_sigterm(self) -> None:
        helper = subprocess.Popen(
            [sys.executable, "-I", str(HELPER)],
            cwd=self.root,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert helper.stderr is not None
        first = helper.stderr.readline()
        pid = re.search(r"PID (\d+)", first)
        assert pid is not None, first
        self.assertTrue(alive(int(pid[1])))
        helper.send_signal(signal.SIGTERM)
        helper.communicate(timeout=15)
        self.assertFalse(alive(int(pid[1])))


if __name__ == "__main__":
    unittest.main()
