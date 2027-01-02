"""Each rule must accept a good repository and reject one change to it."""

import json
import sys
import tempfile
import types
import unittest
from importlib.util import find_spec
from pathlib import Path

from tests import run_script

if find_spec("skills_ref") is None:
    # check.py lists the tests without the package, then runs them with it.
    for name, attribute in (
        ("skills_ref", "validate"),
        ("skills_ref.errors", "ParseError"),
        ("skills_ref.parser", "parse_frontmatter"),
    ):
        stub = types.ModuleType(name)
        stub.__dict__[attribute] = Exception
        sys.modules[name] = stub

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/validate_skills.py"
SKILL = """---
name: {0}
description: Do the work.
license: MIT
metadata:
  version: '1.0.0'
---
Replace `SKILL_DIR` with this skill's absolute path in every command.
Run `python3 "SKILL_DIR/scripts/run.py" --save x -- other --flag`. See [notes](notes.md).
"""
AGENT = """---
name: {0}
description: Do it.
model: sonnet
effort: medium
skills:
  - {0}
---
Work.
"""
CODEX = """interface:
  display_name: 'X'
  short_description: 'Y'
  default_prompt: 'Use ${0} to work.'
"""
README = """[{0}](skills/{0}/README.md)
/plugin install {0}@market
codex plugin add {0}@market
"""


def repository(root: Path) -> None:
    plugins = []
    readme = ""
    for name in ("alpha", "beta-two"):
        folder = root / "skills" / name
        for path, text in (
            ("SKILL.md", SKILL),
            ("notes.md", "Notes."),
            ("README.md", "`scripts/check.py` is a script of the repository."),
            ("scripts/run.py", 'parser.add_argument("--save")'),
            (f"agents/{name}.md", AGENT),
            ("agents/openai.yaml", CODEX),
            ("evals/files/eval-1/a.md", "[broken](none.md)"),
        ):
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_text(text.replace("{0}", name))
        plugins.append(
            {
                "name": name,
                "skills": [f"./skills/{name}"],
                "agents": [f"./skills/{name}/agents/{name}.md"],
            }
        )
        readme += README.replace("{0}", name)
    (root / "README.md").write_text(readme)
    (root / ".claude-plugin").mkdir()
    (root / ".claude-plugin/marketplace.json").write_text(
        json.dumps({"plugins": plugins})
    )


class RuleTests(unittest.TestCase):
    def test_the_repository_follows_the_rules(self) -> None:
        result = run_script(SCRIPT, cwd=ROOT)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, ""))

    def test_one_change_breaks_one_rule(self) -> None:
        skill, agent, codex = (
            "skills/alpha/SKILL.md",
            "skills/alpha/agents/alpha.md",
            "skills/alpha/agents/openai.yaml",
        )
        market = ".claude-plugin/marketplace.json"
        for file, old, new, message in (
            (skill, "", "", ""),
            (skill, "description: Do the work.\n", "", "description"),
            (skill, "license: MIT\n", "", "Add a 'license'"),
            (skill, "'1.0.0'", "'1.0'", "Set 'metadata.version'"),
            (skill, "metadata:", "metadata: [", "Set 'metadata.version'"),
            (skill, "notes.md", "none.md", "SKILL.md:9: Correct the link to none.md"),
            (skill, "run.py", "none.py", "Correct the script name none.py"),
            (skill, "--save", "--load", "run.py has no option --load"),
            (skill, '"SKILL_DIR/', '"./', 'Write "SKILL_DIR/scripts/run.py"'),
            (skill, "Replace `SKILL_DIR`", "Use `SKILL_DIR`", "Add this sentence"),
            (skill, "See", "See Beta Two and", "9: Remove the name of another skill"),
            (agent, "name: alpha", "name: beta", "Set 'name' to alpha"),
            (agent, "- alpha", "- other", "list only that skill"),
            (agent, "effort: medium\n", "tools: Read\n", "Use only name"),
            (agent, "Work.", "", "Add instructions"),
            (codex, "$alpha ", "", "Name $alpha"),
            (codex, "display_name", "icon", "Use 'interface'"),
            (market, "skills/alpha", "skills/gone", "Add this plugin"),
            (market, "skills/alpha", "skills/gone", "Remove or correct this plugin"),
            ("README.md", "add alpha@", "add x@", "Add 'codex plugin add alpha@'"),
        ):
            with (
                self.subTest(file=file, new=new),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                repository(root)
                text = (root / file).read_text()
                self.assertIn(old, text)
                (root / file).write_text(text.replace(old, new))
                result = run_script(SCRIPT, cwd=root)
                self.assertEqual(result.returncode, int(bool(message)), result.stdout)
                self.assertIn(message, result.stdout)


if __name__ == "__main__":
    unittest.main()
