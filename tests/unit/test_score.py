import argparse
import unittest
from pathlib import Path

from tests import load_script, run_script

SCRIPT = (
    Path(__file__).resolve().parents[2] / "skills/loop-engineering/scripts/score.py"
)


class ScoreTests(unittest.TestCase):
    def test_weighting_exclusions_and_invalid_scores(self) -> None:
        for args, expected in (
            ("10 10 10 10 10 10 10", "100"),
            ("10 9 8 7 6 5 4", "78.5"),
            ("0 NA 10 NA NA NA NA", "37.5"),
            ("10 ? NA NA NA NA NA", "INCOMPLETE"),
            ("NA NA NA NA NA NA NA", "INCOMPLETE"),
        ):
            with self.subTest(args=args):
                result = run_script(SCRIPT, *args.split())
                self.assertEqual(
                    (result.returncode, result.stdout.strip()), (0, expected)
                )
        for args in (
            "10 10 10 10 10 10",
            *(
                f"10 10 10 10 10 10 {bad}"
                for bad in ("-1", "11", "nan", "inf", "missing")
            ),
        ):
            with self.subTest(args=args):
                self.assertEqual(run_script(SCRIPT, *args.split()).returncode, 2)
        with self.assertRaises(argparse.ArgumentTypeError):
            load_script(SCRIPT).rating("nan")
