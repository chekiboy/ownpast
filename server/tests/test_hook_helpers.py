import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from ownpast import config

HOOK = Path(__file__).resolve().parents[2] / "connectors" / "claude_code" / "hooks" / "ownpast_hook.py"


def hook() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ownpast_hook", HOOK)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_hook_starts_the_server_through_uv_not_the_bash_launcher(monkeypatch: pytest.MonkeyPatch) -> None:
    module = hook()
    ran: list[list[str]] = []

    def run(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        ran.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout="/opt/uv/tools\n")

    monkeypatch.setattr(module.subprocess, "run", run)

    assert module.ensure_server() is True
    assert ran == [["uv", "run", "--quiet", "--project", module.SERVER, "ownpast", "ensure"]]
    assert (Path(module.SERVER) / "pyproject.toml").is_file()


def test_the_hook_outside_a_checkout_starts_the_server_through_the_uv_tool_install(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = hook()
    monkeypatch.setattr(module, "SERVER", str(tmp_path / "server"))
    ran: list[list[str]] = []

    def run(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        ran.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout="/opt/uv/tools\n")

    monkeypatch.setattr(module.subprocess, "run", run)

    assert module.ensure_server() is True
    assert ran == [["uv", "tool", "dir"], ["/opt/uv/tools/ownpast/bin/ownpast", "ensure"]]


def test_the_hook_outside_a_checkout_on_windows_runs_the_uv_tool_install_from_its_scripts_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = hook()
    monkeypatch.setattr(module, "SERVER", str(tmp_path / "server"))
    monkeypatch.setattr(module, "WINDOWS", True)
    monkeypatch.setattr(
        module.subprocess, "run", lambda argv, **_: subprocess.CompletedProcess(argv, 0, stdout="/opt/uv/tools\n")
    )

    assert module.ownpast_command() == [os.path.join("/opt/uv/tools", "ownpast", "Scripts", "ownpast")]


def test_the_hook_reads_uvs_tool_folder_without_colour_codes_when_colour_is_forced(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = hook()
    monkeypatch.setattr(module, "SERVER", str(tmp_path / "server"))
    monkeypatch.setenv("FORCE_COLOR", "1")
    monkeypatch.setenv("UV_TOOL_DIR", str(tmp_path / "tools"))

    assert module.ownpast_command() == [str(tmp_path / "tools" / "ownpast" / "bin" / "ownpast")]


def test_the_hook_of_a_plugin_copy_beside_a_server_folder_still_runs_the_uv_tool_install(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = hook()
    (tmp_path / "server").mkdir()
    (tmp_path / "server" / "pyproject.toml").write_text("")
    monkeypatch.setattr(module, "PLUGIN", str(tmp_path / "state" / "connector"))
    monkeypatch.setattr(module, "SERVER", str(tmp_path / "server"))
    monkeypatch.setattr(
        module.subprocess, "run", lambda argv, **_: subprocess.CompletedProcess(argv, 0, stdout="/opt/uv/tools\n")
    )

    assert module.ownpast_command() == ["/opt/uv/tools/ownpast/bin/ownpast"]


@pytest.mark.parametrize(
    ("environ", "in_settings", "token"),
    [
        ({}, {"WHAAT_TOKEN": "old"}, "old"),
        ({}, {"WHAAT_TOKEN": "old", "OWNPAST_TOKEN": "new"}, "new"),
        ({"WHAAT_TOKEN": "old", "OWNPAST_TOKEN": "new"}, {}, "new"),
        ({"WHAAT_TOKEN": "old"}, {"OWNPAST_TOKEN": "new"}, "old"),
    ],
    ids=["old-in-settings", "new-beats-old-in-settings", "new-beats-old-in-env", "env-beats-settings"],
)
def test_the_hooks_read_a_setting_as_the_server_does(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, environ: dict[str, str], in_settings: dict[str, str], token: str
) -> None:
    module = hook()
    (tmp_path / "settings.json").write_text(json.dumps({"env": in_settings}), encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    for name in ("OWNPAST_TOKEN", "WHAAT_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    for name, value in environ.items():
        monkeypatch.setenv(name, value)

    assert module.lookup("TOKEN") == token


GUARD = HOOK.parent / "recall-guard"


@pytest.mark.parametrize(
    ("command", "runs"),
    [
        ("whaat memory open file=x.md", True),
        ("ownpast memory open file=x.md", True),
        ("/opt/plugin/scripts/whaat memory dump dir=acme", True),
        ("/opt/plugin/scripts/ownpast memory dump dir=acme", True),
        ("cat acme/x.md", False),
    ],
)
def test_the_recall_guard_lets_the_cli_through_under_either_name(command: str, runs: bool) -> None:
    sys.path.insert(0, str(HOOK.parent))
    try:
        module = ModuleType("recall_guard")
        module.__file__ = str(GUARD)
        exec(compile(GUARD.read_text(encoding="utf-8"), str(GUARD), "exec"), module.__dict__)
    finally:
        sys.path.remove(str(HOOK.parent))

    assert module.runs_recall(command.split()) is runs


def test_the_hooks_look_for_the_server_where_the_server_listens_and_read_its_setting_names() -> None:
    module = hook()

    assert (
        module.DEFAULT_HOST,
        module.DEFAULT_PORT,
        module.OTHER_INSTANCE_PORT,
        module.LIVE_INSTANCE,
        module.SETTING_PREFIXES,
    ) == (
        config.DEFAULT_HOST,
        config.DEFAULT_PORT,
        config.OTHER_INSTANCE_PORT,
        config.LIVE_INSTANCE,
        config.SETTING_PREFIXES,
    )


def test_the_hooks_name_the_plugin_claude_code_runs_them_for_else_their_own_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLAUDE_PLUGIN_ROOT", str(tmp_path / "state" / "connector"))
    assert str(tmp_path / "state" / "connector" / "scripts" / "ownpast") == hook().CLI

    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT")
    assert str(HOOK.parents[1] / "scripts" / "ownpast") == hook().CLI
