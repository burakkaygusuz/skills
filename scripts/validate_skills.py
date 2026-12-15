"""Validate skills, marketplace parity, and cross-skill independence.

Run with:
  uv run --isolated --no-project --with "skills-ref==0.1.1" python -I scripts/validate_skills.py
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

# Provided at runtime via `uv run --with skills-ref==0.1.1`.
from skills_ref import validate  # ty: ignore[import-not-found]

Error = tuple[Path, int | None, str]


def format_error(
    path: Path, message: str, line: int | None = None, *, github: bool = False
) -> str:
    file = path.as_posix()
    if github:
        file = (
            file.replace("%", "%25")
            .replace("\r", "%0D")
            .replace("\n", "%0A")
            .replace(":", "%3A")
            .replace(",", "%2C")
        )
        msg = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        loc = f"file={file},line={line}" if line is not None else f"file={file}"
        return f"::error {loc}::{msg}"
    return f"{file}:{line}: {message}" if line is not None else f"{file}: {message}"


def check_marketplace(manifests: list[Path], catalog: Path) -> list[Error]:
    data = json.loads(catalog.read_text(encoding="utf-8"))
    listed_paths: list[str] = [
        path for plugin in data["plugins"] for path in plugin["skills"]
    ]
    expected = {f"./skills/{manifest.parent.name}" for manifest in manifests}
    listed = set(listed_paths)
    counts = Counter(listed_paths)

    errors: list[Error] = [
        (catalog, None, f"Remove the duplicate entry for {path}.")
        for path in sorted(p for p, count in counts.items() if count > 1)
    ]
    errors += [
        (catalog, None, f"Add a plugin entry with the skill path {path}.")
        for path in sorted(expected - listed)
    ]
    errors += [
        (catalog, None, f"Remove the entry for {path}. That skill does not exist.")
        for path in sorted(listed - expected)
    ]
    return errors


def check_independence(skills_dir: Path, names: list[str]) -> list[Error]:
    sorted_names = sorted(set(names))
    errors: list[Error] = []
    for name in sorted_names:
        others = [
            re.escape(other).replace(r"\-", "[-_ ]")
            for other in sorted_names
            if other != name
        ]
        if not others:
            continue
        pattern = re.compile(
            rf"(?<![A-Za-z0-9_-])(?:{'|'.join(others)})(?![A-Za-z0-9_-])",
            re.IGNORECASE,
        )
        for file in sorted((skills_dir / name).rglob("*")):
            if not file.is_file():
                continue
            raw = file.read_bytes()
            if b"\x00" in raw:
                continue
            for number, line in enumerate(
                raw.decode("utf-8", errors="replace").splitlines(), 1
            ):
                if match := pattern.search(line):
                    errors.append(
                        (
                            file,
                            number,
                            (
                                f"Remove the reference to the skill '{match.group()}'."
                                " Each skill is independent."
                            ),
                        )
                    )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate skills, marketplace parity, and skill independence."
    )
    parser.add_argument(
        "--github",
        action="store_true",
        default=os.environ.get("GITHUB_ACTIONS") == "true",
        help="Format findings as GitHub Actions error annotations.",
    )
    args = parser.parse_args(argv)

    skills_dir = Path("skills")
    catalog = Path(".claude-plugin/marketplace.json")
    manifests = sorted(skills_dir.glob("*/SKILL.md"))
    names = [manifest.parent.name for manifest in manifests]

    errors: list[Error] = [
        (manifest, None, str(problem))
        for manifest in manifests
        for problem in validate(manifest.parent)
    ]
    errors += check_marketplace(manifests, catalog)
    errors += check_independence(skills_dir, names)

    for path, line, message in errors:
        print(format_error(path, message, line, github=args.github))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
