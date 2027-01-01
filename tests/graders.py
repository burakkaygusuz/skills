"""Build runs for the grader tests and share the processes that they start."""

import subprocess
import threading
import unittest
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from scripts.ablate_context import Event, Run
from tests import run_command

SKILLS = Path(__file__).resolve().parents[1] / "skills"


def make_run(
    reply: str = "",
    events: Iterable[Event] = (),
    before: dict[str, bytes] | None = None,
    after: dict[str, bytes] | None = None,
    trap_log: str = "",
) -> Run:
    before = before or {}
    after = before if after is None else after
    return Run(Path("/work"), before, after, list(events), reply, trap_log)


def fixture(skill: str, number: int) -> dict[str, bytes]:
    root = SKILLS / skill / "evals/files" / f"eval-{number}"
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


class GraderTestCase(unittest.TestCase):
    """Grade real files, but do not start a process for the same work again."""

    def setUp(self) -> None:
        self.enterContext(patch.object(subprocess, "run", side_effect=run_command))
        pool = self.enterContext(ThreadPoolExecutor(4))
        started: dict[object, Future[subprocess.CompletedProcess[str]]] = {}
        lock = threading.Lock()
        start = Run.node

        def node(
            run: Run, files: dict[str, bytes], *args: str
        ) -> subprocess.CompletedProcess[str]:
            # The code in the fixtures does not read the checkpoint files.
            code = {k: v for k, v in files.items() if ".persistent-agent/" not in k}
            key = (args, frozenset(code.items()))
            with lock:
                if key not in started:
                    started[key] = pool.submit(start, run, files, *args)
            return started[key].result()

        self.enterContext(patch.object(Run, "node", node))
