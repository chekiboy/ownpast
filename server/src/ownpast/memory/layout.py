"""The names and modes an identity's memory is laid out with, for every memory module."""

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
