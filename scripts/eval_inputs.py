"""Validate evaluation inputs before copying files or starting an agent."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Scenario:
    prompt: str
    files: tuple[tuple[Path, Path], ...]


def load_scenario(skill: Path, number: int) -> Scenario:
    manifest = skill / "evals/evals.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("skill_name") != skill.name:
        raise ValueError(f"{manifest}: skill name mismatch")
    cases = data.get("evals")
    if not isinstance(cases, list) or not all(isinstance(case, dict) for case in cases):
        raise ValueError(f"{manifest}: expected a list of cases")
    matches = [
        case for case in cases if type(case.get("id")) is int and case["id"] == number
    ]
    if len(matches) != 1:
        raise ValueError(f"{manifest}: expected exactly one case with ID {number}")
    prompt, files = matches[0].get("prompt"), matches[0].get("files")
    if not isinstance(prompt, str) or not prompt.strip() or not isinstance(files, list):
        raise ValueError(f"{manifest}: invalid prompt or file list for case {number}")
    sources: dict[Path, Path] = {}
    root = skill.resolve()
    for name in files:
        if not isinstance(name, str) or "\\" in name or "\0" in name:
            raise ValueError(f"{manifest}: invalid fixture path")
        path = Path(name)
        if (
            len(path.parts) < 4
            or path.parts[:2] != ("evals", "files")
            or ".." in path.parts
        ):
            raise ValueError(
                f"{manifest}: expected evals/files/<folder>/<file>, got {name}"
            )
        source = root / path
        target = Path(*path.parts[3:])
        if source.resolve() != source or not source.is_file():
            raise ValueError(f"{manifest}: expected a regular fixture file at {name}")
        if target in sources:
            raise ValueError(f"{manifest}: duplicate destination {target}")
        sources[target] = source
    return Scenario(
        prompt, tuple((source, target) for target, source in sources.items())
    )
