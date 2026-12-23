"""Create one installable ZIP for each skill."""

from pathlib import Path
from shutil import copyfileobj
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def add_entry(archive: ZipFile, entry: Path, skill: Path) -> None:
    if entry.is_symlink():
        raise ValueError(f"Cannot package symbolic link {entry}")
    is_directory = entry.is_dir()
    if not is_directory and not entry.is_file():
        raise ValueError(f"Cannot package special file {entry}")

    info = ZipInfo.from_file(
        entry, entry.relative_to(skill.parent), strict_timestamps=False
    )
    info.date_time = (1980, 1, 1, 0, 0, 0)
    if is_directory:
        archive.writestr(info, b"")
        for child in sorted(entry.iterdir()):
            if child.name in {
                ".DS_Store",
                ".ruff_cache",
                "__pycache__",
            } or child.suffix in {".pyc", ".pyo"}:
                continue
            if entry == skill and child.name in {"README.md", "evals"}:
                continue
            add_entry(archive, child, skill)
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
            add_entry(archive, skill, skill)


if __name__ == "__main__":
    package_skills(Path("skills"), Path("dist"))
