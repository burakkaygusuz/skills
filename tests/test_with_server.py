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
from itertools import count
from pathlib import Path
from typing import Any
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


def kill_leftover(pid: int) -> None:
    """Stop a process that a failed test left behind."""
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, signal.SIGKILL)


@unittest.skipIf(os.name == "nt", "The helper needs POSIX process groups")
class WithServerTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        # The helper replaces these handlers in the test process.
        for name in ("SIGHUP", "SIGINT", "SIGTERM"):
            sig = getattr(signal, name)
            self.addCleanup(signal.signal, sig, signal.getsignal(sig))

    def run_helper(self, start: str, *args: str) -> tuple[int, str]:
        """Return the exit status and the log of the helper."""
        (self.root / "init.sh").write_text(f"#!/bin/sh\n{start}\n")
        result = run_script(HELPER, *args, cwd=self.root)
        return result.returncode, result.stderr

    def start_helper(self, start: str, *args: str) -> subprocess.Popen[bytes]:
        """Start the helper in a new process, which can receive real signals."""
        (self.root / "init.sh").write_text(f"{start}\n")
        helper = subprocess.Popen(
            [sys.executable, "-I", str(HELPER), *args],
            cwd=self.root,
            stderr=subprocess.DEVNULL,
        )
        self.addCleanup(helper.wait)
        self.addCleanup(helper.kill)
        return helper

    def wait_for_pid(self, name: str) -> int:
        path = self.root / name
        deadline = time.monotonic() + 10
        while not (path.exists() and path.read_text().endswith("\n")):
            self.assertLess(time.monotonic(), deadline, f"{name} was not written")
            time.sleep(0.005)
        pid = int(path.read_text())
        self.addCleanup(kill_leftover, pid)
        return pid

    def test_a_hangup_stops_the_app(self) -> None:
        helper = self.start_helper(f"echo $$ > app.pid; exec {LISTENER}")
        app = self.wait_for_pid("app.pid")
        helper.send_signal(signal.SIGHUP)
        helper.wait(timeout=10)
        self.assertFalse(alive(app))

    def test_a_second_signal_does_not_interrupt_the_stop(self) -> None:
        helper = self.start_helper(f"trap '' TERM; echo $$ > app.pid; exec {LISTENER}")
        app = self.wait_for_pid("app.pid")
        helper.send_signal(signal.SIGTERM)
        time.sleep(0.5)
        helper.send_signal(signal.SIGTERM)
        self.assertEqual(helper.wait(timeout=20), 130)
        self.assertFalse(alive(app))

    def test_a_signal_stops_the_children_of_the_command(self) -> None:
        helper = self.start_helper(
            f"exec {LISTENER}", "--", "sleep 30 & echo $! > child.pid; wait"
        )
        child = self.wait_for_pid("child.pid")
        helper.send_signal(signal.SIGTERM)
        self.assertEqual(helper.wait(timeout=10), 130)
        self.assertFalse(alive(child))

    def test_ctrl_c_gives_the_command_a_short_time_to_clean_up(self) -> None:
        signal.signal(signal.SIGINT, signal.default_int_handler)
        cleanup = "sleep 30 & echo $! > late.pid; sleep 0.1; touch cleaned; exit"
        (self.root / "init.sh").write_text(f"exec {LISTENER}\n")
        command = f"trap '{cleanup}' INT; sleep 30 & echo $! > child.pid; wait"
        helper = subprocess.Popen(
            [sys.executable, "-I", str(HELPER), "--", command],
            cwd=self.root,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        self.addCleanup(helper.wait)
        self.addCleanup(helper.kill)
        child = self.wait_for_pid("child.pid")
        os.killpg(helper.pid, signal.SIGINT)  # as a terminal does on Ctrl-C
        late = self.wait_for_pid("late.pid")
        helper.send_signal(signal.SIGTERM)
        self.assertEqual(helper.wait(timeout=10), 130)
        self.assertTrue((self.root / "cleaned").exists())
        self.assertFalse(alive(child))
        self.assertFalse(alive(late))

    def test_an_ignored_hangup_stays_ignored_and_ps_is_optional(self) -> None:
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        started = self.root / "started"

        def interrupt_command() -> None:
            deadline = time.monotonic() + 10
            while not started.exists() and time.monotonic() < deadline:
                time.sleep(0.005)
            os.kill(os.getpid(), signal.SIGHUP)
            time.sleep(0.05)
            os.kill(os.getpid(), signal.SIGTERM)

        command = "sleep 30 & echo $! > child.pid; touch started; wait"
        # Without ps, the helper can stop only COMMAND itself.
        for which, survives in ((shutil.which, False), (lambda _name: None, True)):
            signal.signal(signal.SIGHUP, signal.SIG_IGN)
            started.unlink(missing_ok=True)
            sender = threading.Thread(target=interrupt_command)
            with self.subTest(which=which), patch.object(shutil, "which", which):
                sender.start()
                status, log = self.run_helper(f"exec {LISTENER}", "--", command)
                sender.join()
                self.assertEqual(status, 130, log)
                self.assertEqual(alive(self.wait_for_pid("child.pid")), survives)

    def test_a_signal_just_after_a_start_leaves_nothing_running(self) -> None:
        (self.root / "init.sh").write_text(f"exec {LISTENER}\n")
        popen = subprocess.Popen
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            for target in (1, 2):  # the app, then COMMAND
                started: list[subprocess.Popen[Any]] = []

                def start(*args: Any, **kwargs: Any) -> subprocess.Popen[Any]:  # noqa: ANN401
                    process = popen(*args, **kwargs)
                    if "env" in kwargs:
                        started.append(process)  # noqa: B023
                        self.addCleanup(kill_leftover, process.pid)
                        if len(started) == target:  # noqa: B023
                            os.kill(os.getpid(), sig)  # noqa: B023
                    return process

                signal.signal(signal.SIGINT, signal.default_int_handler)
                signal.signal(signal.SIGHUP, signal.SIG_DFL)
                with (
                    self.subTest(signal=sig.name, after_start=target),
                    patch.object(subprocess, "Popen", start),
                    patch.object(sys, "argv", [str(HELPER), "--", "sleep 30"]),
                    contextlib.chdir(self.root),
                    contextlib.redirect_stderr(io.StringIO()) as log,
                ):
                    try:
                        status = server.main()
                    except KeyboardInterrupt:
                        self.fail("the signal escaped the helper")
                    self.assertEqual(status, 130, log.getvalue())
                    for process in started:
                        self.assertIsNotNone(process.poll())

    def test_the_app_and_the_command_get_normal_signal_handling(self) -> None:
        probe = (
            f"{PYTHON} -c 'from signal import *;"
            " assert getsignal(SIGINT) == default_int_handler;"
            " assert getsignal(SIGTERM) == getsignal(SIGHUP) == SIG_DFL;"
            " assert not pthread_sigmask(SIG_BLOCK, [])'"
        )
        # A handler, unlike an ignored signal, is not passed to the helper.
        signal.signal(signal.SIGINT, signal.default_int_handler)
        signal.signal(signal.SIGHUP, signal.default_int_handler)
        helper = self.start_helper(
            f"{probe} && touch app-ok; exec {LISTENER}",
            "--",
            f"{probe} && test -f app-ok",
        )
        self.assertEqual(helper.wait(timeout=20), 0)

    def test_warns_if_the_app_cannot_be_stopped(self) -> None:
        (self.root / "init.sh").write_text("exec sleep 30\n")
        for error in (PermissionError, None):
            apps: list[int] = []

            def ready(app: subprocess.Popen[bytes], _port: int, _wait: float) -> None:
                apps.append(app.pid)  # noqa: B023
                self.addCleanup(kill_leftover, app.pid)

            with (
                self.subTest(error=error),
                patch.object(server, "wait_until_ready", side_effect=ready),
                patch.object(os, "killpg", side_effect=error),
                patch.object(server.time, "monotonic", side_effect=count(step=3)),
                patch.object(sys, "argv", [str(HELPER), "--", "true"]),
                contextlib.chdir(self.root),
                contextlib.redirect_stderr(io.StringIO()) as log,
            ):
                self.assertEqual(server.main(), 0, log.getvalue())
                self.assertNotIn("app: stopped", log.getvalue())
                self.assertRegex(log.getvalue(), rf"warning: .*PID {apps[0]}\b")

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

    def test_reports_a_command_that_cannot_start(self) -> None:
        (self.root / "plain.txt").write_text("not a program\n")
        for program, expected in (("no-such-program", 127), ("./plain.txt", 126)):
            with self.subTest(program=program):
                status, log = self.run_helper(f"exec {LISTENER}", "--", program, "x")
                self.assertEqual(status, expected, log)
                self.assertIn(f"error: cannot run {program}: ", log)
                self.assertNotIn("Traceback", log)
                self.assertIn("app: stopped", log)
                pid = re.search(r"PID (\d+)", log)
                assert pid is not None
                self.assertFalse(alive(int(pid[1])))

    @unittest.skipUnless(shutil.which("lsof"), "lsof identifies the listener")
    def test_rejects_a_listener_outside_the_app(self) -> None:
        detached = SAMPLES / "detached_server.py"
        status, log = self.run_helper(f'exec {PYTHON} "{detached}"', "--", "touch ran")
        os.kill(int((self.root / "child.pid").read_text()), signal.SIGTERM)
        self.assertEqual(status, 125, log)
        self.assertIn("is not this app", log)
        self.assertFalse((self.root / "ran").exists())

    def test_warns_if_lsof_cannot_confirm_the_listener(self) -> None:
        start = f"exec {LISTENER}"
        with patch.object(shutil, "which", return_value=None):
            status, log = self.run_helper(start, "--", "true")
        self.assertEqual(status, 0, log)
        port = re.search(r"app: port (\d+)", log)
        assert port is not None
        self.assertRegex(log, rf"warning: lsof is missing .* owns port {port[1]}\.")
        if shutil.which("lsof"):
            status, log = self.run_helper(start, "--", "true")
            self.assertEqual(status, 0, log)
            self.assertNotIn("warning", log)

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
