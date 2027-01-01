"""Validate skills, marketplace parity, and cross-skill independence.

Run with:
  uv run --isolated --no-project --with "skills-ref==0.1.1" python -I scripts/validate_skills.py
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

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
    try:
        data = json.loads(catalog.read_text(encoding="utf-8"))
    except OSError as exc:
        return [(catalog, None, f"Cannot read the marketplace file: {exc}.")]
    except json.JSONDecodeError as exc:
        message = f"Fix the invalid JSON in the marketplace file: {exc.msg}."
        return [(catalog, exc.lineno, message)]
    plugins = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(plugins, list):
        return [(catalog, None, "Add a 'plugins' list to the marketplace file.")]
    expected = {f"./skills/{manifest.parent.name}" for manifest in manifests}
    messages: list[str] = []
    counts: Counter[str] = Counter()
    for plugin in plugins:
        if not isinstance(plugin, dict):
            messages.append("Use an object for each plugin entry.")
            continue
        name, skills = plugin.get("name"), plugin.get("skills")
        has_name = isinstance(name, str) and bool(name.strip())
        label = f"the plugin '{name}'" if has_name else "each plugin"
        if not has_name:
            messages.append("Add a string 'name' to each plugin entry.")
        if not isinstance(skills, list):
            messages.append(f"Add a 'skills' list to {label}.")
            continue
        counts.update(path for path in skills if isinstance(path, str))
        if len(skills) != 1:
            messages.append(f"List exactly one skill in {label}.")
        elif not isinstance(skills[0], str):
            messages.append(f"Use a string skill path in {label}.")
        elif has_name and skills[0] != f"./skills/{name}":
            messages.append(
                f"Rename the plugin '{name}' to '{skills[0].rsplit('/', 1)[-1]}'."
                if skills[0] in expected
                else f"Set the skill path in {label} to './skills/{name}'."
            )
    messages += [
        f"Remove the duplicate entry for {path}."
        for path in sorted(counts)
        if counts[path] > 1
    ]
    messages += [
        f"Add a plugin entry with the skill path {path}."
        for path in sorted(expected - counts.keys())
    ]
    messages += [
        f"Remove the entry for {path}. That skill does not exist."
        for path in sorted(counts.keys() - expected)
    ]
    return [(catalog, None, message) for message in messages]


def check_independence(skills_dir: Path, names: list[str]) -> list[Error]:
    sorted_names = sorted(set(names))
    errors: list[Error] = []
    for name in sorted_names:
        others = [
            re.escape(other).replace(r"\-", "[-_ ]*")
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


_SEMVER_RE = re.compile(r"^(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}$")
_FENCE_RE = re.compile(r"^\s{0,3}(`{3,}(?=[^`]*$)|~{3,})(.*)$")
_INLINE_CODE_RE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
_MD_LINK_RE = re.compile(r"\]\(\s*(<[^<>]*>|(?:[^\s()]|\([^\s()]*\))+)")
_ICON_RE = re.compile(r"^\s*(icon_small|icon_large):\s*(.*)$")


def _strip_yaml_scalar(raw: str) -> str:
    text = raw.strip()
    if len(text) >= 2 and text[0] in {'"', "'"} and text[0] == text[-1]:
        return text[1:-1].strip()
    if text and text[0] in {'"', "'"}:
        quote = text[0]
        end = text.find(quote, 1)
        if end != -1:
            return text[1:end].strip()
    return text.split("#", 1)[0].strip()


def _text(value: object) -> str:
    """Return a scalar as text, or nothing. The library reads every scalar as text."""
    text = value.strip() if isinstance(value, str) else ""
    return "" if text.lower() in {"null", "~"} else text


def _key_line(lines: list[str], *keys: str) -> int:
    """Find the line of a nested key, because the library gives no line numbers."""
    index = start = indent = 0
    for key in keys:
        pattern = re.compile(rf"""[ ]{{{indent}}}(["']?){key}\1\s*:""")
        for index in range(start, len(lines)):
            if pattern.match(lines[index]):
                break
        else:
            return 1
        start = index + 1
        indent = next(
            (
                len(line) - len(line.lstrip(" "))
                for line in lines[start:]
                if line.strip() and not line.lstrip().startswith("#")
            ),
            0,
        )
    return index + 1


def check_frontmatter_standards(manifests: list[Path]) -> list[Error]:
    # Imported here so that the test loader can import this module without the library.
    from skills_ref.errors import ParseError  # ty: ignore[import-not-found]
    from skills_ref.parser import parse_frontmatter  # ty: ignore[import-not-found]

    errors: list[Error] = []
    for manifest in manifests:
        try:
            lines = manifest.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            errors.append((manifest, None, f"Cannot read SKILL.md: {exc}."))
            continue
        if not lines or lines[0].strip() != "---":
            errors.append(
                (
                    manifest,
                    1,
                    "Add YAML frontmatter with 'license' and 'metadata.version' (e.g. \"1.0.0\").",
                )
            )
            continue
        close_index = next(
            (
                index
                for index in range(1, len(lines))
                if lines[index].strip() in {"---", "..."}
            ),
            None,
        )
        if close_index is None:
            errors.append(
                (
                    manifest,
                    1,
                    "Close the YAML frontmatter with '---' and include 'license' and 'metadata.version' (e.g. \"1.0.0\").",
                )
            )
            continue

        block = "\n".join(lines[1:close_index])
        try:
            fields, _ = parse_frontmatter(f"---\n{block}\n---\n")
        except ParseError as exc:
            message = f"Fix the YAML frontmatter: {' '.join(str(exc).split())}"
            errors.append((manifest, 1, message))
            continue
        metadata = fields.get("metadata")
        version = _text(metadata.get("version") if isinstance(metadata, dict) else None)
        head = lines[:close_index]

        if not _text(fields.get("license")):
            errors.append(
                (
                    manifest,
                    _key_line(head, "license"),
                    "Add a non-empty 'license' field to SKILL.md frontmatter.",
                )
            )
        if not version:
            errors.append(
                (
                    manifest,
                    _key_line(head, "metadata", "version"),
                    "Add 'metadata.version' as a semver string (e.g. \"1.0.0\") in SKILL.md frontmatter.",
                )
            )
        elif not _SEMVER_RE.match(version):
            errors.append(
                (
                    manifest,
                    _key_line(head, "metadata", "version"),
                    (
                        "Set 'metadata.version' to a semver string"
                        f" (MAJOR.MINOR.PATCH, e.g. \"1.0.0\"), got '{version}'."
                    ),
                )
            )
    return errors


def agent_markdown(skills_dir: Path) -> list[Path]:
    return [
        *skills_dir.glob("*/SKILL.md"),
        *skills_dir.glob("*/references/**/*.md"),
        *skills_dir.glob("*/assets/**/*.md"),
    ]


def check_markdown_links(
    skills_dir: Path, repo_root: Path | None = None
) -> list[Error]:
    root = (repo_root or skills_dir.resolve().parent).resolve()
    files = sorted([*agent_markdown(skills_dir), *skills_dir.glob("*/README.md")])
    errors: list[Error] = []
    for md_file in files:
        try:
            lines = md_file.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            errors.append((md_file, None, f"Cannot read Markdown file: {exc}."))
            continue
        fence_char = ""
        fence_len = 0
        for line_number, line in enumerate(lines, 1):
            fence_match = _FENCE_RE.match(line)
            if not fence_char:
                if fence_match:
                    fence_char = fence_match.group(1)[0]
                    fence_len = len(fence_match.group(1))
                    continue
            else:
                if (
                    fence_match
                    and fence_match.group(1)[0] == fence_char
                    and len(fence_match.group(1)) >= fence_len
                    and fence_match.group(2).strip() == ""
                ):
                    fence_char = ""
                    fence_len = 0
                continue

            cleaned = _INLINE_CODE_RE.sub("", line)
            for match in _MD_LINK_RE.finditer(cleaned):
                raw = match.group(1)
                target = raw[1:-1].strip() if raw.startswith("<") else raw
                if not target or target.startswith(
                    ("http://", "https://", "mailto:", "#")
                ):
                    continue
                rel = target.split("#", 1)[0].split("?", 1)[0]
                if not rel:
                    continue
                resolved = (md_file.parent / unquote(rel)).resolve()
                if not resolved.is_relative_to(root):
                    errors.append(
                        (
                            md_file,
                            line_number,
                            (
                                f"Fix the relative link '{rel}'."
                                " Link targets must stay inside the repository root."
                            ),
                        )
                    )
                elif not resolved.exists():
                    errors.append(
                        (
                            md_file,
                            line_number,
                            (
                                f"Fix the broken relative link '{rel}'."
                                " The target file does not exist."
                            ),
                        )
                    )
    return errors


def check_readme(manifests: list[Path], readme: Path) -> list[Error]:
    text = readme.read_text(encoding="utf-8")
    return [
        (readme, None, f"Add the skill '{name}' to {place}.")
        for name in (manifest.parent.name for manifest in manifests)
        for place, needle in (
            ("the skill table", f"](skills/{name}/"),
            ("the Claude Code install commands", f"/plugin install {name}@"),
            ("the Codex install commands", f"codex plugin add {name}@"),
        )
        if needle not in text
    ]


# The lookahead reads the rest of the line, so a second script on it also matches.
_SCRIPT_RE = re.compile(
    r"(?<![\w.-])scripts/([\w./-]+\.(?:py|m?js|sh))(?![\w-]|\.\w)(?=([^`\n]*))"
)
# The words after these belong to another command.
_NEXT_COMMAND_RE = re.compile(r"\s(?:--|#|\|\|?|&&)\s|;|\bscripts/")


def script_options(script: Path) -> set[str]:
    """Inspect declarations without importing or executing a skill."""
    source = script.read_text(encoding="utf-8")
    if script.suffix != ".py":
        return set(re.findall(r'"(--[a-z][\w-]*)"', source))
    options: set[str] = set()
    for node in ast.walk(ast.parse(source, filename=str(script))):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr == "ArgumentParser" and not any(
            kw.arg == "add_help"
            and isinstance(kw.value, ast.Constant)
            and kw.value.value is False
            for kw in node.keywords
        ):
            options.add("--help")
        if node.func.attr == "add_argument":
            options.update(
                arg.value
                for arg in node.args
                if isinstance(arg, ast.Constant)
                and isinstance(arg.value, str)
                and arg.value.startswith("--")
            )
    return options


def check_script_references(skills_dir: Path) -> list[Error]:
    """Check that each script and option in the agent text exists."""
    errors: list[Error] = []
    files = agent_markdown(skills_dir)
    options: dict[Path, set[str]] = {}
    for file in sorted(files):
        skill = skills_dir / file.relative_to(skills_dir).parts[0]
        lines = file.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, 1):
            for name, rest in _SCRIPT_RE.findall(line):
                script = skill / "scripts" / name
                if not script.is_file() or not script.resolve().is_relative_to(
                    (skill / "scripts").resolve()
                ):
                    message = f"Fix 'scripts/{name}'. The skill has no such script."
                    errors.append((file, number, message))
                    continue
                own = _NEXT_COMMAND_RE.split(rest)[0]
                if script not in options:
                    try:
                        options[script] = script_options(script)
                    except SyntaxError as exc:
                        errors.append((script, exc.lineno, exc.msg))
                        continue
                errors += [
                    (
                        file,
                        number,
                        f"Fix '{option}'. scripts/{name} has no such option.",
                    )
                    for option in re.findall(r"(?<![\w-])--[a-z][\w-]*", own)
                    if option not in options[script]
                ]
    return errors


def check_openai_yaml_icons(skills_dir: Path) -> list[Error]:
    errors: list[Error] = []
    for yaml_path in sorted(skills_dir.glob("*/agents/openai.yaml")):
        try:
            lines = yaml_path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            errors.append((yaml_path, None, f"Cannot read openai.yaml: {exc}."))
            continue
        skill_dir = yaml_path.parent.parent.resolve()
        for line_number, line in enumerate(lines, 1):
            match = _ICON_RE.match(line)
            if not match:
                continue
            key = match.group(1)
            value = _strip_yaml_scalar(match.group(2))
            if value.lower() in {"", "null", "~"}:
                errors.append(
                    (
                        yaml_path,
                        line_number,
                        (
                            f"Set a valid file path for '{key}' inside"
                            f" '{yaml_path.parent.parent.name}/' or remove the empty field."
                        ),
                    )
                )
                continue
            resolved = (skill_dir / value).resolve()
            if not resolved.is_relative_to(skill_dir):
                errors.append(
                    (
                        yaml_path,
                        line_number,
                        (
                            f"Fix '{key}' path '{value}'."
                            " Icon files must stay inside the skill directory."
                        ),
                    )
                )
            elif not resolved.is_file():
                errors.append(
                    (
                        yaml_path,
                        line_number,
                        (
                            f"Fix '{key}' path '{value}'."
                            " The referenced icon file does not exist."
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
    errors += check_frontmatter_standards(manifests)
    errors += check_markdown_links(skills_dir)
    errors += check_openai_yaml_icons(skills_dir)
    errors += check_readme(manifests, Path("README.md"))
    errors += check_script_references(skills_dir)

    for path, line, message in errors:
        print(format_error(path, message, line, github=args.github))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
