class InvalidMemoryPathError(ValueError):
    def __init__(self, path: str, what: str = "a memory path below this identity's memory root") -> None:
        super().__init__(f"{path!r} is not {what}")


class MemoryNotFoundError(LookupError):
    def __init__(self, path: str) -> None:
        super().__init__(f"no memory {path!r}")


class InvalidMemoryLayerError(InvalidMemoryPathError):
    def __init__(self, path: str) -> None:
        super().__init__(path, 'a memory layer: the root as "", <group>, <group>/<repo>, personal or personal/core')


class MemoryMoveError(ValueError):
    """A move that would overwrite a memory, or name one twice; nothing was moved."""
