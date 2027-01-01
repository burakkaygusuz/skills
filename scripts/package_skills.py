"""Create one installable ZIP for each skill."""

from collections.abc import Iterator
from pathlib import Path
from shutil import copyfileobj
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def package_entries(skill: Path) -> Iterator[Path]:
    """Use the same files for evaluation and release, including nested assets."""

    def visit(entry: Path) -> Iterator[Path]:
        if entry.is_symlink():
            raise ValueError(f"Cannot package symbolic link {entry}")
        if entry.is_file():
            yield entry
            return
        if not entry.is_dir():
            raise ValueError(f"Cannot package special file {entry}")
        yield entry
        for child in sorted(entry.iterdir()):
            if child.name in {
                ".DS_Store",
                ".ruff_cache",
                "__pycache__",
            } or child.suffix in {".pyc", ".pyo"}:
                continue
            if entry == skill and child.name in {"README.md", "evals"}:
                continue
            yield from visit(child)

    yield from visit(skill)


def add_entry(archive: ZipFile, entry: Path, skill: Path) -> None:
    info = ZipInfo.from_file(
        entry, entry.relative_to(skill.parent), strict_timestamps=False
    )
    info.date_time = (1980, 1, 1, 0, 0, 0)
    if entry.is_dir():
        archive.writestr(info, b"")
    else:
        info.compress_type = ZIP_DEFLATED
        with entry.open("rb") as source, archive.open(info, "w") as destination:
            copyfileobj(source, destination)


def package_skills(skills_dir: Path, output_dir: Path) -> None:
    manifests = sorted(skills_dir.glob("*/SKILL.md"))
    if not manifests:
        raise ValueError(f"No skills found in {skills_dir}")

    output_dir.mkdir()
    for manifest in manifests:
        skill = manifest.parent
        with ZipFile(output_dir / f"{skill.name}.zip", "w") as archive:
            for entry in package_entries(skill):
                add_entry(archive, entry, skill)


if __name__ == "__main__":
    package_skills(Path("skills"), Path("dist"))
