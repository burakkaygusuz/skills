#!/usr/bin/env python3
"""Validate a persistent-agent tasks.json file against schema and invariants."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Final, Literal, NoReturn, TypedDict, cast, get_args

Status = Literal["pending", "in_progress", "passed", "blocked"]


class Task(TypedDict):
    id: str
    outcome: str
    depends_on: list[str]
    acceptance: list[str]
    status: Status
    evidence: list[str]
    blocker: str | None


class Checkpoint(TypedDict):
    version: int
    project: str
    goal: str
    tasks: list[Task]


REQUIRED_TOP_LEVEL_KEYS: Final = tuple(Checkpoint.__annotations__)
REQUIRED_TASK_KEYS: Final = tuple(Task.__annotations__)
OPTIONAL_STR_LIST_KEYS: Final[tuple[str, ...]] = ("constraints", "setup")
VALID_STATUSES: Final[frozenset[str]] = frozenset(get_args(Status))
EXPECTED_VERSION: Final[int] = 1


def _is_non_empty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_exact_int(value: object, expected: int) -> bool:
    # bool is a subclass of int in Python; reject booleans explicitly.
    return isinstance(value, int) and not isinstance(value, bool) and value == expected


def _validate_str_list(
    value: object,
    label: str,
    errors: list[str],
    *,
    require_non_empty_items: bool,
) -> list[str] | None:
    if not isinstance(value, list):
        errors.append(f"{label} must be a list of strings")
        return None

    valid_items: list[str] = []
    for idx, item in enumerate(value):
        if not isinstance(item, str):
            errors.append(f"{label}[{idx}] must be a string")
        elif require_non_empty_items and not item.strip():
            errors.append(f"{label}[{idx}] must be a non-empty string")
        else:
            valid_items.append(item)
    return valid_items


def _find_cycle(graph: dict[str, list[str]]) -> list[str] | None:
    # Iterative 3-color DFS: 0 = unvisited, 1 = visiting, 2 = done.
    state: dict[str, int] = {}
    for start in graph:
        if state.get(start, 0) != 0:
            continue

        state[start] = 1
        path: list[str] = [start]
        path_index: dict[str, int] = {start: 0}
        stack: list[tuple[str, int]] = [(start, 0)]

        while stack:
            node, next_idx = stack[-1]
            neighbors = graph.get(node, [])
            if next_idx >= len(neighbors):
                stack.pop()
                path.pop()
                path_index.pop(node)
                state[node] = 2
                continue

            stack[-1] = (node, next_idx + 1)
            neighbor = neighbors[next_idx]
            neighbor_state = state.get(neighbor, 0)
            if neighbor_state == 1:
                cycle_start = path_index[neighbor]
                return [*path[cycle_start:], neighbor]
            if neighbor_state == 0 and neighbor in graph:
                state[neighbor] = 1
                path_index[neighbor] = len(path)
                path.append(neighbor)
                stack.append((neighbor, 0))

    return None


def _validate_task(
    task: object,
    index: int,
    errors: list[str],
    seen_ids: dict[str, int],
) -> tuple[str | None, list[str], str | None]:
    prefix = f"tasks[{index}]"
    if not isinstance(task, dict):
        errors.append(f"{prefix} must be a JSON object")
        return None, [], None

    missing = [key for key in REQUIRED_TASK_KEYS if key not in task]
    if missing:
        errors.append(f"{prefix} is missing required keys: {', '.join(missing)}")

    raw_id = task.get("id")
    task_id: str | None = None
    if "id" in task:
        if not _is_non_empty_str(raw_id):
            errors.append(f"{prefix}.id must be a non-empty string")
        else:
            assert isinstance(raw_id, str)
            task_id = raw_id
            prefix = f"task '{task_id}'"
            if task_id in seen_ids:
                errors.append(
                    f"Duplicate task id '{task_id}' (tasks[{seen_ids[task_id]}] and tasks[{index}])"
                )
            else:
                seen_ids[task_id] = index

    if "outcome" in task and not _is_non_empty_str(task["outcome"]):
        errors.append(f"{prefix}.outcome must be a non-empty string")

    deps: list[str] = []
    if "depends_on" in task:
        parsed_deps = _validate_str_list(
            task["depends_on"],
            f"{prefix}.depends_on",
            errors,
            require_non_empty_items=True,
        )
        if parsed_deps is not None:
            deps = parsed_deps

    if "acceptance" in task:
        _validate_str_list(
            task["acceptance"],
            f"{prefix}.acceptance",
            errors,
            require_non_empty_items=True,
        )
        if task["acceptance"] == []:
            errors.append(f"{prefix}.acceptance must include at least one check")

    evidence: list[str] | None = None
    if "evidence" in task:
        evidence = _validate_str_list(
            task["evidence"],
            f"{prefix}.evidence",
            errors,
            require_non_empty_items=True,
        )

    status: str | None = None
    if "status" in task:
        raw_status = task["status"]
        if not isinstance(raw_status, str) or raw_status not in VALID_STATUSES:
            allowed = ", ".join(sorted(VALID_STATUSES))
            errors.append(f"{prefix}.status must be one of: {allowed}")
        else:
            status = raw_status

    blocker_present = "blocker" in task
    blocker = task.get("blocker")
    if blocker_present and blocker is not None and not _is_non_empty_str(blocker):
        errors.append(f"{prefix}.blocker must be null or a non-empty string")

    if status == "passed" and "evidence" in task:
        if not isinstance(evidence, list) or len(evidence) == 0:
            errors.append(
                f"{prefix} has status 'passed' and must include at least one non-empty evidence entry"
            )
    elif status == "blocked" and blocker_present:
        if not _is_non_empty_str(blocker):
            errors.append(
                f"{prefix} has status 'blocked' and must include a non-empty string blocker"
            )
    elif (
        status in {"in_progress", "pending"} and blocker_present and blocker is not None
    ):
        errors.append(f"{prefix} has status '{status}' and must have blocker: null")

    return task_id, deps, status


def validate_tasks_data(data: object) -> list[str]:
    """Return a list of validation error messages for parsed tasks.json data."""
    errors: list[str] = []

    if not isinstance(data, dict):
        return ["Top-level JSON value must be an object"]

    missing_top = [key for key in REQUIRED_TOP_LEVEL_KEYS if key not in data]
    if missing_top:
        errors.append(f"Missing required top-level fields: {', '.join(missing_top)}")

    if "version" in data and not _is_exact_int(data["version"], EXPECTED_VERSION):
        errors.append(f"version must be integer {EXPECTED_VERSION}")

    if "project" in data and not _is_non_empty_str(data["project"]):
        errors.append("project must be a non-empty string")

    if "goal" in data and not _is_non_empty_str(data["goal"]):
        errors.append("goal must be a non-empty string")

    for opt_key in OPTIONAL_STR_LIST_KEYS:
        if opt_key in data:
            _validate_str_list(
                data[opt_key],
                opt_key,
                errors,
                require_non_empty_items=False,
            )

    if "baseline" in data and not isinstance(data["baseline"], str):
        errors.append("baseline must be a string")

    if "tasks" not in data:
        return errors

    raw_tasks = data["tasks"]
    if not isinstance(raw_tasks, list):
        errors.append("tasks must be a list of task objects")
        return errors

    seen_ids: dict[str, int] = {}
    graph: dict[str, list[str]] = {}
    statuses: dict[str, str | None] = {}
    all_deps: list[tuple[str, list[str], str | None]] = []
    in_progress_ids: list[str] = []

    for index, raw_task in enumerate(raw_tasks):
        task_id, deps, status = _validate_task(raw_task, index, errors, seen_ids)
        label = f"task '{task_id}'" if task_id is not None else f"tasks[{index}]"
        if task_id is not None and task_id not in graph:
            graph[task_id] = deps
            statuses[task_id] = status
        all_deps.append((label, deps, status))
        if status == "in_progress":
            in_progress_ids.append(
                task_id if task_id is not None else f"tasks[{index}]"
            )

    if len(in_progress_ids) > 1:
        errors.append(
            f"At most one task may be 'in_progress' (found {len(in_progress_ids)}: "
            f"{', '.join(in_progress_ids)})"
        )

    known_ids = set(seen_ids)
    for label, deps, status in all_deps:
        for dep_id in dict.fromkeys(deps):
            if dep_id not in known_ids:
                errors.append(
                    f"{label}.depends_on references unknown task id '{dep_id}'"
                )
            # An invalid dependency status (None) is already reported.
            elif status == "in_progress" and statuses[dep_id] not in {"passed", None}:
                errors.append(
                    f"{label} has status 'in_progress' but its dependency '{dep_id}' "
                    f"has status '{statuses[dep_id]}', not 'passed'"
                )

    cycle = _find_cycle(graph)
    if cycle is not None:
        errors.append(f"Dependency graph contains a cycle: {' -> '.join(cycle)}")

    return errors


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate field {key!r}")
        result[key] = value
    return result


def _invalid_constant(value: str) -> NoReturn:
    raise ValueError(f"invalid JSON constant {value}")


def _parse_checkpoint(text: str, path: Path) -> tuple[Checkpoint | None, list[str]]:
    try:
        data: object = json.loads(
            text, object_pairs_hook=_unique_fields, parse_constant=_invalid_constant
        )
    except json.JSONDecodeError as exc:
        return None, [
            f"Invalid JSON in {path}: {exc.msg} (line {exc.lineno}, column {exc.colno})"
        ]
    except (ValueError, RecursionError) as exc:
        return None, [f"Invalid JSON in {path}: {exc}"]
    errors = validate_tasks_data(data)
    if errors:
        return None, errors
    return cast(Checkpoint, data), []


def validate_tasks_file(path: Path) -> list[str]:
    """Read, parse, and validate a tasks.json file at path."""
    if not path.exists():
        return [f"File not found: {path}"]
    if not path.is_file():
        return [f"Path is not a file: {path}"]

    try:
        raw_text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        return [f"File is not valid UTF-8: {path} ({exc})"]
    except OSError as exc:
        return [f"Cannot read file: {path} ({exc})"]

    return _parse_checkpoint(raw_text, path)[1]


def _check_scope(old: Checkpoint, new: Checkpoint, approved: bool) -> list[str]:
    """Old evidence says nothing about new checks, so new or changed tasks need none."""
    before = {task["id"]: task["acceptance"] for task in old["tasks"]}
    after = {task["id"]: task["acceptance"] for task in new["tasks"]}
    if not approved and any(after.get(key) != before[key] for key in before):
        return [
            "Task removed or acceptance changed without a scope change. Restore it, or"
            " ask the user to approve the change and then add --scope-change"
        ]
    return [
        f"task '{task['id']}' has new or changed checks. Move any evidence to"
        " progress.md, set the task to 'pending' and save. Then verify it"
        for task in new["tasks"]
        if before.get(task["id"]) != task["acceptance"]
        and (task["status"] == "passed" or task["evidence"])
    ]


def save_tasks(candidate: Path, *, scope_change: bool = False) -> list[str]:
    """Install exactly the validated bytes under the single-writer contract."""
    target = candidate.parent / "tasks.json"
    try:
        if candidate == target or candidate.is_symlink() or not candidate.is_file():
            return ["Use a separate regular file beside tasks.json"]
        content = candidate.read_bytes()
        new, errors = _parse_checkpoint(content.decode("utf-8"), candidate)
        if new is None:
            return errors
        if target.is_symlink():
            return ["Refusing to replace a symlink"]
        if target.exists():
            if not target.is_file() or candidate.samefile(target):
                return ["Expected a separate regular checkpoint file"]
            old, _ = _parse_checkpoint(target.read_text(encoding="utf-8"), target)
            if old is None:
                return [
                    "The existing tasks.json is invalid. Rename it to keep a copy, then save again"
                ]
            if old["project"] != new["project"] or old["goal"] != new["goal"]:
                return ["Project or goal differs from the saved checkpoint"]
            errors = _check_scope(old, new, scope_change)
            if errors:
                return errors
        with tempfile.TemporaryDirectory(dir=target.parent) as directory:
            temporary = Path(directory) / target.name
            temporary.write_bytes(content)
            temporary.chmod(0o600)
            temporary.replace(target)
    except (OSError, ValueError, RecursionError) as exc:
        return [f"Cannot save checkpoint: {exc}"]
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a persistent-agent tasks.json checkpoint file."
    )
    parser.add_argument("path", type=Path, help="Path to tasks.json")
    parser.add_argument(
        "--save",
        action="store_true",
        help="Validate a draft, then replace tasks.json in the same folder with it",
    )
    parser.add_argument(
        "--scope-change",
        action="store_true",
        help="Allow user-approved task removals or acceptance changes with --save",
    )
    args = parser.parse_args(argv)
    if args.scope_change and not args.save:
        parser.error("--scope-change needs --save")

    errors = (
        save_tasks(args.path, scope_change=args.scope_change)
        if args.save
        else validate_tasks_file(args.path)
    )
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print(f"OK: {args.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
