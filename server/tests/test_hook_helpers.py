import importlib.util
import json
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


@pytest.mark.parametrize("plugin_beside_a_server_folder", [False, True])
def test_the_hook_of_an_install_starts_the_server_with_the_ownpast_beside_its_python_without_uv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, plugin_beside_a_server_folder: bool
) -> None:
    module = hook()
    if plugin_beside_a_server_folder:
        (tmp_path / "server").mkdir()
        (tmp_path / "server" / "pyproject.toml").write_text("")
    monkeypatch.setattr(module, "PLUGIN", str(tmp_path / "state" / "connector"))
    monkeypatch.setattr(module, "SERVER", str(tmp_path / "server"))
    monkeypatch.setattr(module.sys, "executable", str(tmp_path / "tool" / "bin" / "python"))
    ran: list[list[str]] = []
    monkeypatch.setattr(
        module.subprocess, "run", lambda argv, **_: ran.append(argv) or subprocess.CompletedProcess(argv, 0)
    )

    assert module.ensure_server() is True
    assert ran == [[str(tmp_path / "tool" / "bin" / "ownpast"), "ensure"]]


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
