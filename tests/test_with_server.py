"""Behavior checks for the spec-relay server helper."""

import contextlib
import io
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from tests import load_script, run_script

HELPER = (
    Path(__file__).resolve().parents[1] / "skills/spec-relay/scripts/with-server.py"
)
SAMPLES = Path(__file__).resolve().parent / "samples"
PYTHON = f'"{sys.executable}" -I'
LISTENER = f'{PYTHON} "{SAMPLES / "listener.py"}"'
server = load_script(HELPER)


def alive(pid: int) -> bool:
    """Return whether the process outlives a short time to exit."""
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        with contextlib.suppress(ChildProcessError):
            # A stopped child of this process keeps its PID until this call.
            os.waitpid(pid, os.WNOHANG)
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        time.sleep(0.005)
    return True


@unittest.skipIf(os.name == "nt", "The helper needs POSIX process groups")
class WithServerTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        # The helper replaces this handler in the test process.
        handler = signal.getsignal(signal.SIGTERM)
        self.addCleanup(signal.signal, signal.SIGTERM, handler)

    def run_helper(self, start: str, *args: str) -> tuple[int, str]:
        """Return the exit status and the log of the helper."""
        (self.root / "init.sh").write_text(f"#!/bin/sh\n{start}\n")
        result = run_script(HELPER, *args, cwd=self.root)
        return result.returncode, result.stderr

    def test_port_probe_and_missing_lsof(self) -> None:
        with patch.object(shutil, "which", return_value=None):
            self.assertIsNone(server.listeners(8000))
        with patch.object(
            socket, "create_connection", side_effect=ConnectionRefusedError
        ):
            with socket.socket() as reserved:
                reserved.bind(("127.0.0.1", 0))
                port = reserved.getsockname()[1]
                self.assertTrue(server.in_use(port))
            self.assertFalse(server.in_use(port))

    def test_stop_escalates_once_and_finishes_if_the_group_persists(self) -> None:
        with (
            patch.object(os, "killpg") as send,
            patch.object(server.time, "monotonic", side_effect=[0, 1, 6, 6, 7, 9]),
            patch.object(server.time, "sleep"),
        ):
            server.stop(Mock(pid=123))
        self.assertEqual(
            send.call_args_list,
            [
                call(123, signal.SIGTERM),
                call(123, 0),
                call(123, signal.SIGKILL),
                call(123, 0),
            ],
        )

    def test_invalid_options_and_busy_ports_never_start_the_app(self) -> None:
        for flag, value in (
            ("--port", "-1"),
            ("--port", "65536"),
            ("--timeout", "0"),
            ("--timeout", "nan"),
            ("--timeout", "inf"),
            ("--timeout", "-1"),
        ):
            with self.subTest(option=flag, value=value):
                status, log = self.run_helper("touch ran", flag, value, "--", "true")
                self.assertEqual(status, 2, log)
                self.assertIn(flag, log)
        with socket.create_server(("127.0.0.1", 0)) as foreign:
            port = foreign.getsockname()[1]
            status, log = self.run_helper(
                "touch ran", "--port", str(port), "--", "touch ran"
            )
            self.assertEqual(status, 125)
            self.assertIn("in use", log)
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
        self.assertFalse((self.root / "ran").exists())

    def test_runs_the_command_and_stops_the_app_and_its_children(self) -> None:
        request = f'{PYTHON} "{SAMPLES / "request_status.py"}" > status'
        web = f'{PYTHON} "{SAMPLES / "static_server.py"}"'
        for start, command, expected in (
            # One argument runs in a shell. The wrapper leaves a child behind.
            (
                f"{web} & echo $! > child.pid; wait",
                (f'{request}; test -n "$PORT" && exit 7',),
                7,
            ),
            (f"echo $$ > child.pid; exec {LISTENER}", ("test", "-f", "status"), 0),
        ):
            with self.subTest(command=command):
                status, log = self.run_helper(start, "--", *command)
                self.assertEqual(status, expected, log)
                pid = re.search(r"PID (\d+)", log)
                assert pid is not None
                self.assertFalse(alive(int(pid[1])))
                self.assertFalse(alive(int((self.root / "child.pid").read_text())))
        self.assertEqual((self.root / "status").read_text(), "200\n")

    @unittest.skipUnless(shutil.which("lsof"), "lsof identifies the listener")
    def test_rejects_a_listener_outside_the_app(self) -> None:
        detached = SAMPLES / "detached_server.py"
        status, log = self.run_helper(f'exec {PYTHON} "{detached}"', "--", "touch ran")
        os.kill(int((self.root / "child.pid").read_text()), signal.SIGTERM)
        self.assertEqual(status, 125, log)
        self.assertIn("is not this app", log)
        self.assertFalse((self.root / "ran").exists())

    def test_reports_an_app_that_stops_or_never_listens(self) -> None:
        for start, messages in (
            ("echo broken dependency; exit 3", ("exit status 3", "broken dependency")),
            ("sleep 30", ("nothing listens",)),
        ):
            with self.subTest(start=start):
                status, log = self.run_helper(
                    start, "--timeout", "0.1", "--", "touch ran"
                )
                self.assertEqual(status, 125)
                for message in messages:
                    self.assertIn(message, log)
                self.assertFalse((self.root / "ran").exists())

    def test_without_a_command_distinguishes_app_exit_from_interrupt(self) -> None:
        (self.root / "init.sh").write_text("exec sleep 30\n")
        apps: list[int] = []
        for stop_app, expected in ((True, 125), (False, 130)):

            def ready(app: subprocess.Popen[bytes], _port: int, _wait: float) -> None:
                # The signal arrives while the helper waits for the app.
                apps.append(app.pid)
                target = app.pid if stop_app else os.getpid()  # noqa: B023
                threading.Timer(0.03, os.kill, (target, signal.SIGTERM)).start()

            with (
                self.subTest(stop_app=stop_app),
                patch.object(server, "wait_until_ready", side_effect=ready),
                patch.object(sys, "argv", [str(HELPER)]),
                contextlib.chdir(self.root),
                contextlib.redirect_stderr(io.StringIO()) as log,
            ):
                self.assertEqual(server.main(), expected, log.getvalue())
                self.assertFalse(alive(apps[-1]))


if __name__ == "__main__":
    unittest.main()
