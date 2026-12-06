"""The names and modes an identity's memory is laid out with, for every memory module."""

from pathlib import Path

MEMORY_DIR = "memory"
INDEX_NAME = "MEMORY.md"
MEMORY_MAP = "memory-map.md"
PERSONAL_DIR = "personal"
PERSONAL = "personal:"
CORE_DIR = "core"
DIR_MODE = 0o700
FILE_MODE = 0o600
ALL_TYPES = ("feedback", "project", "reference", "user")
HOOK_CAP = 9500  # below Claude Code's 10,000-character cap on one hook's output
INDEX_LINE_LIMIT = 150


def memory_files(directory: Path, recursive: bool = True) -> list[Path]:
    """The `.md` files below `directory`, or only in it, sorted: a folder named like one (`x.md`) is no memory, and
    nothing named with a leading dot, or inside such a folder, counts."""
    found = directory.rglob("*.md") if recursive else directory.glob("*.md")
    return sorted(
        path
        for path in found
        if path.is_file() and not any(part.startswith(".") for part in path.relative_to(directory).parts)
    )
