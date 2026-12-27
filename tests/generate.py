"""Random inputs for property tests. A seed reproduces each input."""

import random
from collections.abc import Iterator

TEXT = 'aZ 0"\\/\n\t\u00e9\u2003\U0001f600'


def cases(count: int) -> Iterator[tuple[int, random.Random]]:
    for seed in range(count):
        yield seed, random.Random(seed)


def text(rng: random.Random) -> str:
    return "x" + "".join(rng.choices(TEXT, k=rng.randrange(6)))


def value(rng: random.Random, depth: int = 3) -> object:
    kind = rng.randrange(7 if depth else 5)
    if kind == 5:
        return [value(rng, depth - 1) for _ in range(rng.randrange(4))]
    if kind == 6:
        return {text(rng): value(rng, depth - 1) for _ in range(rng.randrange(4))}
    return (None, rng.random() < 0.5, rng.randrange(3), rng.random(), text(rng))[kind]


def entries(rng: random.Random, low: int = 1, high: int = 6) -> list[dict[str, object]]:
    """Return valid feature list entries with distinct descriptions."""
    return [
        {
            "category": text(rng),
            "description": f"{number} {text(rng)}",
            "steps": [text(rng) for _ in range(rng.randint(1, 3))],
            "passes": rng.random() < 0.5,
            "extra": value(rng),
        }
        for number in range(rng.randint(low, high))
    ]
