import os
from pathlib import Path


def write_private(path: Path, text: str) -> None:
    """Write a file with mode 0600 (on Windows the profile folder's access rules keep it private, since there chmod
    only sets the read-only flag). The mode os.open gives holds only for a new file, so it is set again, by path:
    os.fchmod is missing on Windows before Python 3.13."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.chmod(path, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(text)


def write_atomic(path: Path, content: str | bytes, mode: int | None = None) -> None:
    """Write through a partial file renamed over the path, so a reader never sees half of it. `mode` is the file's
    permission bits, such as 0o600 for a private file; None leaves them to the umask. Text is written in text mode,
    so its newlines are the platform's."""
    partial = path.with_name(f".{path.name}.partial")
    descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o666 if mode is None else mode)
    if mode is not None:
        os.chmod(partial, mode)  # a partial left by an interrupted write keeps its own mode otherwise
    if isinstance(content, bytes):
        with os.fdopen(descriptor, "wb") as binary:
            binary.write(content)
    else:
        with os.fdopen(descriptor, "w", encoding="utf-8") as text:
            text.write(content)
    partial.replace(path)
