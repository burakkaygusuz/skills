"""Check that a feature list changed only in its passes fields.

Usage: check_feature_list.py [--list PATH] [--base REV | --base-file PATH | (--init | --validate [--previous-file PATH]) [--save]]
Exit 0: ok. Exit 1: rule violation. A schema-invalid list under test is a rule violation.
Exit 2: usage or input error. An unreadable or schema-invalid baseline is an input error.
Default: --base HEAD.

--save stores a valid list in Git as the approved baseline and prints its ID for --base.
It creates no commit and leaves the index and branches unchanged.

Examples:
  check_feature_list.py --init --save
  check_feature_list.py --base ID
  check_feature_list.py --base-file feature_list.before.json
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import NoReturn, cast

Entry = dict[str, object]


def die(message: str) -> NoReturn:
    print(f"error: {message}", file=sys.stderr)
    sys.exit(2)


def unique_object(pairs: list[tuple[str, object]]) -> Entry:
    obj: Entry = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate key {key!r}")
        obj[key] = value
    return obj


def reject_constant(value: str) -> NoReturn:
    raise ValueError(f"invalid constant {value}")


def check_unicode(data: object) -> None:
    pending = [data]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            pending.extend(value)
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
        elif isinstance(value, str):
            value.encode("utf-8")


def load(text: str, name: str | Path) -> object:
    try:
        data = json.loads(
            text,
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
            parse_float=Decimal,
        )
        check_unicode(data)
        return data
    except UnicodeEncodeError as e:
        raise ValueError(f"{name} is not valid JSON: isolated UTF-16 surrogate") from e
    except ValueError as e:
        raise ValueError(f"{name} is not valid JSON: {e}") from e
    except InvalidOperation as e:
        raise ValueError(f"{name} contains a number outside the supported range") from e
    except RecursionError as e:
        raise ValueError(f"{name} is nested too deeply") from e


def is_nonblank_string(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def schema_errors(entries: object) -> list[str]:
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
            if not is_nonblank_string(e.get(key)):
                errors.append(f"entry {i}: {key} must be a non-blank string")
        steps = e.get("steps")
        if not (
            isinstance(steps, list) and steps and all(map(is_nonblank_string, steps))
        ):
            errors.append(
                f"entry {i}: steps must be a non-empty array of non-blank strings"
            )
        if not isinstance(e.get("passes"), bool):
            errors.append(f"entry {i}: passes must be true or false")
    return errors


def comparable(value: object) -> object:
    if isinstance(value, dict):
        return {key: comparable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [comparable(item) for item in value]
    # Python otherwise considers some distinct JSON scalar types equal.
    return type(value), value


def fixed(entry: Entry) -> object:
    return comparable({k: v for k, v in entry.items() if k != "passes"})


def revision_errors(old: list[Entry], new: list[Entry]) -> list[str]:
    """Match unchanged requirements once each, even after moves or duplication."""
    remaining = [(fixed(e), e["passes"]) for e in old]
    unmatched = []
    for index, entry in enumerate(new):
        key = fixed(entry), entry["passes"]
        if key in remaining:
            remaining.remove(key)
        else:
            unmatched.append((index, key))
    errors = []
    for index, (requirement, passed) in unmatched:
        if (requirement, not passed) in remaining:
            errors.append(f"entry {index}: keep the previous passes flag")
        elif passed:
            errors.append(
                f"entry {index}: new or edited requirements must start as false"
            )
    return errors


def change_errors(old: list[Entry], new: list[Entry]) -> list[str]:
    old_fixed = [fixed(e) for e in old]
    new_fixed = [fixed(e) for e in new]
    errors = []
    if len(new) < len(old):
        kept, j = set(), 0
        for i, e in enumerate(old_fixed):
            if j < len(new) and e == new_fixed[j]:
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
        for i, e in enumerate(new_fixed):
            if j < len(old) and e == old_fixed[j]:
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
    for i, (before, after) in enumerate(zip(old_fixed, new_fixed)):
        if before != after:
            kind = "reordered" if after in old_fixed else "edited"
            errors.append(f"{kind} entry {i}: {new[i].get('description')}")
    return errors


def find_git(project: Path) -> str:
    # Windows searches the current directory before PATH. The project is untrusted.
    git = shutil.which("git")
    if git is None:
        raise ValueError("Git is not available. Use --base-file PATH.")
    if not os.path.isabs(git) or any(
        Path(git).resolve().is_relative_to(root.resolve())
        for root in (Path.cwd(), project)
    ):
        raise ValueError(
            f"{git} is not a trusted Git program."
            " Remove project directories from PATH or use --base-file PATH."
        )
    return git


def run_git(
    path: Path, *command: str, text: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            find_git(path.parent),
            "--no-replace-objects",
            "-c",
            "safe.bareRepository=explicit",
            "-c",
            f"core.hooksPath={os.devnull}",
            *command,
        ],
        check=False,
        cwd=path.parent,
        # A fetch of a missing object can start programs from the repository config.
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""},
        input=text,
        capture_output=True,
        encoding="utf-8",
    )


def baseline(args: argparse.Namespace) -> object:
    if args.base_file is not None:
        if args.list.samefile(args.base_file):
            raise ValueError("the comparison snapshot must be a separate file")
        return load(args.base_file.read_text(encoding="utf-8"), args.base_file)

    if not args.base or args.base.startswith("-") or ":" in args.base:
        raise ValueError("expected a git revision")
    saved = run_git(args.list, "cat-file", "-t", args.base).stdout.strip() == "blob"
    source = args.base if saved else f"{args.base}:./{args.list.name}"
    git = run_git(args.list, "cat-file", "blob", source)
    if git.returncode:
        raise ValueError(
            f"cannot read {args.list} at {args.base}: {git.stderr.strip().rstrip('.')}."
            " Use --base-file PATH with a pre-edit snapshot."
        )
    return load(git.stdout, f"{args.list} at {args.base}")


def save(path: Path, text: str) -> str:
    git = run_git(path, "hash-object", "-w", "--stdin", text=text)
    object_id = git.stdout.strip()
    if git.returncode == 0:
        # The reference protects the object from garbage collection.
        reference = f"refs/spec-relay/{object_id}"
        git = run_git(path, "update-ref", reference, object_id)
    if git.returncode:
        raise ValueError(
            "the list is valid, but Git cannot save it:"
            f" {git.stderr.strip().rstrip('.')}."
            " Use an approved copy outside the project with --base-file PATH."
        )
    return object_id


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="\n".join(__doc__.splitlines()[2:]),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "--list", type=Path, default="feature_list.json", help="feature list path"
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--base", default="HEAD", help="revision or saved ID to compare with"
    )
    mode.add_argument("--base-file", type=Path, help="compare with a pre-edit snapshot")
    mode.add_argument(
        "--init", action="store_true", help="require all passes to start as false"
    )
    mode.add_argument("--validate", action="store_true", help="check schema only")
    p.add_argument(
        "--save", action="store_true", help="save the valid list as the baseline"
    )
    p.add_argument(
        "--previous-file",
        type=Path,
        help="check revised flags against the pre-edit list with --validate",
    )
    args = p.parse_args()
    if args.previous_file is not None:
        if not args.validate:
            p.error("--previous-file needs --validate")
        args.base_file = args.previous_file
    if args.save and not (args.init or args.validate):
        p.error("--save needs --init or --validate")

    source = str(args.list)
    try:
        text = args.list.read_text(encoding="utf-8")
        data = load(text, args.list)
        errors = schema_errors(data)
        new = cast("list[Entry]", data)
        if not errors and args.init:
            errors.extend(
                f"entry {i}: passes must start as false"
                for i, e in enumerate(new)
                if e["passes"]
            )
        elif not errors and (not args.validate or args.previous_file is not None):
            source = "baseline"
            old = baseline(args)
            invalid = schema_errors(old)
            if invalid:
                die(f"baseline: {invalid[0]}")
            compare = revision_errors if args.validate else change_errors
            errors = compare(cast("list[Entry]", old), new)
        if args.save and not errors:
            print(save(args.list, text))
    except (OSError, ValueError) as e:
        die(f"{source}: {e}")
    except RecursionError:
        die(f"{source}: nested too deeply to compare")
    for e in errors:
        print(e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
