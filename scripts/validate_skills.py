"""Check the rules that connect the skills, the marketplace file and the README.

Run with: python3 scripts/check.py skills
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

# check.py supplies this package.
from skills_ref import validate  # ty: ignore[import-not-found]
from skills_ref.errors import ParseError  # ty: ignore[import-not-found]
from skills_ref.parser import parse_frontmatter  # ty: ignore[import-not-found]

SKILL_DIR = "Replace `SKILL_DIR` with this skill's absolute path in every command."
LINK = re.compile(r"\]\((?!https?://|mailto:|#)([^)\s#]+)")
SCRIPT = re.compile(r"(?:\b(?:python3?|node|sh|bash)\s+(\S*))?\bscripts/([\w.-]+)")
OPTION = re.compile(r"(?<![\w-])--[a-z][\w-]*")


def read_yaml(text: str) -> tuple[dict[str, Any], str]:
    """Return the fields and the text after them. Report invalid YAML as a field."""
    try:
        return parse_frontmatter(text)
    except ParseError as error:
        return {"error": str(error)}, ""


def marketplace_errors(names: list[str], catalog: dict[str, Any]) -> list[str]:
    """Each plugin installs the skill and the agent with its own name."""
    fields = ("name", "skills", "agents")
    actual = [
        {field: plugin.get(field) for field in fields} for plugin in catalog["plugins"]
    ]
    expected = [
        {
            "name": name,
            "skills": [f"./skills/{name}"],
            "agents": [f"./skills/{name}/agents/{name}.md"],
        }
        for name in names
    ]
    return [
        f"marketplace.json: Add this plugin: {json.dumps(plugin)}"
        for plugin in expected
        if plugin not in actual
    ] + [
        f"marketplace.json: Remove or correct this plugin: {json.dumps(plugin)}"
        for plugin in actual
        if plugin not in expected
    ]


def readme_errors(names: list[str], readme: str) -> list[str]:
    return [
        f"README.md: Add '{text}'."
        for name in names
        for text in (
            f"](skills/{name}/",
            f"/plugin install {name}@",
            f"codex plugin add {name}@",
        )
        if text not in readme
    ]


def independence_errors(skill: Path, names: list[str]) -> list[str]:
    """A user can install one skill alone, so no skill can name another."""
    others = [name.replace("-", "[-_ ]*") for name in names if name != skill.name]
    pattern = re.compile(rf"(?i)(?<![\w-])(?:{'|'.join(others)})(?![\w-])")
    return [
        f"{file}:{number}: Remove the name of another skill."
        for file in sorted(skill.rglob("*"))
        if file.suffix in {".json", ".md", ".mjs", ".py", ".yaml"} and others
        for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1)
        if pattern.search(line)
    ]


def text_errors(skill: Path) -> list[str]:
    """Each link, script and option in the text must exist."""
    errors: list[str] = []
    for file in sorted(skill.rglob("*.md")):
        if "evals" in file.relative_to(skill).parts:
            continue
        text = file.read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), 1):
            place = f"{file}:{number}"
            errors += [
                f"{place}: Correct the link to {target}."
                for target in LINK.findall(line)
                if not (file.parent / target).exists()
            ]
            for folder, name in SCRIPT.findall(line):
                script = skill / "scripts" / name
                if folder and folder != '"SKILL_DIR/':
                    errors.append(f'{place}: Write "SKILL_DIR/scripts/{name}".')
                if not script.is_file():
                    # The README of a skill can name a script of this repository.
                    if file.name != "README.md":
                        errors.append(f"{place}: Correct the script name {name}.")
                    continue
                source = script.read_text(encoding="utf-8")
                own = line.split(name, 1)[1].split(" -- ")[0]
                errors += [
                    f"{place}: {name} has no option {option}."
                    for option in OPTION.findall(own)
                    if f'"{option}"' not in source
                ]
        if "SKILL_DIR" in text and SKILL_DIR not in text:
            errors.append(f"{file}: Add this sentence: {SKILL_DIR}")
    return errors


def metadata_errors(skill: Path) -> list[str]:
    """Check the fields that Claude Code, Codex and the release need."""
    name = skill.name
    fields, _ = read_yaml((skill / "SKILL.md").read_text(encoding="utf-8"))
    agent, body = read_yaml((skill / f"agents/{name}.md").read_text(encoding="utf-8"))
    codex, _ = read_yaml(
        f"---\n{(skill / 'agents/openai.yaml').read_text(encoding='utf-8')}\n---\n"
    )
    interface = codex.get("interface", {})
    rules = (
        (fields.get("license"), "SKILL.md: Add a 'license'."),
        (
            re.fullmatch(
                r"\d+\.\d+\.\d+", str(fields.get("metadata", {}).get("version"))
            ),
            "SKILL.md: Set 'metadata.version' to a version such as 1.0.0.",
        ),
        # Claude Code ignores some fields in plugin agents, and a 'tools' list would
        # block browser tools from MCP servers.
        (
            agent.keys() == {"name", "description", "model", "effort", "skills"},
            f"{name}.md: Use only name, description, model, effort and skills.",
        ),
        (
            (agent.get("name"), agent.get("skills")) == (name, [name]),
            f"{name}.md: Set 'name' to {name}, and list only that skill.",
        ),
        (body.strip(), f"{name}.md: Add instructions after the frontmatter."),
        (
            codex.keys() == {"interface"}
            and interface.keys()
            == {"display_name", "short_description", "default_prompt"},
            (
                "openai.yaml: Use 'interface' with display_name, short_description and"
                " default_prompt."
            ),
        ),
        # Codex needs this name to start the skill.
        (
            f"${name} " in str(interface.get("default_prompt")),
            f"openai.yaml: Name ${name} in 'default_prompt'.",
        ),
    )
    return [f"{skill}: {message}" for passed, message in rules if not passed]


def main() -> int:
    skills = sorted(path.parent for path in Path("skills").glob("*/SKILL.md"))
    names = [skill.name for skill in skills]
    catalog = json.loads(Path(".claude-plugin/marketplace.json").read_text())
    errors = marketplace_errors(names, catalog)
    errors += readme_errors(names, Path("README.md").read_text(encoding="utf-8"))
    for skill in skills:
        errors += [f"{skill}: {problem}" for problem in validate(skill)]
        errors += independence_errors(skill, names)
        errors += text_errors(skill)
        errors += metadata_errors(skill)
    print("\n".join(errors))
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
