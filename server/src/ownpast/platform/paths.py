import os
from pathlib import Path

from ownpast.platform.system import system

APP_NAME = "ownpast"
# the state folder's name before 0.6: an install that has one keeps using it
LEGACY_APP_NAME = "whaat"


def state_dir(instance_suffix: str = "") -> Path:
    legacy = _data_home() / f"{LEGACY_APP_NAME}{instance_suffix}"
    return legacy if legacy.exists() else _data_home() / f"{APP_NAME}{instance_suffix}"


def _data_home() -> Path:
    match system():
        case "macos":
            return Path.home() / "Library" / "Application Support"
        case "windows":
            return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        case _:
            xdg = os.environ.get("XDG_DATA_HOME", "")
            return Path(xdg) if os.path.isabs(xdg) else Path.home() / ".local" / "share"


def make_state_dir(folder: Path) -> None:
    """A new state folder is the owner's only: under `~/.local/share` other users could otherwise read its log and
    list its identities, where on macOS `~/Library` already kept them out."""
    if not folder.exists():
        folder.mkdir(parents=True)
        folder.chmod(0o700)
