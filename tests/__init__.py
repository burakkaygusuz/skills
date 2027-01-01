"""Run standalone scripts in the test process, because a new process is slow."""

import contextlib
import importlib.util
import io
import runpy
import subprocess
import sys
import threading
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import patch

START_PROCESS = subprocess.run
# The current directory, the arguments, and the output belong to the whole process.
ONE_SCRIPT = threading.Lock()


def load_script(path: Path) -> ModuleType:
    """Load a script without changing the import path."""
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_script(
    path: Path, *args: str, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Run a script as the main program. Return its exit status and output."""
    out, err = io.StringIO(), io.StringIO()
    status: object = 0
    with (
        ONE_SCRIPT,
        contextlib.chdir(cwd or Path.cwd()),
        patch.object(sys, "argv", [str(path), *args]),
        contextlib.redirect_stdout(out),
        contextlib.redirect_stderr(err),
    ):
        try:
            runpy.run_path(str(path), run_name="__main__")
        except SystemExit as stop:
            status = stop.code or 0
    assert isinstance(status, int), status
    return subprocess.CompletedProcess(
        [str(path), *args], status, out.getvalue(), err.getvalue()
    )


def run_command(
    command: list[str],
    **options: Any,  # noqa: ANN401 - These options belong to subprocess.run.
) -> subprocess.CompletedProcess[Any]:
    """Replace subprocess.run for isolated Python scripts. Start other commands."""
    if command[:2] == [sys.executable, "-I"]:
        return run_script(Path(command[2]), *command[3:], cwd=options["cwd"])
    return START_PROCESS(command, **options)
