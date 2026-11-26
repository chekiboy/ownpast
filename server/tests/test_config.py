import json
import os
from pathlib import Path

import pytest

from ownpast.config import (
    SETTING_PREFIXES,
    IdentityConfigError,
    Settings,
    SharedReportsConfigError,
    claude_settings_file,
    load_settings,
)
from ownpast.platform import paths


@pytest.mark.parametrize(
    ("identities", "message"),
    [
        ({"claude": Path("/x/archive"), "second": Path("/x/archive/second")}, "overlap"),
        ({"claude": Path("/x/a"), "second": Path("/x/a")}, "overlap"),
        ({"Claude!": Path("/x/a")}, "must match"),
    ],
)
def test_identities_must_have_valid_ids_and_separate_private_folders(
    identities: dict[str, Path], message: str, tmp_path: Path
) -> None:
    with pytest.raises(IdentityConfigError, match=message):
        Settings(shared_roots={}, identities=identities, state_dir=tmp_path)


def test_a_separate_claude_config_dir_is_read_instead_of_the_home_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_dir = tmp_path / "trial-config"
    config_dir.mkdir()
    (config_dir / "settings.json").write_text('{"env": {"OWNPAST_PORT": "1199"}}', encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config_dir))
    monkeypatch.delenv("OWNPAST_PORT", raising=False)

    assert claude_settings_file() == config_dir / "settings.json"
    assert load_settings().port == 1199


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({}, ("live", 1111, "ownpast.localhost", "ownpast")),
        ({"OWNPAST_INSTANCE": "dev"}, ("dev", 1112, "dev.ownpast.localhost", "ownpast-dev")),
        ({"OWNPAST_INSTANCE": "dev", "OWNPAST_PORT": "1111"}, ("dev", 1111, "dev.ownpast.localhost", "ownpast-dev")),
        ({"WHAAT_INSTANCE": "dev", "WHAAT_PORT": "1111"}, ("dev", 1111, "dev.ownpast.localhost", "ownpast-dev")),
    ],
)
def test_an_instance_gets_its_own_port_name_and_state_dir_unless_overridden(
    env: dict[str, str], expected: tuple[str, int, str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(paths, "system", lambda: "macos")
    for prefix in SETTING_PREFIXES:
        for name in ("INSTANCE", "PORT", "HOSTNAME", "STATE_DIR"):
            monkeypatch.delenv(prefix + name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    settings = load_settings(tmp_path / "no-settings.json")

    assert (settings.instance, settings.port, settings.hostname, settings.state_dir.name) == expected


@pytest.mark.parametrize(
    ("old_folder", "env", "hostname"),
    [
        ("whaat", {}, "whaat.localhost"),
        (None, {}, "ownpast.localhost"),
        ("whaat-dev", {"OWNPAST_INSTANCE": "dev"}, "dev.whaat.localhost"),
        ("whaat", {"OWNPAST_HOSTNAME": "mine.localhost"}, "mine.localhost"),
        (None, {"WHAAT_STATE_DIR": "{tmp}/mine"}, "whaat.localhost"),
        (None, {"OWNPAST_STATE_DIR": "{tmp}/mine"}, "ownpast.localhost"),
        (None, {"WHAAT_STATE_DIR": "{tmp}/mine", "WHAAT_HOSTNAME": "mine.localhost"}, "mine.localhost"),
    ],
)
def test_an_install_from_before_0_6_keeps_its_hostname_unless_one_is_set(
    old_folder: str | None, env: dict[str, str], hostname: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(paths, "system", lambda: "macos")
    for prefix in SETTING_PREFIXES:
        for name in ("INSTANCE", "HOSTNAME", "STATE_DIR"):
            monkeypatch.delenv(prefix + name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value.format(tmp=tmp_path))
    if old_folder:
        (tmp_path / "Library/Application Support" / old_folder).mkdir(parents=True)

    assert load_settings(tmp_path / "no-settings.json").hostname == hostname


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({}, {"claude": Path("/live/archive"), "wHaat": Path("state-dir/identities/wHaat")}),
        ({"OWNPAST_INSTANCE": "dev"}, {"wHaat": Path("state-dir/identities/wHaat")}),
        (
            {"OWNPAST_INSTANCE": "dev", "OWNPAST_IDENTITIES": '{"claude": "/trial/archive"}'},
            {"claude": Path("/trial/archive"), "wHaat": Path("state-dir/identities/wHaat")},
        ),
    ],
    ids=["live", "dev", "dev-with-identities"],
)
def test_ownpast_is_the_default_and_the_live_archive_stays_claudes_while_another_instance_keeps_its_data_inside(
    env: dict[str, str], expected: dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("OWNPAST_INSTANCE", "OWNPAST_IDENTITIES", "OWNPAST_DEFAULT_IDENTITY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CLAUDE_PRIVATE_ARCHIVE", "/live/archive")
    monkeypatch.setenv("OWNPAST_STATE_DIR", str(tmp_path / "state-dir"))
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    settings = load_settings(tmp_path / "no-settings.json")

    assert settings.default_identity == "wHaat"
    assert settings.identities == {
        identity: (tmp_path / folder if not folder.is_absolute() else folder) for identity, folder in expected.items()
    }


def test_two_identities_that_differ_only_in_case_are_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OWNPAST_INSTANCE", "dev")
    monkeypatch.setenv("OWNPAST_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OWNPAST_IDENTITIES", '{"Claude": "/a", "claude": "/b"}')
    with pytest.raises(IdentityConfigError, match="differ only in case"):
        load_settings(tmp_path / "no-settings.json")


OWN_NAMES = ("OWNPAST_LIVE_IDENTITIES", "OWNPAST_SHARED_REPORTS", "OWNPAST_BROWSER")
OLDER_NAMES = ("CLAUDE_PRIVATE_ARCHIVE", "CLAUDE_ARTIFACTS_ROOT", "CLAUDE_FW_STATE_DIR", "CLAUDE_REPORT_BROWSER")


def settings_with(env: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    for name in (*OWN_NAMES, *OLDER_NAMES, "OWNPAST_INSTANCE", "OWNPAST_IDENTITIES", "OWNPAST_DEFAULT_IDENTITY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OWNPAST_STATE_DIR", str(tmp_path / "state-dir"))
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return load_settings(tmp_path / "no-settings.json")


def test_live_identities_name_their_folders_on_the_live_instance_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named = {"OWNPAST_LIVE_IDENTITIES": '{"nova": "/live/nova"}'}

    live = settings_with(named, tmp_path, monkeypatch)
    dev = settings_with({**named, "OWNPAST_INSTANCE": "dev"}, tmp_path, monkeypatch)

    assert live.identities.get("nova") == Path("/live/nova")
    assert "nova" not in dev.identities


def test_the_own_names_win_over_the_older_ones(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = settings_with(
        {
            "OWNPAST_LIVE_IDENTITIES": '{"nova": "/live/nova"}',
            "CLAUDE_PRIVATE_ARCHIVE": "/live/archive",
            "OWNPAST_SHARED_REPORTS": '{"team": {"path": "/shared/team", "dirs": ["reviews"]}}',
            "CLAUDE_ARTIFACTS_ROOT": "/older/artifacts",
            "OWNPAST_BROWSER": "Firefox",
            "CLAUDE_REPORT_BROWSER": "Safari",
        },
        tmp_path,
        monkeypatch,
    )

    assert "claude" not in settings.identities
    assert settings.shared_roots == {"team": Path("/shared/team")}
    assert settings.shared_report_dirs == {"team": ("reviews",)}
    assert settings.browser == "Firefox"


def test_the_older_names_still_work_when_the_own_ones_are_not_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_with(
        {
            "CLAUDE_PRIVATE_ARCHIVE": "/live/archive",
            "CLAUDE_ARTIFACTS_ROOT": "/older/artifacts",
            "CLAUDE_FW_STATE_DIR": "/older/state",
            "CLAUDE_REPORT_BROWSER": "Safari",
        },
        tmp_path,
        monkeypatch,
    )

    assert settings.identities.get("claude") == Path("/live/archive")
    assert settings.shared_roots == {"artifacts": Path("/older/artifacts"), "fw-state": Path("/older/state")}
    assert settings.shared_report_dirs == {"artifacts": ("reviews", "investigations"), "fw-state": ("memory-curation",)}
    assert settings.browser == "Safari"


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        '["/shared/team"]',
        '{"team": "/shared/team"}',
        '{"team": {"path": "/shared/team"}}',
        '{"team": {"path": "/shared/team", "dirs": "reviews"}}',
        '{"Team!": {"path": "/shared/team", "dirs": ["reviews"]}}',
        '{"private-nova": {"path": "/shared/team", "dirs": ["reviews"]}}',
    ],
)
def test_shared_reports_in_another_shape_are_refused(raw: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SharedReportsConfigError):
        settings_with({"OWNPAST_SHARED_REPORTS": raw}, tmp_path, monkeypatch)


def test_the_memory_repo_roots_are_split_with_the_system_s_path_separator(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(os, "pathsep", ";")
    monkeypatch.setenv("MEMORY_REPO_ROOTS", "C:/repos;D:/more")

    settings = load_settings(tmp_path / "no-settings.json")

    assert [root.as_posix() for root in settings.memory_repo_roots] == ["C:/repos", "D:/more"]


@pytest.mark.parametrize(
    ("environ", "in_settings", "port"),
    [
        ({}, {"WHAAT_PORT": "1201"}, 1201),
        ({"WHAAT_PORT": "1201"}, {}, 1201),
        ({}, {"WHAAT_PORT": "1201", "OWNPAST_PORT": "1202"}, 1202),
        ({"WHAAT_PORT": "1201", "OWNPAST_PORT": "1202"}, {}, 1202),
        ({"WHAAT_PORT": "1201"}, {"OWNPAST_PORT": "1202"}, 1201),
    ],
    ids=["old-in-settings", "old-in-env", "new-beats-old-in-settings", "new-beats-old-in-env", "env-beats-settings"],
)
def test_a_setting_under_its_old_name_is_read_and_the_env_still_comes_before_settings_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    environ: dict[str, str],
    in_settings: dict[str, str],
    port: int,
) -> None:
    for prefix in SETTING_PREFIXES:
        monkeypatch.delenv(prefix + "PORT", raising=False)
    for name, value in environ.items():
        monkeypatch.setenv(name, value)
    settings_file = tmp_path / "settings.json"
    settings_file.write_text(json.dumps({"env": in_settings}), encoding="utf-8")

    assert load_settings(settings_file).port == port
