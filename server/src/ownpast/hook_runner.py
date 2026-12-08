"""Runs a plugin hook from this package's connector; a hook's exit 2 becomes 1 and an uncaught error ends with Python's
own 1, so a hook never blocks the session.

An install's plugin copy contributes only its hooks.json: the hook scripts run from the package, not from the copy.
"""

import runpy
import sys

from ownpast.config import CONNECTOR

BLOCKING_EXIT = 2


def main() -> None:
    hooks = CONNECTOR / "hooks"
    hook = str(hooks / sys.argv[1])
    sys.argv = [hook, *sys.argv[2:]]
    sys.path.insert(0, str(hooks))
    try:
        runpy.run_path(hook, run_name="__main__")
    except SystemExit as stop:
        sys.exit(1 if stop.code == BLOCKING_EXIT else stop.code)
