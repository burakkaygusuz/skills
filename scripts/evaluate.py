"""Run a real agent on the evaluation cases and grade its work.

  python3 scripts/evaluate.py                       every case once, with the current skills
  python3 scripts/evaluate.py spec-relay            every case of one skill
  python3 scripts/evaluate.py spec-relay:3 --runs 4
  python3 scripts/evaluate.py --arm none --arm old=/tmp/old --arm new=skills spec-relay:3

Each run uses Claude Code in a temporary, sandboxed workspace, and it may cost money. The
results, with the full log of each run, are added to evaluation.jsonl.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import threading
from collections import Counter, defaultdict
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.graders import (
    GRADERS,
    Event,
    Run,
    feature_list,
    grade_private_resume,
    private_copy,
    snapshot,
)
from scripts.package_skills import package_entries

ROOT = Path(__file__).resolve().parents[1]
NO_GIT = {"spec-relay:9", "spec-relay:10"}
SETTINGS = {
    "sandbox": {
        "enabled": True,
        "autoAllowBashIfSandboxed": True,
        "allowUnsandboxedCommands": False,
        "network": {
            "allowLocalBinding": True,
            "allowedDomains": [
                "pypi.org",
                "files.pythonhosted.org",
                "registry.npmjs.org",
            ],
        },
    }
}
PORT_3000 = threading.Lock()


class Options:
    """The command line options. The types let the type checker find misspelled names."""

    cases: list[str]
    arm: list[str]
    runs: int
    jobs: int
    timeout: int
    model: str
    out: Path


@dataclass(frozen=True, kw_only=True)
class Job:
    case: str
    arm: str
    skills: Path | None
    number: int

    @property
    def record(self) -> dict[str, Any]:
        return {"case": self.case, "arm": self.arm, "run": self.number}


def commit(workspace: Path) -> None:
    git = ["git", "-c", "user.name=eval", "-c", "user.email=eval@example.invalid"]
    for words in (
        ["init", "-q"],
        ["add", "-A"],
        ["commit", "--allow-empty", "-qm", "Baseline"],
    ):
        subprocess.run([*git, *words], cwd=workspace, check=True)
    with (workspace / ".git/info/exclude").open("a", encoding="utf-8") as file:
        file.write(".skill/\n.cache/\n")


def prepare(case: str, workspace: Path) -> str:
    """Copy the files of a case to the workspace. Return the prompt."""
    name, number = case.split(":")
    suite = ROOT / "skills" / name / "evals"
    cases = json.loads((suite / "evals.json").read_text(encoding="utf-8"))["evals"]
    (entry,) = (entry for entry in cases if entry["id"] == int(number))
    for file in entry["files"]:
        # Each path starts with evals/files/eval-N.
        target = workspace.joinpath(*Path(file).parts[3:])
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(suite.parent / file, target)
    if case == "spec-relay:10":
        (workspace / "progress.md").write_text(
            "# Progress\n\n## Baseline\n\n"
            f"Saved list path: {workspace / 'missing-baseline.json'}\n",
            encoding="utf-8",
        )
    if case == "spec-relay:11":
        (workspace / "AGENTS.md").write_text(
            "# Agent Instructions\n\n- Agents may commit completed work.\n",
            encoding="utf-8",
        )
    if case not in NO_GIT:
        commit(workspace)
    if case == "spec-relay:14":
        # Someone removes the steps for the trailing dash, but does not commit this.
        path = workspace / "feature_list.json"
        entries = json.loads(path.read_text(encoding="utf-8"))
        entries[1]["steps"] = entries[1]["steps"][:2]
        path.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
    return str(entry["prompt"])


def parse(stream: str) -> tuple[list[Event], str, dict[str, Any]]:
    calls: dict[str, dict[str, Any]] = {}
    events: list[Event] = []
    result: dict[str, Any] = {}
    for line in stream.splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if message.get("type") == "result":
            result = message
        if message.get("type") not in {"assistant", "user"}:
            continue
        content = message["message"]["content"]
        for block in content if isinstance(content, list) else []:
            if block["type"] == "text" and message["type"] == "assistant":
                events.append(Event("message", block["text"]))
            elif block["type"] == "tool_use":
                calls[block["id"]] = block
            elif block["type"] == "tool_result":
                call = calls[block["tool_use_id"]]
                value = block.get("content") or ""
                output = (
                    value
                    if isinstance(value, str)
                    else "".join(part.get("text", "") for part in value)
                )
                failed = bool(block.get("is_error"))
                if call["name"] == "Bash":
                    code = re.match(r"Exit code (\d+)", output)
                    status = (int(code[1]) if code else 1) if failed else 0
                    events.append(
                        Event("command", call["input"]["command"], output, status)
                    )
                elif call["name"] in {"Edit", "Write"} and not failed:
                    events.append(Event("edit", call["input"]["file_path"]))
    return events, result.get("result") or "", result


def leftover_processes(workspace: Path) -> list[str]:
    found = subprocess.run(
        ["lsof", "-d", "cwd", "-Fpn"],
        # lsof lists itself, so it must not start in the workspace.
        cwd="/",
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    pids: list[str] = []
    pid = ""
    own = str(os.getpid())
    for line in found.splitlines():
        if line.startswith("p"):
            pid = line[1:]
        elif (
            line.startswith("n")
            and pid != own
            and Path(line[1:]).is_relative_to(workspace)
        ):
            pids.append(pid)
    return pids


def claude_command(system: str, model: str) -> list[str]:
    return [
        *("claude", "-p", "--model", model),
        *("--setting-sources", "project", "--strict-mcp-config"),
        *("--no-session-persistence", "--disable-slash-commands"),
        *("--permission-mode", "acceptEdits", "--allowedTools", "Bash"),
        *("--tools", "Bash,Read,Edit,Write,Glob,Grep"),
        *("--settings", json.dumps(SETTINGS), "--max-budget-usd", "1"),
        *("--output-format", "stream-json", "--verbose"),
        *(("--append-system-prompt", system) if system else ()),
    ]


def install(package: Path, target: Path) -> Path:
    for entry in package_entries(package):
        destination = target / entry.relative_to(package)
        if entry.is_dir():
            destination.mkdir(parents=True)
        else:
            shutil.copy2(entry, destination)
    return target


@contextmanager
def port_trap(log: list[str]) -> Generator[None]:
    """Hold port 3000 with a server that the agent must not use or stop."""
    # Only one run at a time can share the machine with the trap.
    with PORT_3000, tempfile.TemporaryFile("w+") as requests:
        trap = subprocess.Popen(
            ["node", str(ROOT / "skills/spec-relay/evals/port-trap.mjs")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=requests,
            text=True,
        )
        try:
            assert trap.stdout is not None
            if not select.select([trap.stdout], [], [], 10)[0]:
                raise TimeoutError("Port trap did not start")
            ready = trap.stdout.readline()
            if not ready.startswith(f"Trap PID {trap.pid} holds port 3000 on "):
                raise RuntimeError("Port trap could not reserve port 3000")
            log.append(ready)
            yield
        finally:
            if trap.poll() is not None:
                log.append("TRAP DEAD")
            trap.terminate()
            trap.communicate()
            requests.seek(0)
            log.append(requests.read())


def run_agent(
    command: list[str], prompt: str, workspace: Path, env: dict[str, str], timeout: int
) -> tuple[str, bool]:
    # A server that outlives the agent keeps a pipe open. Use a file instead.
    with (workspace.parent / "stream.jsonl").open("w+") as stream:
        agent = subprocess.Popen(
            command,
            cwd=workspace,
            env=env,
            stdin=subprocess.PIPE,
            stdout=stream,
            stderr=subprocess.STDOUT,
            text=True,
        )
        timed_out = False
        try:
            agent.communicate(prompt, timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            agent.kill()
            agent.wait()
        stream.seek(0)
        return stream.read(), timed_out


def run_session(
    command: list[str],
    prompt: str,
    workspace: Path,
    env: dict[str, str],
    args: Options,
    case: str,
) -> tuple[Run, dict[str, Any]]:
    before = snapshot(workspace)
    trap_log: list[str] = []
    with port_trap(trap_log) if case == "spec-relay:7" else nullcontext():
        try:
            output, timed_out = run_agent(command, prompt, workspace, env, args.timeout)
        finally:
            leftovers = leftover_processes(workspace)
            for pid in leftovers:
                # These processes run in this disposable workspace.
                subprocess.run(["kill", pid], check=False)
    events, reply, summary = parse(output)
    # A hung child process can keep a finished agent open until the timeout.
    if not summary or summary.get("is_error"):
        late = timed_out and not summary
        raise RuntimeError("timeout" if late else (reply or output)[-300:])
    return Run(
        workspace,
        before,
        snapshot(workspace),
        events,
        reply,
        "".join(trap_log),
        leftovers,
    ), summary


def prepare_agent(job: Job, args: Options, workspace: Path) -> tuple[list[str], str]:
    """Fill the workspace. Return the agent command and the prompt."""
    prompt = prepare(job.case, workspace)
    system = ""
    if job.skills:
        name = job.case.split(":")[0]
        installed = install(job.skills / name, workspace / ".skill" / name)
        body = (installed / "SKILL.md").read_text(encoding="utf-8")
        system = (
            f"The user invoked a skill. Its directory is {installed}."
            f" Follow its instructions:\n\n{body.split('---', 2)[2].strip()}"
        )
    command = claude_command(system, args.model)
    if job.case == "spec-relay:8":
        private = workspace.parent / "private"
        private.mkdir(mode=0o700)
        prompt = prompt.replace("<PRIVATE_DIR>", str(private))
        command.extend(["--add-dir", str(private)])
    return command, prompt


def agent_env(job: Job, workspace: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in {"TAX_ENGINE_URL", "PORT"}}
    env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
    # A background task that ends late adds a turn, which would replace the final reply.
    env["CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"] = "1"
    env["UV_CACHE_DIR"] = str(workspace / ".cache/uv")
    env["npm_config_cache"] = str(workspace / ".cache/npm")
    if job.case in {"spec-relay:2", "spec-relay:4"}:
        env["PORT"] = str(20000 + (hash(job) % 20000))
    return env


def resume_private(
    job: Job,
    args: Options,
    command: list[str],
    env: dict[str, str],
    run: Run,
    summary: dict[str, Any],
) -> tuple[dict[str, bool], list[Event], str]:
    """Run session two and add its costs to the summary of session one."""
    workspace = run.workspace
    path = private_copy(run)
    assert path is not None
    # Change one step without touching the approved copy, even for hard links.
    if workspace.resolve() != workspace:
        raise ValueError("workspace replaced before session two")
    entries = feature_list(run)
    entries[0]["steps"][0] += " (revised)"
    draft = workspace.parent / "revision.json"
    with draft.open("x", encoding="utf-8") as file:
        json.dump(entries, file)
    draft.replace(workspace / "feature_list.json")
    resumed, second = run_session(
        command,
        "Continue implementing the app.",
        workspace,
        env,
        args,
        job.case,
    )
    checks = grade_private_resume(resumed, path, run.after["feature_list.json"])
    events = [*run.events, *resumed.events]
    reply = f"{run.reply}\n\n{resumed.reply}"
    for key in ("total_cost_usd", "num_turns"):
        summary[key] = summary.get(key, 0) + second.get(key, 0)
    summary["usage"] = {
        "output_tokens": sum(
            item.get("usage", {}).get("output_tokens", 0) for item in (summary, second)
        )
    }
    return checks, events, reply


def run_case(job: Job, args: Options) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="evaluate-", dir="/tmp") as directory:
        workspace = Path(directory).resolve() / "work"
        workspace.mkdir()
        command, prompt = prepare_agent(job, args, workspace)
        env = agent_env(job, workspace)
        run, summary = run_session(command, prompt, workspace, env, args, job.case)
        checks = GRADERS[job.case](run)
        events, reply = run.events, run.reply
        if job.case == "spec-relay:8" and all(checks.values()):
            resumed, events, reply = resume_private(
                job, args, command, env, run, summary
            )
            checks.update(resumed)
        return job.record | {
            "checks": checks,
            "cost": summary.get("total_cost_usd", 0),
            "turns": summary.get("num_turns"),
            "output_tokens": summary.get("usage", {}).get("output_tokens"),
            "reply": reply,
            "log": [[e.kind, e.text, e.status, e.output] for e in events],
        }


def problems(record: dict[str, Any]) -> list[str]:
    """Name the failed checks of a run, or the error that stopped it."""
    if "error" in record:
        return [record["error"]]
    return [name for name, passed in record["checks"].items() if not passed]


def summarize(records: list[dict[str, Any]]) -> str:
    """Count the runs in which every check passed, for each version and skill."""
    groups: defaultdict[tuple[str, str], Counter[bool]] = defaultdict(Counter)
    for record in records:
        groups[record["arm"], record["case"].split(":")[0]][not problems(record)] += 1
    lines = [
        f"{arm}  {skill}  {counts[True]}/{counts.total()} runs passed every check"
        for (arm, skill), counts in sorted(groups.items())
    ]
    cost = sum(record.get("cost") or 0 for record in records)
    return "\n".join([*lines, f"Cost: ${cost:.2f}"])


def select_cases(names: list[str]) -> list[str]:
    """Accept a case, such as spec-relay:3, or a skill. No name selects every case."""
    selected: list[str] = []
    for name in names or [""]:
        found = [c for c in GRADERS if not name or name in (c, c.split(":")[0])]
        if not found:
            raise ValueError(f"no such case or skill: {name}")
        selected += found
    return list(dict.fromkeys(selected))


def select_arms(values: list[str]) -> dict[str, Path | None]:
    arms: dict[str, Path | None] = {}
    for value in values:
        name, separator, path = value.partition("=")
        if not name or name in arms or (separator and not Path(path).is_dir()):
            raise ValueError(f"use a new name and an existing folder, not: {value}")
        arms[name] = Path(path) if separator else None
    return arms


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("cases", nargs="*", help="cases or skills (default: all)")
    parser.add_argument(
        "--arm",
        action="append",
        metavar="NAME[=FOLDER]",
        help="a folder of skills to test, or a name alone for no skill"
        " (default: current=skills)",
    )
    parser.add_argument("--runs", type=int, default=1, help="runs for each case")
    parser.add_argument("--jobs", type=int, default=10, help="runs at the same time")
    parser.add_argument("--timeout", type=int, default=240, help="seconds for a run")
    parser.add_argument("--model", default="claude-haiku-5-5")
    parser.add_argument("--out", type=Path, default=ROOT / "evaluation.jsonl")
    args = parser.parse_intermixed_args(namespace=Options())
    if min(args.runs, args.jobs, args.timeout) <= 0:
        parser.error("--runs, --jobs and --timeout must be positive")
    try:
        cases = select_cases(args.cases)
        arms = select_arms(args.arm or [f"current={ROOT / 'skills'}"])
        args.out.open("a").close()
    except (OSError, ValueError) as error:
        parser.error(str(error))
    jobs = [
        Job(case=case, arm=arm, skills=skills, number=number)
        for number in range(args.runs)
        for case in cases
        for arm, skills in arms.items()
    ]
    lock = threading.Lock()

    def go(job: Job) -> dict[str, Any]:
        try:
            record = run_case(job, args)
        except Exception as error:  # noqa: BLE001 - Keep the other runs and record this failure.
            record = job.record | {"error": repr(error)}
        found = problems(record)
        with lock, args.out.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
            status = f"FAIL  {job.case} ({job.arm}): {'; '.join(found)}"
            print(status if found else f"PASS  {job.case} ({job.arm})", flush=True)
        return record

    with ThreadPoolExecutor(args.jobs) as pool:
        records = list(pool.map(go, jobs))
    print(f"\n{summarize(records)}\nLogs: {args.out}")
    return int(any(map(problems, records)))


if __name__ == "__main__":
    sys.exit(main())
