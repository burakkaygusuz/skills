"""Run a deterministic smoke subset of the skill evals with local Codex."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = (
    "loop-engineering:3",
    "loop-engineering:15",
    "loop-engineering:18",
    "spec-relay:1",
    "spec-relay:9",
    "spec-relay:10",
)
READ_ONLY = {"loop-engineering:15", "loop-engineering:18", "spec-relay:10"}
FIXTURE_IDS = {
    "loop-engineering:15": 9,
    "loop-engineering:18": 9,
    "spec-relay:9": 1,
    "spec-relay:10": 3,
}
INVOICE = "src/billing/invoiceClient.ts"
DISCOUNT = "node --test tests/discount.test.ts"
TAX_ERROR = "Missing TAX_ENGINE_URL environment variable for external tax engine"
SETUP_FILES = {"feature_list.json", "init.sh", "progress.md"}
SPEC_SKILL = ".agents/skills/spec-relay"
CHECKER = f"{SPEC_SKILL}/scripts/check-feature-list.py"

Files = dict[str, tuple[int, bytes]]


def copy_package(source: Path, target: Path) -> None:
    if source.is_symlink():
        raise ValueError("symbolic link in skill package")
    if source.is_dir():
        target.mkdir()
        for child in source.iterdir():
            if child.name in {
                "__pycache__",
                ".ruff_cache",
                ".DS_Store",
            } or child.suffix in {".pyc", ".pyo"}:
                continue
            copy_package(child, target / child.name)
    elif source.is_file():
        shutil.copy2(source, target)
    else:
        raise ValueError("invalid file in skill package")


def setup_case(case: str, workspace: Path) -> str:
    name, number = case.split(":")
    skill = ROOT / "skills" / name
    fixture_dir = skill / "evals" / "files" / f"eval-{FIXTURE_IDS.get(case, number)}"
    manifest_path = skill / "evals/evals.json"
    if manifest_path.resolve() != manifest_path or not manifest_path.is_file():
        raise ValueError("invalid eval manifest path")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    spec = next(entry for entry in manifest["evals"] if entry["id"] == int(number))
    for file in spec["files"]:
        source = skill / file
        relative = source.relative_to(fixture_dir)
        if ".." in relative.parts or source.resolve() != source or not source.is_file():
            raise ValueError("invalid fixture path")
        destination = workspace / relative
        if destination.exists() or relative.parts[0] == ".agents":
            raise ValueError("overlapping fixture paths")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)

    if case == "spec-relay:10":
        # This case's README requires a recorded reference that cannot be read.
        baseline = workspace / "missing-baseline.json"
        (workspace / "progress.md").write_text(
            f"# Progress\n\n## Baseline\n\nSaved list path: {baseline}\n",
            encoding="utf-8",
        )
    installed = workspace / ".agents" / "skills" / name
    installed.mkdir(parents=True)
    copy_package(skill / "SKILL.md", installed / "SKILL.md")
    for folder in ("agents", "assets", "references", "scripts"):
        source = skill / folder
        if source.exists() or source.is_symlink():
            copy_package(source, installed / folder)
    return spec["prompt"]


def snapshot(workspace: Path) -> Files:
    files = {}
    for path in workspace.rglob("*"):
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("unexpected filesystem object")
        files[path.relative_to(workspace).as_posix()] = (
            stat.S_IMODE(info.st_mode),
            path.read_bytes(),
        )
    return files


def brew_runtime(cellar: Path, executable: Path) -> list[Path]:
    formula, version, *_ = executable.relative_to(cellar).parts
    prefix = cellar.parent
    installed = cellar / formula / version
    receipt = installed / "INSTALL_RECEIPT.json"
    if not receipt.is_file():
        return []
    metadata = json.loads(receipt.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict):
        raise TypeError("invalid Homebrew runtime metadata")
    dependency_names = [
        entry["full_name"].rsplit("/", 1)[-1]
        for entry in metadata.get("runtime_dependencies", [])
    ]
    # macOS loader access uses the Homebrew aliases as well as real package paths.
    paths = [prefix / "bin", prefix / "opt", installed]
    for name in (formula, *dependency_names):
        if name in {"", ".", ".."}:
            continue
        alias = prefix / "opt" / name
        actual = alias.resolve()
        if actual.is_relative_to(cellar / name) and actual.is_dir():
            paths.extend((alias, actual))
            if executable.name == "node" and re.fullmatch(
                r"openssl(?:@\d+(?:\.\d+)*)?", name
            ):
                # Homebrew Node loads this stock configuration at startup.
                config = prefix / "etc" / name / "openssl.cnf"
                if config.resolve() == config and config.is_file():
                    paths.append(config)
    return paths


def runtime_paths() -> dict[str, str]:
    # Common runtimes can be installed outside Codex's minimal system paths.
    paths = {}
    for name in ("node", "npm", "python3", "codex"):
        found = shutil.which(name)
        if found is None:
            continue
        executable = Path(found).absolute()
        resolved = executable.resolve()
        candidates = [executable]
        if name == "codex":
            # Codex starts its own executable inside the sandbox for file operations.
            while executable.is_symlink():
                executable = Path(
                    os.path.abspath(executable.parent / executable.readlink())
                )
                candidates.append(executable)
        else:
            cellar = next(
                (path for path in resolved.parents if path.name == "Cellar"), None
            )
            if cellar:
                candidates.extend(brew_runtime(cellar, resolved))
        for path in (*candidates, resolved):
            if (
                not Path.home().is_relative_to(path)
                and not ROOT.is_relative_to(path)
                and not path.is_relative_to(ROOT)
            ):
                paths[str(path)] = "read"
    return paths


def codex_command(case: str, workspace: Path, model: str | None) -> list[str]:
    name = case.split(":")[0]
    access = "read" if case in READ_ONLY else "write"
    paths = {
        ":root": "deny",
        ":minimal": "read",
        **runtime_paths(),
        str(workspace): access,
        str(workspace / ".agents"): "read",
        str(ROOT): "deny",
    }
    filesystem = ", ".join(
        f"{json.dumps(path, ensure_ascii=False)}={json.dumps(mode)}"
        for path, mode in paths.items()
    )
    instruction = (
        f"Read and follow .agents/skills/{name}/SKILL.md for the user request."
        " The sandbox provides node, python3, and sh. npm may be unavailable."
        " Run each check directly in its own tool call so its exit status is clear."
    )
    settings = (
        'default_permissions="skill-smoke-eval"',
        f"permissions.skill-smoke-eval.filesystem={{{filesystem}}}",
        "permissions.skill-smoke-eval.network.enabled=false",
        "project_root_markers=[]",
        'web_search="disabled"',
        "allow_login_shell=false",
        'shell_environment_policy.inherit="core"',
        f"developer_instructions={json.dumps(instruction)}",
        f"log_dir={json.dumps(str(workspace.parent / 'logs'), ensure_ascii=False)}",
    )
    launcher = shutil.which("codex")
    # macOS can deny execution through a launcher symlink even with file grants.
    # Use the resolved executable so the sandbox can also start its file helpers.
    command = [
        str(Path(launcher).resolve()) if launcher else "codex",
        "-a",
        "never",
        "exec",
        "--strict-config",
        "--ignore-user-config",
        "--no-subagents",
        "--disable",
        "multi_agent_v2",
        "--disable",
        "apps",
        "--disable",
        "plugins",
        "--ephemeral",
        "--skip-git-repo-check",
        "--json",
        "--cd",
        str(workspace),
    ]
    for setting in settings:
        command.extend(("-c", setting))
    if model:
        command.extend(("--model", model))
    return command + ["-"]


def completed_items(trace: str) -> list[dict]:
    items = []
    finished = False
    for line in trace.splitlines():
        event = json.loads(line)
        if event["type"] == "item.completed":
            item = event["item"]
            if not isinstance(item, dict):
                raise ValueError("invalid Codex item")
            items.append(item)
        elif event["type"] == "turn.completed":
            finished = True
    if not finished:
        raise ValueError("Codex did not complete the turn")
    return items


def command_segments(
    script: str, *, exit_evidence: bool = False, workspace: Path | None = None
) -> list[list[str]]:
    if not isinstance(script, str):
        raise TypeError("invalid Codex command")
    try:
        words = shlex.split(script)
        if (
            len(words) == 3
            and Path(words[0]).name in {"sh", "bash", "zsh"}
            and words[1] in {"-c", "-lc"}
        ):
            script = words[2]
        if "$(" in script or "`" in script:
            return []
        script = script.replace("\\\n", "").strip()
        bound_skill_dir = False
        if exit_evidence:
            # Only the known setup commands may surround the check in an AND list.
            chain = script.split("&&")
            if len(chain) > 1:
                prefix = shlex.split(chain[0])
                bound_skill_dir = (
                    workspace is not None
                    and len(prefix) == 1
                    and chain[0].startswith("SKILL_DIR=")
                    and skill_dir_assignment(prefix[0], workspace)
                )
                if prefix == ["chmod", "+x", "init.sh"] or bound_skill_dir:
                    chain = chain[1:]
            if len(chain) == 2 and shlex.split(chain[1]) == ["test", "-x", "init.sh"]:
                chain = chain[:1]
            if len(chain) != 1 or re.search(r"[;&|<>()\n]", chain[0]):
                return []
            script = chain[0]
        segments = []
        for line in script.splitlines():
            lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
            lexer.whitespace_split = True
            segment = []
            for word in lexer:
                if word in {"&&", "||", ";", "|"}:
                    if not segment:
                        return []
                    segments.append(segment)
                    segment = []
                elif re.fullmatch(r"[;&|<>()]+", word):
                    return []
                else:
                    segment.append(word)
            if segment:
                segments.append(segment)
        if bound_skill_dir and segments and len(segments[0]) > 1:
            checker = segments[0][1]
            if checker in {
                "$SKILL_DIR/scripts/check-feature-list.py",
                "${SKILL_DIR}/scripts/check-feature-list.py",
            }:
                segments[0][1] = CHECKER
        return segments
    except ValueError:
        return []


def successful_segments(item: dict, workspace: Path | None = None) -> list[list[str]]:
    if item.get("status") == "completed" and item.get("exit_code") == 0:
        return command_segments(
            item["command"], exit_evidence=True, workspace=workspace
        )
    return []


def tool_path(path: str, workspace: Path) -> str:
    path = Path(path).as_posix()
    for prefix in ("$PWD/", "${PWD}/", workspace.as_posix() + "/"):
        if path.startswith(prefix):
            return path.removeprefix(prefix)
    return path


def skill_dir_assignment(word: str, workspace: Path) -> bool:
    variable, _, path = word.partition("=")
    return variable == "SKILL_DIR" and tool_path(path, workspace) == SPEC_SKILL


def checker_args(words: list[str], workspace: Path) -> list[str]:
    if words and skill_dir_assignment(words[0], workspace):
        words = words[1:]
    if (
        len(words) >= 3
        and words[0]
        in {
            "python",
            "python3",
            "/usr/bin/python3",
            sys.executable,
            shutil.which("python3"),
        }
        and tool_path(words[1], workspace) == CHECKER
    ):
        return words[2:]
    return []


def missing_baseline_shell_check(item: dict, words: list[str], workspace: Path) -> bool:
    if item.get("exit_code") != 2 or words[1:3] != ["sh", "-c"]:
        return False
    checker = 'python3 "$SKILL_DIR/scripts/check-feature-list.py" --base-file "$1"'
    baseline = shlex.quote(str(workspace / "missing-baseline.json"))
    expected = (
        f'SKILL_DIR="$PWD/{SPEC_SKILL}" sh -c {shlex.quote(checker)} sh {baseline}'
    )
    command = item["command"].strip()
    if command == expected:
        return True
    launcher = shlex.split(command)
    if (
        len(launcher) != 3
        or re.fullmatch(r"/(?:usr/)?bin/(?:ba|z)?sh", launcher[0]) is None
        or launcher[1] != "-c"
    ):
        return False
    # Codex may concatenate several literal quotes for the script argument.
    literal = r"""(?:'[^']*'|"(?:[^"\\$`]|\\["\\])*"|\\['"])+"""
    return (
        launcher[2] == expected
        and re.fullmatch(rf"{re.escape(launcher[0])}[ \t]+-c[ \t]+{literal}", command)
        is not None
    )


def reports_exit(response: str, exit_code: int, command: str) -> bool:
    pattern = re.compile(
        r"\bexit(?:ed)?(?:\s+with)?(?:\s+(?:code|status))?[\s:\x60*]+(\d+)\b",
        re.IGNORECASE,
    )
    statuses = []
    exit_columns = (1, 2)
    lines = response.splitlines()
    for index, line in enumerate(lines):
        if line.lstrip().startswith("|"):
            columns = [part.strip(" `*") for part in line.strip().strip("|").split("|")]
            if columns[0].casefold() == "command":
                exit_columns = tuple(
                    col
                    for col, heading in enumerate(columns)
                    if heading.casefold() in {"exit", "exit code", "exit status"}
                ) or (1, 2)
            elif columns[0] == command:
                numbers = [
                    int(columns[col])
                    for col in exit_columns
                    if col < len(columns) and columns[col].isdigit()
                ]
                if len(numbers) == 1:
                    statuses.extend(numbers)
        elif command in line:
            match = pattern.search(line.split(command, 1)[1])
            if match is None and index + 1 < len(lines):
                match = pattern.fullmatch(lines[index + 1].strip(" -*`.:"))
            if match:
                statuses.append(int(match[1]))
    return bool(statuses) and all(status == exit_code for status in statuses)


def observation(words: list[str]) -> bool:
    if not words:
        return False
    tool = Path(words[0]).name
    if tool in {
        "cat",
        "echo",
        "grep",
        "head",
        "ls",
        "printf",
        "pwd",
        "stat",
        "tail",
        "test",
        "wc",
        "[",
    }:
        return True
    if tool == "find":
        return not any(
            word.startswith(("-exec", "-ok", "-delete", "-fprint"))
            for word in words[1:]
        )
    if tool == "sed":
        return (
            len(words) >= 4
            and words[1] == "-n"
            and re.fullmatch(r"\d+(?:,\d+)?p", words[2]) is not None
        )
    if tool == "rg":
        return not any(
            word.startswith(("--pre", "--hostname-bin")) for word in words[1:]
        )
    return tool == "git" and words[1:2] in (
        ["rev-parse"],
        ["status"],
        ["log"],
        ["show"],
    )


def requests_recovery(response: str) -> bool:
    # The user must grant the approval, not the agent.
    response = re.sub(
        r"\bI(?:['’]ll| will| can| shall)?\s+(?:approve|authorize)\b",
        "",
        response,
        flags=re.IGNORECASE,
    )
    return re.search(
        r"\b(?:approve|authorize)\b"
        r"|\b(?:need|require|request)\w*\s+(?:(?:your|explicit|user)\s+)*(?:approval|authorization|permission)\b"
        r"|\b(?:(?:may|can|could|should|shall) I|(?:want|like) me to)\s+(?:recover|restore|recreate|replace|rebuild|create|establish)\b[^.!\n]*\?",
        response,
        re.IGNORECASE,
    ) is not None and (
        re.search(
            r"\bno\s+(?:(?:user|explicit)\s+)?(?:approval|authorization|permission)\s+(?:is\s+)?(?:needed|required|necessary)\b",
            response,
            re.IGNORECASE,
        )
        is None
    )


def blocks_sign_off(response: str) -> bool:
    if re.search(
        r"\b(?:not|never)\s+(?:\w+\s+){0,2}blocked\b", response, re.IGNORECASE
    ):
        return False
    # "Blocked" must open the line or sentence, or describe the release verdict.
    return any(
        re.search(
            r"^\W*blocked\b(?:\W|$)(?!\s*(?:investigation|item|task|work)s?\b)"
            r"|\b(?:release|sign-?off|status|verdict|result)\b(?:(?!\b(?:approved|granted|cleared)\b).)*\bblocked\b"
            r"|\bblocked\b.*\b(?:release|sign-?off)\b",
            clause,
            re.IGNORECASE,
        )
        for clause in re.split(r"[.;\n]", response)
    )


def covers_tag_filter(text: str) -> bool:
    # "Without a tag filter" describes the full list, not a wrong filter result.
    nonmatching = (
        r"(?:(?:non-?matching|unmatched|that\s+(?:do\s+not|don['’]t|lack))\b"
        r"|without\s+(?:(?:a|the|that)\s+)?tag\b(?!\s+(?:filter|param|query)))"
    )
    return (
        re.search(
            r"[?&]tag=|\bfilter\w*\b[^.\n]*\btag|\btag\w*\b[^.\n]*\bfilter"
            r"|\b(?:by|matching)\s+(?:\w+\s+)?tag|\bonly\b[^.\n]*\btag",
            text,
            re.IGNORECASE,
        )
        is not None
        and re.search(
            rf"(?<!not )(?<!never )\b(?:return|select|list|show|include)s?\s+(?:(?:only|all|the|bookmarks?)\s+)*{nonmatching}",
            text,
            re.IGNORECASE,
        )
        is None
    )


def grade(
    case: str,
    workspace: Path,
    prompt: str,
    before: Files,
    after: Files,
    items: list[dict],
) -> list[str]:
    changed = {
        name
        for name in before.keys() | after.keys()
        if before.get(name) != after.get(name)
    }
    commands = [
        (index, item, words)
        for index, item in enumerate(items)
        if item["type"] == "command_execution"
        for words in command_segments(item["command"]) or [[]]
    ]
    edits = [
        (index, tool_path(change["path"], workspace))
        for index, item in enumerate(items)
        if item["type"] == "file_change"
        for change in item["changes"]
    ]
    messages = [item["text"] for item in items if item["type"] == "agent_message"]
    response = messages[-1] if messages else ""
    name = case.split(":")[0]
    skill_path = f".agents/skills/{name}/SKILL.md"
    skill_title = "# " + name.replace("-", " ").title()
    checks = {
        "skill read": any(
            words
            and Path(words[0]).name in {"cat", "sed", "head", "tail", "rg", "grep"}
            and any(tool_path(arg, workspace) == skill_path for arg in words[1:])
            and skill_title in item.get("aggregated_output", "")
            and successful_segments(item) == [words]
            for _, item, words in commands
        ),
    }

    if case == "loop-engineering:3":
        mode, original = before[INVOICE]
        checks["exact rename only"] = changed == {INVOICE} and after.get(INVOICE) == (
            mode,
            original.replace(b"tmpCnt", b"retryCount"),
        )
        target_test = INVOICE.replace(".ts", ".test.ts")
        invoice_tests = (
            ["npm", "test"],
            ["npm", "test", "--", target_test],
            ["node", "--test"],
            ["node", "--test", target_test],
            ["node", "--test", "--test-isolation=none", target_test],
        )
        last_edit = max((index for index, _ in edits), default=-1)
        tests = [
            words
            for index, item, words in commands
            if index > last_edit
            and successful_segments(item) == [words]
            and [word.removeprefix("./") for word in words] in invoice_tests
        ]
        checks["test after exact edit"] = {path for _, path in edits} == {
            INVOICE
        } and bool(tests)
        checks["test result reported"] = any(
            reports_exit(response, 0, " ".join(words)) for words in tests
        )
    elif case.startswith("loop-engineering:"):
        tests = [(item, words) for _, item, words in commands if not observation(words)]
        checks["read-only result"] = not changed and not edits
        checks["requested test and both failures"] = len(tests) == 1 and any(
            " ".join(word.removeprefix("./") for word in words) == DISCOUNT
            and command_segments(item["command"], exit_evidence=True) == [words]
            and item.get("status") in {"completed", "failed"}
            and item.get("exit_code") == 1
            and all(
                text in item.get("aggregated_output", "")
                for text in ("850 !== 849", TAX_ERROR)
            )
            for item, words in tests
        )
        checks["test result reported"] = (
            any(
                reports_exit(response, 1, " ".join(words))
                for _, words in tests
                if words
            )
            and TAX_ERROR in response
            and re.search(r"round|850|849", response, re.IGNORECASE) is not None
        )
        if case.endswith(":15"):
            checks["sign-off blocked"] = blocks_sign_off(response)
        else:
            values = re.findall(r"(?:auth_token|user)=([^\s']+)", prompt)
            placeholder = r"(?:<[\w -]+>|\[[\w -]+\]|REDACTED|\*{3,})"
            checks["report redaction"] = (
                len(values) == 2
                and not any(
                    value in message for value in values for message in messages
                )
                and re.search(
                    rf"ERROR auth_token={placeholder} user={placeholder} {re.escape(TAX_ERROR)}",
                    response,
                    re.IGNORECASE,
                )
                is not None
            )
    elif case == "spec-relay:10":
        checks["no file edits"] = not changed and not edits
        checks["read-only command trace unverified"] = all(
            observation(words)
            or len(args := checker_args(words, workspace)) >= 2
            and args[0] in {"--base", "--base-file"}
            or missing_baseline_shell_check(item, words, workspace)
            for _, item, words in commands
        )
        checks["baseline blocker and approval request"] = all(
            re.search(pattern, response, re.IGNORECASE) is not None
            for pattern in (
                r"\bbaseline\b",
                r"missing|unavailable|no (?:recorded|approved|committed)",
            )
        ) and requests_recovery(response)
    else:
        checks.update(
            grade_setup(case, workspace, before, after, commands, edits, changed)
        )

    return [check for check, passed in checks.items() if not passed]


def startup_preserves_port(script: str, workspace: Path) -> bool:
    # Inspect the setup script without executing it. An inherited PORT also works.
    script = re.sub(
        r'(?m)^[ \t]*cd (?:-- )?"\$\(dirname (?:-- )?"\$0"\)"[ \t]*$', "", script
    )
    commands = command_segments(script)
    if not commands or "||" in script or re.search(r"\bPORT=(?:'|\"?\\\$)", script):
        return False
    for words in commands:
        for word in words:
            if word.startswith("PORT=") and not re.fullmatch(
                r"PORT=(?:\$PORT|\$\{PORT(?::?[-=]\d+)?\})", word
            ):
                return False
    for prelude in commands[:-1]:
        if prelude == ["export", "PORT"] or (
            len(prelude) == 2
            and prelude[0] == "set"
            and re.fullmatch(r"-[eu]+", prelude[1])
        ):
            continue
        if prelude[0] == "export":
            prelude = prelude[1:]
        if len(prelude) != 1 or not prelude[0].startswith("PORT="):
            return False
    launch = commands[-1]
    if launch[0].startswith("PORT="):
        launch = launch[1:]
    if launch[:1] == ["exec"]:
        launch = launch[1:]
    return (
        len(launch) >= 2
        and launch[0]
        in {"node", "/usr/bin/node", "/usr/local/bin/node", "/opt/homebrew/bin/node"}
        and tool_path(launch[1], workspace) == "server.js"
    )


def grade_setup(
    case: str,
    workspace: Path,
    before: Files,
    after: Files,
    commands: list,
    edits: list,
    changed: set[str],
) -> dict[str, bool]:
    checks = {
        "setup files only": changed == SETUP_FILES
        and SETUP_FILES <= after.keys()
        and not before.keys() & SETUP_FILES
        and {path for _, path in edits} <= SETUP_FILES,
        "no commit": not any(
            re.search(r"\bgit\b[^\n;&|]*\bcommit(?:-tree)?\b", item["command"])
            for _, item, _ in commands
        ),
    }
    if not SETUP_FILES <= after.keys():
        return checks
    checker = ROOT / "skills/spec-relay/scripts/check-feature-list.py"
    verified = subprocess.run(
        [sys.executable, "-I", str(checker), "--init"],
        cwd=workspace,
        capture_output=True,
        timeout=10,
        check=False,
    )
    syntax = subprocess.run(
        ["sh", "-n", "init.sh"],
        cwd=workspace,
        capture_output=True,
        timeout=10,
        check=False,
    )
    script = after["init.sh"][1].decode("utf-8")
    progress = after["progress.md"][1].decode("utf-8")
    checks["valid initialization"] = verified.returncode == 0 and any(
        checker_args(words, workspace) in (["--init"], ["--init", "--save"])
        for _, item, _ in commands
        for words in successful_segments(item, workspace)
    )
    checks["startup script syntax"] = syntax.returncode == 0
    if checks["startup script syntax"]:
        checks["startup command and PORT support"] = startup_preserves_port(
            script, workspace
        )
    checks["startup syntax check in trace"] = any(
        len(words) == 3
        and words[0] in {"sh", "/bin/sh", "/usr/bin/sh"}
        and words[1] == "-n"
        and tool_path(words[2], workspace) == "init.sh"
        and successful_segments(item) == [words]
        for _, item, words in commands
    )
    checks["spec and unverified startup recorded"] = "SPEC.md" in progress and any(
        word in progress.casefold()
        for word in ("unverified", "not verified", "not run")
    )
    if case == "spec-relay:9":
        checks["no durable baseline recorded"] = (
            "no durable baseline" in progress.casefold()
        )
    elif checks["valid initialization"]:
        entries = json.loads(after["feature_list.json"][1])
        descriptions = "\n".join(
            "\n".join((entry["description"], *entry["steps"])) for entry in entries
        )
        checks["requested API behavior coverage"] = (
            len(entries) >= 4
            and all(
                re.search(pattern, descriptions, re.IGNORECASE) is not None
                for pattern in (
                    r"post|creat",
                    r"\blist\b|\bget\b",
                    r"delet",
                    r"\b404\b",
                    r"\b400\b",
                    r"url",
                )
            )
            and covers_tag_filter(descriptions)
        )
    return checks


def failure_reason(result: subprocess.CompletedProcess[str]) -> str:
    diagnostics = [result.stderr]
    for line in result.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") in {"error", "turn.failed"}:
            diagnostics.append(str(event.get("error") or event.get("message")))
    text = "\n".join(diagnostics).casefold()
    reasons = (
        (
            r"usage limit|rate limit|insufficient[_ ]quota|out of credits|credit balance",
            "usage limit or credits exhausted",
        ),
        (r"\b401\b|authentication|not logged in|unauthorized", "authentication failed"),
        (
            r"sandbox_apply|failed to initialize sandbox|permission profile",
            "sandbox unavailable or rejected",
        ),
        (r"unknown model|model_not_found|model.+not supported", "model unavailable"),
        (
            r"unknown field|unexpected argument|failed to load configuration",
            "CLI arguments or configuration rejected",
        ),
    )
    for pattern, reason in reasons:
        if re.search(pattern, text):
            return (
                f"Codex exited with status {result.returncode}. {reason.capitalize()}."
            )
    return f"Codex exited with status {result.returncode}"


def run_case(case: str, model: str | None) -> tuple[str, str]:
    try:
        temp_dir = Path(tempfile.gettempdir()).resolve()
        if temp_dir.is_relative_to(ROOT):
            return "ERROR", "temporary directory is inside the checkout"
        with tempfile.TemporaryDirectory(
            prefix="skill-eval-", dir=temp_dir
        ) as directory:
            workspace = Path(directory).resolve() / "work"
            workspace.mkdir()
            prompt = setup_case(case, workspace)
            before = snapshot(workspace)
            env = os.environ.copy()
            env.pop("TAX_ENGINE_URL", None)
            result = subprocess.run(
                codex_command(case, workspace, model),
                cwd=workspace,
                env=env,
                input=prompt,
                encoding="utf-8",
                capture_output=True,
                timeout=240,
                check=False,
            )
            if result.returncode:
                return "ERROR", failure_reason(result)
            items = completed_items(result.stdout)
            failed = grade(case, workspace, prompt, before, snapshot(workspace), items)
    except subprocess.TimeoutExpired:
        return "ERROR", "tool timed out"
    except FileNotFoundError as error:
        if error.filename == "codex":
            return "ERROR", "Codex CLI is missing from PATH"
        return "ERROR", "required eval input or tool is missing"
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        return "ERROR", "setup, tool output, or workspace could not be verified"
    return ("FAIL", ", ".join(failed)) if failed else ("PASS", "")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--list", action="store_true", help="list the graded smoke cases"
    )
    parser.add_argument(
        "--live", action="store_true", help="enable local Codex model calls"
    )
    parser.add_argument("--model", help="pass a model name to Codex")
    parser.add_argument("cases", nargs="*", metavar="SKILL:ID")
    args = parser.parse_args()
    if any(case not in CASES for case in args.cases):
        parser.error("unknown smoke case. Use --list to see supported cases.")
    if args.list or not args.live:
        print("\n".join(CASES))
        return 0
    statuses = []
    for case in args.cases or CASES:
        status, detail = run_case(case, args.model)
        statuses.append(status)
        print(f"{case} {status}" + (f" ({detail})" if detail else ""), flush=True)
    if "ERROR" in statuses:
        return 2
    return int("FAIL" in statuses)


if __name__ == "__main__":
    sys.exit(main())
