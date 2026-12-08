"""`ownpast-hook <hook> [args…]`: runs one of the Claude Code plugin's hooks from the plugin this package carries.

The hook needs no uv at run time, and it never reads a plugin folder that a refresh may be replacing. It never exits
2, since Claude Code takes that as a block: a hook that fails lets the tool call, the prompt or the compaction go on.
"""

import runpy
import sys

from ownpast.config import CONNECTOR

BLOCKING_EXIT = 2


def main() -> None:
    try:
        hook = str(CONNECTOR / "hooks" / sys.argv[1])
        sys.argv = [hook, *sys.argv[2:]]
        sys.path.insert(0, str(CONNECTOR / "hooks"))
        runpy.run_path(hook, run_name="__main__")
        code: str | int | None = 0
    except SystemExit as stop:
        code = stop.code
    except BaseException as err:
        print(f"ownpast-hook: {err!r}", file=sys.stderr)
        code = 1
    sys.exit(1 if code == BLOCKING_EXIT else code)
