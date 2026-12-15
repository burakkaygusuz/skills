"""Check that a feature list changed only in its passes fields.

Usage: check-feature-list.py [--list PATH] [--base REV | --base-file PATH | --init | --validate]
Exit 0: ok. Exit 1: rule violation. A schema-invalid list under test is a rule violation.
Exit 2: usage or input error. An unreadable or schema-invalid baseline is an input error.
Default: --base HEAD.

Examples:
  check-feature-list.py --base HEAD
  check-feature-list.py --base-file feature_list.before.json
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path


def die(message):
    print(f"error: {message}", file=sys.stderr)
    sys.exit(2)


def load(text, name):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"{name} is not valid JSON: {e}") from e
    except RecursionError as e:
        raise ValueError(f"{name} is nested too deeply") from e
    return data


def schema_errors(entries):
    if not isinstance(entries, list):
        return ["the feature list must be an array"]
    if not entries:
        return ["the feature list must contain at least one entry"]
    errors = []
    for i, e in enumerate(entries):
        if not isinstance(e, dict):
            errors.append(f"entry {i}: not an object")
            continue
        for key in ("category", "description"):
            if not isinstance(e.get(key), str):
                errors.append(f"entry {i}: {key} must be a string")
        steps = e.get("steps")
        if not (
            isinstance(steps, list) and steps and all(isinstance(s, str) for s in steps)
        ):
            errors.append(f"entry {i}: steps must be a non-empty array of strings")
        if not isinstance(e.get("passes"), bool):
            errors.append(f"entry {i}: passes must be true or false")
    return errors


def fixed(entry):
    return {k: v for k, v in entry.items() if k != "passes"}


def change_errors(old, new):
    errors = []
    if len(new) < len(old):
        kept, j = set(), 0
        for i, e in enumerate(old):
            if j < len(new) and fixed(e) == fixed(new[j]):
                kept.add(i)
                j += 1
        if j == len(new):
            return [
                f"removed entry {i}: {e.get('description')}"
                for i, e in enumerate(old)
                if i not in kept
            ]
        errors += [
            f"removed entry {i}: {e.get('description')}"
            for i, e in enumerate(old)
            if i >= len(new)
        ]
    if len(new) > len(old):
        kept, j = set(), 0
        for i, e in enumerate(new):
            if j < len(old) and fixed(e) == fixed(old[j]):
                kept.add(i)
                j += 1
        if j == len(old):
            return [
                f"added entry {i}: {e.get('description')}"
                for i, e in enumerate(new)
                if i not in kept
            ]
        errors += [
            f"added entry {i}: {e.get('description')}"
            for i, e in enumerate(new)
            if i >= len(old)
        ]
    old_fixed = [fixed(e) for e in old]
    for i, n in enumerate(new[: len(old)]):
        if fixed(n) != old_fixed[i]:
            kind = "reordered" if fixed(n) in old_fixed else "edited"
            errors.append(f"{kind} entry {i}: {n.get('description')}")
    return errors


def baseline(args):
    if args.base_file is not None:
        if args.list.samefile(args.base_file):
            raise ValueError("the comparison snapshot must be a separate file")
        return load(args.base_file.read_text(encoding="utf-8"), args.base_file)

    if not args.base or args.base.startswith("-") or ":" in args.base:
        raise ValueError("expected a git revision")
    git = subprocess.run(
        ["git", "cat-file", "blob", f"{args.base}:./{args.list.name}"],
        check=False,
        cwd=args.list.parent,
        capture_output=True,
        encoding="utf-8",
    )
    if git.returncode:
        raise ValueError(
            f"cannot read {args.list} at {args.base}: {git.stderr.strip().rstrip('.')}."
            " Use --base-file PATH with a pre-edit snapshot."
        )
    return load(git.stdout, f"{args.list} at {args.base}")


def main():
    p = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="\n".join(__doc__.splitlines()[2:]),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "--list", type=Path, default="feature_list.json", help="feature list path"
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--base", default="HEAD", help="git revision to compare with")
    mode.add_argument("--base-file", type=Path, help="compare with a pre-edit snapshot")
    mode.add_argument(
        "--init", action="store_true", help="require all passes to start as false"
    )
    mode.add_argument("--validate", action="store_true", help="check schema only")
    args = p.parse_args()

    source = str(args.list)
    try:
        new = load(args.list.read_text(encoding="utf-8"), args.list)
        errors = schema_errors(new)
        if not errors and args.init:
            errors.extend(
                f"entry {i}: passes must start as false"
                for i, e in enumerate(new)
                if e["passes"]
            )
        elif not errors and not args.validate:
            source = "baseline"
            old = baseline(args)
            invalid = schema_errors(old)
            if invalid:
                die(f"baseline: {invalid[0]}")
            errors = change_errors(old, new)
    except (OSError, ValueError) as e:
        die(f"{source}: {e}")
    except RecursionError:
        die(f"{source}: nested too deeply to compare")
    for e in errors:
        print(e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
