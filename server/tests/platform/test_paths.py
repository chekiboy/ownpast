from pathlib import Path

import pytest

from ownpast.platform import paths


def test_the_state_dir_is_where_the_system_keeps_app_data(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    found = {}
    for kind in ("macos", "linux", "wsl", "windows"):
        monkeypatch.setattr(paths, "system", lambda kind=kind: kind)
        monkeypatch.delenv("XDG_DATA_HOME", raising=False)
        monkeypatch.delenv("APPDATA", raising=False)
        found[kind] = paths.state_dir("-dev")
    monkeypatch.setattr(paths, "system", lambda: "windows")
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    appdata = paths.state_dir()
    monkeypatch.setattr(paths, "system", lambda: "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    xdg = paths.state_dir()
    monkeypatch.setenv("XDG_DATA_HOME", "relative/ignored")
    relative = paths.state_dir()

    assert found == {
        "macos": tmp_path / "Library/Application Support/ownpast-dev",
        "linux": tmp_path / ".local/share/ownpast-dev",
        "wsl": tmp_path / ".local/share/ownpast-dev",
        "windows": tmp_path / "AppData/Roaming/ownpast-dev",
    }
    assert (xdg, relative, appdata) == (
        tmp_path / "xdg/ownpast",
        tmp_path / ".local/share/ownpast",
        tmp_path / "Roaming/ownpast",
    )


def test_a_new_state_dir_is_the_owner_s_only_and_an_existing_one_is_left_as_it_is(tmp_path: Path) -> None:
    new, existing = tmp_path / "a" / "ownpast", tmp_path / "old"
    existing.mkdir(mode=0o755)
    existing.chmod(0o755)

    paths.make_state_dir(new)
    paths.make_state_dir(existing)

    assert (new.stat().st_mode & 0o777, existing.stat().st_mode & 0o777) == (0o700, 0o755)


@pytest.mark.parametrize("suffix", ["", "-dev"])
@pytest.mark.parametrize(
    ("existing", "used"),
    [((), "ownpast"), (("whaat",), "whaat"), (("ownpast",), "ownpast"), (("whaat", "ownpast"), "whaat")],
    ids=["neither", "old-only", "new-only", "both"],
)
def test_an_install_that_has_the_state_dir_under_its_old_name_keeps_using_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, suffix: str, existing: tuple[str, ...], used: str
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(paths, "system", lambda: "macos")
    data = tmp_path / "Library/Application Support"
    for name in existing:
        (data / f"{name}{suffix}").mkdir(parents=True)

    assert paths.state_dir(suffix) == data / f"{used}{suffix}"
