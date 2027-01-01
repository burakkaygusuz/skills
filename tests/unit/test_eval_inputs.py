"""Invalid evaluation inputs must stop before any file is copied."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import ablate_context as ablate
from scripts.eval_inputs import load_scenario


class InputTests(unittest.TestCase):
    def test_invalid_manifests_and_fixture_paths_are_rejected(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(ablate, "ROOT", Path(directory)),
        ):
            root = Path(directory)
            workspace = root / "work"
            workspace.mkdir()
            suite = root / "skills/example/evals"
            for name in ("case", "other"):
                folder = suite / "files" / name
                folder.mkdir(parents=True)
                (folder / "one").write_text("one")
            (suite / "files/case/link").symlink_to(
                root / "skills/example/evals/files/other/one"
            )
            for files in (
                ["evals/files/case/../other/one"],
                ["evals/files/case/link"],
                ["evals/files/case/one", "evals/files/other/one"],
                ["evals/files/case/one", "evals/files/case/one"],
                ["evals\\files\\case\\one"],
                ["evals/files/case/missing"],
                ["evals/one"],
            ):
                manifest = {
                    "skill_name": "example",
                    "evals": [{"id": 1, "prompt": "Test", "files": files}],
                }
                (suite / "evals.json").write_text(json.dumps(manifest))
                with self.subTest(files=files), self.assertRaises(ValueError):
                    ablate.prepare("example:1", workspace, git=False)
                self.assertEqual(list(workspace.iterdir()), [])
            case = {"id": 1, "prompt": "Test", "files": []}
            for data, message in (
                ([], "skill name mismatch"),
                ({"skill_name": "other"}, "skill name mismatch"),
                ({"skill_name": "example", "evals": [1]}, "a list of cases"),
                ({"skill_name": "example", "evals": []}, "exactly one case"),
                ({"skill_name": "example", "evals": [case, case]}, "exactly one case"),
                (
                    {"skill_name": "example", "evals": [case | {"prompt": " "}]},
                    "invalid prompt",
                ),
            ):
                (suite / "evals.json").write_text(json.dumps(data))
                with (
                    self.subTest(data=data),
                    self.assertRaisesRegex(ValueError, message),
                ):
                    load_scenario(suite.parent, 1)
