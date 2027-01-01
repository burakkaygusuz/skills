"""Start the app, run a command against it, then stop the app.

Usage: with-server.py [--start SCRIPT] [--port N] [--timeout SECONDS] [-- COMMAND...]

The app and COMMAND receive PORT. COMMAND also receives BASE_URL. A single COMMAND
argument runs in a shell. Without COMMAND, the app runs until this program receives
SIGINT or SIGTERM. The program stops only processes that it started.
Exit status: the status of COMMAND, or 125 if the app did not start correctly.

Example:
  with-server.py -- 'curl -sf "$BASE_URL/health"'
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from typing import NoReturn

START_FAILED = 125


class StartError(Exception):
    pass


def in_use(port: int) -> bool:
    try:
        with socket.create_connection(("localhost", port), timeout=1):
            return True
    except OSError:
        pass
    try:
        with socket.create_server(("127.0.0.1", port)):
            return False
    except OSError:
        return True


def free_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as server:
        return int(server.getsockname()[1])


def listeners(port: int) -> list[int] | None:
    """Return the PIDs that listen on the port, or None if lsof is unavailable."""
    lsof = shutil.which("lsof")
    if lsof is None:
        return None
    found = subprocess.run(
        [lsof, "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
        check=False,
        capture_output=True,
        text=True,
    )
    return [int(pid) for pid in found.stdout.split()] or None


def wait_until_ready(
    app: subprocess.Popen[bytes], port: int, timeout: float
) -> list[int] | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if app.poll() is not None:
            raise StartError(f"the app stopped with exit status {app.returncode}")
        try:
            with socket.create_connection(("localhost", port), timeout=1):
                break
        except OSError:
            time.sleep(0.02)
    else:
        raise StartError(
            f"nothing listens on port {port} after {timeout} seconds."
            " If the app ignores PORT, pass its port with --port"
        )
    pids = listeners(port)
    # The app leads its own process group, so its children share the group.
    for pid in pids or []:
        if os.getpgid(pid) != app.pid:
            raise StartError(f"PID {pid} listens on port {port}, but is not this app")
    return pids


def stop(app: subprocess.Popen[bytes]) -> None:
    for sig, wait in ((signal.SIGTERM, 5), (signal.SIGKILL, 2)):
        try:
            os.killpg(app.pid, sig)
        except (ProcessLookupError, PermissionError):
            break
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            app.poll()
            try:
                os.killpg(app.pid, 0)
            except (ProcessLookupError, PermissionError):
                return
            time.sleep(0.02)


def interrupt(_signum: int, _frame: object) -> NoReturn:
    raise KeyboardInterrupt


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="\n".join(__doc__.splitlines()[2:]),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--start", default="./init.sh", help="script that starts the app")
    p.add_argument("--port", type=int, help="port to use (default: a free port)")
    p.add_argument("--timeout", type=float, default=30, help="seconds to wait")
    p.add_argument("command", nargs="*", help="command to run against the app")
    args = p.parse_args()

    if args.port is not None and not 0 <= args.port <= 65535:
        p.error("--port must be between 0 and 65535")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        p.error("--timeout must be a finite positive number of seconds")
    if args.port and in_use(args.port):
        print(f"error: port {args.port} is in use by another process", file=sys.stderr)
        return START_FAILED
    port = args.port or free_port()
    env = {
        **os.environ,
        "PORT": str(port),
        "BASE_URL": f"http://localhost:{port}",
    }
    signal.signal(signal.SIGTERM, interrupt)
    with tempfile.TemporaryFile("w+", errors="replace") as log:
        app = subprocess.Popen(
            ["sh", args.start],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            pids = wait_until_ready(app, port, args.timeout)
            shown = ", ".join(map(str, pids)) if pids else "unknown (lsof unavailable)"
            print(
                f"app: port {port}, PID {app.pid}, listener PID {shown}",
                file=sys.stderr,
                flush=True,
            )
            if not args.command:
                app.wait()
                raise StartError(f"the app stopped with exit status {app.returncode}")
            command = args.command[0] if len(args.command) == 1 else args.command
            return subprocess.run(
                command, check=False, env=env, shell=isinstance(command, str)
            ).returncode
        except StartError as e:
            log.seek(0)
            print(f"error: {e}\n{log.read()[-2000:]}", file=sys.stderr)
            return START_FAILED
        except KeyboardInterrupt:
            return 130
        finally:
            stop(app)
            print("app: stopped", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
