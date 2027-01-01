"""Calculate the evidence-weighted engineering score."""

from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation

WEIGHTS = {
    "correctness": 25,
    "reliability_and_tests": 20,
    "security": 15,
    "maintainability": 15,
    "architecture": 10,
    "performance": 10,
    "documentation_and_usability": 5,
}


def rating(value: str) -> Decimal | str:
    if value in {"NA", "?"}:
        return value
    try:
        number = Decimal(value)
    except InvalidOperation:
        number = Decimal("NaN")
    if not number.is_finite() or not 0 <= number <= 10:
        raise argparse.ArgumentTypeError("expected 0 to 10, NA, or ?")
    return number


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name, weight in WEIGHTS.items():
        parser.add_argument(name, type=rating, help=f"weight {weight}")
    ratings = vars(parser.parse_args())
    total = Decimal(0)
    applicable = 0
    for name, value in ratings.items():
        if value == "?":
            print("INCOMPLETE")
            return
        if value != "NA":
            total += value * WEIGHTS[name]
            applicable += WEIGHTS[name]
    print(10 * total / applicable if applicable else "INCOMPLETE")


if __name__ == "__main__":
    main()
