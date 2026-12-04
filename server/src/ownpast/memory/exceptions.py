class InvalidMemoryPathError(ValueError):
    def __init__(self, path: str, what: str = "a memory path below this identity's memory root") -> None:
        super().__init__(f"{path!r} is not {what}")


class MemoryNotFoundError(LookupError):
    def __init__(self, path: str) -> None:
        super().__init__(f"no memory {path!r}")


class MemoryChangedError(Exception):
    """A save whose base is no longer the file's version: it changed or went in between; nothing was written."""

    def __init__(self, path: str, version: str | None, content: str | None) -> None:
        self.version, self.content = version, content
        if version:
            then = f"it is now version {version}. Put your change into its current text and save again with that base."
        else:
            then = "it was deleted or moved since. Find out where it went before you save it again."
        super().__init__(f"{path!r} changed since the version this save is based on: {then}")


class InvalidMemoryLayerError(InvalidMemoryPathError):
    def __init__(self, path: str) -> None:
        super().__init__(path, 'a memory layer: the root as "", <group>, <group>/<repo>, personal or personal/core')


class MemoryMoveError(ValueError):
    """A move that would overwrite a memory, or name one twice; nothing was moved."""
