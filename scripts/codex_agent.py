"""Run Codex in a sandbox for scripts/ablate_context.py."""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The sandbox blocks Git, the network, and local servers. These cases need none of them.
CASES = (
    "loop-engineering:3",
    "loop-engineering:15",
    "loop-engineering:18",
    "spec-relay:1",
    "spec-relay:9",
    "spec-relay:10",
)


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


def settings(workspace: Path, skill: str | None) -> list[str]:
    paths = {
        ":root": "deny",
        ":minimal": "read",
        **runtime_paths(),
        str(workspace): "write",
        str(workspace / ".agents"): "read",
        str(ROOT): "deny",
    }
    filesystem = ", ".join(
        f"{json.dumps(path, ensure_ascii=False)}={json.dumps(mode)}"
        for path, mode in paths.items()
    )
    instruction = (
        "The sandbox provides node, python3, and sh. npm may be unavailable."
        " Run each check directly in its own tool call so its exit status is clear."
    )
    if skill:
        instruction = (
            f"Read and follow .agents/skills/{skill}/SKILL.md for the user request."
            f" {instruction}"
        )
    values = (
        'default_permissions="skill-eval"',
        f"permissions.skill-eval.filesystem={{{filesystem}}}",
        "permissions.skill-eval.network.enabled=false",
        "project_root_markers=[]",
        'web_search="disabled"',
        "allow_login_shell=false",
        'shell_environment_policy.inherit="core"',
        f"developer_instructions={json.dumps(instruction)}",
        f"log_dir={json.dumps(str(workspace.parent / 'logs'), ensure_ascii=False)}",
    )
    return [word for value in values for word in ("-c", value)]


def command(workspace: Path, skill: str | None, model: str | None) -> list[str]:
    launcher = shutil.which("codex")
    return [
        # macOS can deny execution through a launcher symlink even with file grants.
        str(Path(launcher).resolve()) if launcher else "codex",
        *("-a", "never", "exec", "--strict-config", "--ignore-user-config"),
        *("--no-subagents", "--disable", "multi_agent_v2", "--disable", "apps"),
        *("--disable", "plugins", "--ephemeral", "--skip-git-repo-check", "--json"),
        *("--cd", str(workspace)),
        *settings(workspace, skill),
        *(("--model", model) if model else ()),
        "-",
    ]
