import contextlib
import json
import os
import stat
import subprocess
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from ownpast import agent
from ownpast.agent import (
    CONNECTOR,
    RECALL_RULE,
    ClaudeMdUnusableError,
    add_connector,
    add_recall_rule,
    check_claude_md,
    launch_for,
    plugin_dir,
    plugin_problem,
    refresh_plugin,
    with_connector,
)
from ownpast.cli import main as cli
from ownpast.cli.main import _connect_token, identity_settings_file
from ownpast.config import Settings
from ownpast.git import GitCommitter
from ownpast.identities.registry import IdentityRegistry
from ownpast.main import create_app
from ownpast.security import load_or_create_token


def test_the_connector_joins_the_other_plugin_folders_once_and_last() -> None:
    joined = with_connector(os.pathsep.join(["/opt/one", "/opt/two"]), CONNECTOR)

    assert joined.split(os.pathsep) == ["/opt/one", "/opt/two", str(CONNECTOR)]
    assert with_connector(joined, CONNECTOR) == joined


def test_another_checkouts_connector_under_either_name_is_replaced_and_other_plugins_stay(tmp_path: Path) -> None:
    old_name, new_name, other_plugin = tmp_path / "old-whaat", tmp_path / "other-ownpast", tmp_path / "other"
    write_manifest(old_name, "whaat")
    write_manifest(new_name, "ownpast")
    write_manifest(other_plugin, "notes")

    joined = with_connector(os.pathsep.join([str(old_name), str(new_name), str(other_plugin)]), CONNECTOR)

    assert joined.split(os.pathsep) == [str(other_plugin), str(CONNECTOR)]


def write_manifest(folder: Path, name: str, version: str = "0.6.0") -> None:
    (folder / ".claude-plugin").mkdir(parents=True, exist_ok=True)
    (folder / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": name, "version": version}))


def test_the_connector_goes_into_the_settings_and_keeps_the_rest(tmp_path: Path) -> None:
    target = tmp_path / "settings.json"
    target.write_text(json.dumps({"model": "opus", "env": {"OTHER": "kept", "CLAUDE_CODE_PLUGIN_DIRS": "/opt/one"}}))

    add_connector(target, CONNECTOR)

    data = json.loads(target.read_text())
    assert data["model"] == "opus"
    assert data["env"] == {"OTHER": "kept", "CLAUDE_CODE_PLUGIN_DIRS": os.pathsep.join(["/opt/one", str(CONNECTOR)])}
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_a_project_connects_in_its_own_local_settings_and_global_in_the_config_in_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/cfg")
    assert identity_settings_file(False, tmp_path) == tmp_path / ".claude" / "settings.local.json"
    assert identity_settings_file(True, tmp_path) == Path("/cfg/settings.json")
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    assert identity_settings_file(True, tmp_path) == Path("~/.claude/settings.json").expanduser()


def test_a_known_identity_connects_with_its_kept_token(settings: Settings) -> None:
    registry = IdentityRegistry(settings, load_or_create_token(settings.state_dir), GitCommitter())
    token, _ = registry.add("agent")

    assert _connect_token(settings, "agent") == token


def test_a_known_identity_without_a_kept_token_is_refused(settings: Settings) -> None:
    with pytest.raises(typer.Exit):
        _connect_token(settings, next(iter(settings.identities)))


@pytest.fixture
def connecting(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path]:
    project, config = tmp_path / "project", tmp_path / "config"
    project.mkdir()
    config.mkdir()
    monkeypatch.chdir(project)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    monkeypatch.setattr(cli, "_ensure_running", lambda settings: "runs")
    monkeypatch.setattr(cli, "_connect_token", lambda settings, identity: "the-token")
    return project / ".claude" / "settings.local.json", config / "settings.json"


def test_a_project_holds_the_identity_and_the_user_settings_the_plugin(connecting: tuple[Path, Path]) -> None:
    project_file, user_file = connecting

    result = CliRunner().invoke(cli.app, ["connect", "agent"])

    assert result.exit_code == 0, result.output
    env = json.loads(project_file.read_text())["env"]
    assert set(env) == {prefix + name for prefix in ("OWNPAST_", "WHAAT_") for name in ("TOKEN", "INSTANCE", "PORT")}
    assert env["OWNPAST_TOKEN"] == env["WHAAT_TOKEN"] and env["OWNPAST_PORT"] == env["WHAAT_PORT"]
    assert json.loads(user_file.read_text())["env"] == {"CLAUDE_CODE_PLUGIN_DIRS": str(CONNECTOR)}
    assert (user_file.parent / "CLAUDE.md").read_text() == RECALL_RULE
    assert "the-token" not in result.output


@pytest.fixture
def installed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """An installed package: no checkout, and the connector at the package's own path, which names a Python version."""
    packaged = tmp_path / "tool" / "lib" / "python3.11" / "site-packages" / "ownpast" / "connector"
    write_manifest(packaged, "ownpast")
    (packaged / "scripts").mkdir()
    (packaged / "scripts" / "ownpast").write_text("packaged")
    (packaged / "hooks").mkdir()
    hook = {"type": "command", "command": agent.CHECKOUT_HOOK_RUNNER, "args": ["recall-guard"]}
    (packaged / "hooks" / "hooks.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"hooks": [hook]}]}}))
    monkeypatch.setattr(agent, "IN_CHECKOUT", False)
    monkeypatch.setattr(agent, "CONNECTOR", packaged)
    return packaged


def test_a_checkout_registers_its_own_connector_and_copies_nothing(settings: Settings) -> None:
    assert (plugin_dir(settings), refresh_plugin(settings)) == (CONNECTOR, CONNECTOR)
    assert not (settings.state_dir / "connector").exists()


def test_an_installed_package_registers_a_copy_of_its_connector_in_the_state_folder(
    installed: Path, settings: Settings
) -> None:
    plugin = refresh_plugin(settings)

    assert plugin == plugin_dir(settings) == settings.state_dir / "connector"
    assert (plugin / "scripts" / "ownpast").read_text() == "packaged"


def test_the_copy_s_hooks_run_this_install_s_ownpast_hook_by_its_full_path(
    installed: Path, settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    scripts = tmp_path / "tool" / "bin"
    monkeypatch.setattr(agent.sysconfig, "get_path", lambda name: str(scripts) if name == "scripts" else "")

    plugin = refresh_plugin(settings)

    hooks = json.loads((plugin / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"][0]["hooks"]
    runner = "ownpast-hook.exe" if os.name == "nt" else "ownpast-hook"
    assert hooks == [{"type": "command", "command": str(scripts / runner), "args": ["recall-guard"]}]
    assert (
        json.loads((installed / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        == agent.CHECKOUT_HOOK_RUNNER
    )


def test_the_copy_stays_while_its_version_matches_and_is_replaced_by_another_version(
    installed: Path, settings: Settings
) -> None:
    plugin = refresh_plugin(settings)
    (plugin / "scripts" / "ownpast").write_text("copied earlier")
    refresh_plugin(settings)
    same_version = (plugin / "scripts" / "ownpast").read_text()
    write_manifest(installed, "ownpast", "0.7.0")

    refresh_plugin(settings)

    assert (same_version, (plugin / "scripts" / "ownpast").read_text()) == ("copied earlier", "packaged")


def test_connect_on_an_installed_package_registers_the_state_folders_copy(
    installed: Path, connecting: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, user_file = connecting
    monkeypatch.setenv("OWNPAST_STATE_DIR", str(tmp_path / "state"))

    result = CliRunner().invoke(cli.app, ["connect", "agent"])

    assert result.exit_code == 0, result.output
    plugin = tmp_path / "state" / "connector"
    assert json.loads(user_file.read_text())["env"] == {"CLAUDE_CODE_PLUGIN_DIRS": str(plugin)}
    assert (plugin / "scripts" / "ownpast").read_text() == "packaged"


def test_connect_copies_the_plugin_again_even_at_the_same_version(
    installed: Path, connecting: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    copy = tmp_path / "state" / "connector"
    write_manifest(copy, "ownpast")
    (copy / "scripts").mkdir()
    (copy / "scripts" / "ownpast").write_text("copied earlier")
    monkeypatch.setenv("OWNPAST_STATE_DIR", str(tmp_path / "state"))

    result = CliRunner().invoke(cli.app, ["connect", "agent"])

    assert result.exit_code == 0, result.output
    assert (copy / "scripts" / "ownpast").read_text() == "packaged"
    assert sorted(path.name for path in (tmp_path / "state").iterdir() if path.name.startswith("connector")) == [
        "connector"
    ]


def test_the_server_start_keeps_a_copy_of_the_same_version(installed: Path, settings: Settings) -> None:
    copy = refresh_plugin(settings) / "scripts" / "ownpast"
    copy.write_text("copied earlier")

    create_app(settings, "token")

    assert copy.read_text() == "copied earlier"


@pytest.mark.parametrize("step", ["os.replace", "shutil.copytree"])
def test_a_refresh_that_fails_says_so_in_one_line_and_raises_nothing(
    installed: Path, settings: Settings, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, step: str
) -> None:
    plugin = refresh_plugin(settings)

    def the_step_fails(*_: object, **__: object) -> None:
        raise OSError(66, "Directory not empty")

    module, name = step.split(".")
    monkeypatch.setattr(getattr(agent, module), name, the_step_fails)
    returned = None

    with contextlib.suppress(OSError):
        returned = refresh_plugin(settings, force=True)

    assert returned == plugin
    assert "could not be refreshed" in caplog.text and "run `ownpast connect` again" in caplog.text
    assert not plugin.with_name("connector.part").exists()
    assert [record.exc_info for record in caplog.records] == [None]


def test_a_checkout_never_copies_over_its_own_connector(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    connector = tmp_path / "checkout" / "connectors" / "claude_code"
    write_manifest(connector, "ownpast")
    marker = connector / "marker"
    marker.write_text("")
    inode = marker.stat().st_ino
    monkeypatch.setattr(agent, "IN_CHECKOUT", True)
    monkeypatch.setattr(agent, "CONNECTOR", connector)

    assert refresh_plugin(settings, force=True) == connector
    assert marker.stat().st_ino == inode
    assert sorted(path.name for path in connector.parent.iterdir()) == ["claude_code"]


def test_a_package_without_its_plugin_copies_nothing(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    monkeypatch.setattr(agent, "IN_CHECKOUT", False)
    monkeypatch.setattr(agent, "CONNECTOR", tmp_path / "no-connector")
    plugin = None

    with contextlib.suppress(OSError):
        plugin = refresh_plugin(settings, force=True)

    assert plugin == settings.state_dir / "connector" and not plugin.exists()


def test_connect_says_why_the_plugin_could_not_run_and_still_connects(
    connecting: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent, "plugin_problem", lambda: "the plugin cannot run: do this")

    result = CliRunner().invoke(cli.app, ["connect", "agent"])

    assert result.exit_code == 0, result.output
    assert "the plugin cannot run: do this" in result.output


def test_a_checkouts_plugin_has_no_problem_even_without_uvs_tool_install(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    uv_tool_dir(monkeypatch, tmp_path / "empty-uv-tools")

    assert plugin_problem() is None


def test_an_install_without_uv_is_told_to_install_uv(installed: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_uv(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError(argv[0])

    monkeypatch.setattr(agent.subprocess, "run", no_uv)
    problem = None

    with contextlib.suppress(OSError):
        problem = plugin_problem()

    assert problem is not None and "install uv" in problem


def test_a_package_without_its_plugin_is_named_with_the_build_that_adds_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(agent, "IN_CHECKOUT", False)
    monkeypatch.setattr(agent, "CONNECTOR", tmp_path / "no-connector")

    problem = plugin_problem()

    assert problem is not None and "scripts/build-dist" in problem and "an earlier ownpast plugin, or none" in problem


def uv_tool_dir(monkeypatch: pytest.MonkeyPatch, tools: Path) -> Path:
    monkeypatch.setattr(
        agent.subprocess, "run", lambda argv, **_: subprocess.CompletedProcess(argv, 0, stdout=f"{tools}\n")
    )
    return tools / "ownpast" / "bin" / "ownpast"


def test_an_install_that_is_not_uvs_tool_install_is_named_with_the_fix(
    installed: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cli_path = uv_tool_dir(monkeypatch, tmp_path / "uv-tools")

    problem = plugin_problem()

    assert problem is not None and str(cli_path) in problem and "uv tool install ownpast" in problem


def test_uvs_tool_install_has_no_problem_when_colour_is_forced(
    installed: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cli_path = tmp_path / "uv-tools" / "ownpast" / "bin" / "ownpast"
    cli_path.parent.mkdir(parents=True)
    cli_path.write_text("")
    monkeypatch.setenv("FORCE_COLOR", "1")
    monkeypatch.setenv("UV_TOOL_DIR", str(tmp_path / "uv-tools"))

    assert plugin_problem() is None


def test_uvs_tool_install_has_no_problem(installed: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cli_path = uv_tool_dir(monkeypatch, tmp_path / "uv-tools")
    cli_path.parent.mkdir(parents=True)
    cli_path.write_text("")

    assert plugin_problem() is None


def test_an_identitys_session_on_an_installed_package_loads_the_state_folders_copy(
    installed: Path, settings: Settings, tmp_path: Path
) -> None:
    launch = launch_for("agent", str(tmp_path / "config"), settings, lambda identity: "the-token")

    assert launch is not None
    assert launch.argv == ["claude", "--plugin-dir", str(settings.state_dir / "connector")]


def test_the_server_start_copies_an_installed_packages_connector(installed: Path, settings: Settings) -> None:
    create_app(settings, "token")

    copied = settings.state_dir / "connector" / "scripts" / "ownpast"
    assert copied.is_file() and copied.read_text() == "packaged"


def test_the_recall_rule_heads_a_users_claude_md_once_and_keeps_the_rest(tmp_path: Path) -> None:
    claude_md = tmp_path / "CLAUDE.md"
    claude_md.write_text("# Mine\nKeep this.\n")
    add_recall_rule(claude_md)
    once = claude_md.read_text()
    claude_md.write_text("# Mine\n" + once.replace("Before every reply", "An older rule").replace("# Mine\n", "", 1))
    add_recall_rule(claude_md)
    add_recall_rule(claude_md)

    assert once.startswith("<memory_handling>\n")
    assert once == RECALL_RULE + "\n# Mine\nKeep this.\n"
    assert claude_md.read_text().count("<memory_handling>") == 1
    assert claude_md.read_text().startswith(RECALL_RULE)
    assert "An older rule" not in claude_md.read_text()
    assert "# Mine\n" in claude_md.read_text() and "Keep this.\n" in claude_md.read_text()


def test_connecting_again_replaces_a_rule_that_named_a_shell_command_with_the_skill_tool_call(tmp_path: Path) -> None:
    claude_md = tmp_path / "CLAUDE.md"
    claude_md.write_text(
        "<memory_handling>\n## Memory\n\nBefore every reply, recall your memories through the ownpast:memory-recall"
        ' skill: run `memory-recall index task="<what the message asks for>"`.\n</memory_handling>\n\n# Mine\n'
    )

    add_recall_rule(claude_md)

    text = claude_md.read_text()
    assert 'call the Skill tool with skill `ownpast:memory-recall` and args\n`index task="<what the message' in text
    assert "run `memory-recall index" not in text
    assert text.count("<memory_handling>") == 1 and text.endswith("\n# Mine\n")


def test_a_settings_file_that_is_not_json_is_left_as_it_is(connecting: tuple[Path, Path]) -> None:
    project_file, user_file = connecting
    user_file.write_text('{"hooks": {},}')

    result = CliRunner().invoke(cli.app, ["connect", "agent"])

    assert result.exit_code == 1
    assert user_file.read_text() == '{"hooks": {},}'
    assert not project_file.exists()


def test_a_users_own_memory_handling_block_stays(tmp_path: Path) -> None:
    claude_md = tmp_path / "CLAUDE.md"
    claude_md.write_text("<memory_handling>\nMy own rule: never store secrets.\n</memory_handling>\n")

    add_recall_rule(claude_md)
    add_recall_rule(claude_md)

    text = claude_md.read_text()
    assert text.startswith(RECALL_RULE)
    assert text.count("ownpast:memory-recall") == 1
    assert "My own rule: never store secrets." in text


def test_a_claude_md_that_is_not_utf8_stops_connect_before_any_write(connecting: tuple[Path, Path]) -> None:
    project_file, user_file = connecting
    (user_file.parent / "CLAUDE.md").write_bytes(b"\xff\xfe not utf-8")

    result = CliRunner().invoke(cli.app, ["connect", "agent"])

    assert result.exit_code == 1
    assert "cannot be read as UTF-8 text" in result.output
    assert not project_file.exists()
    assert not user_file.exists()


def test_a_claude_md_linked_into_a_folder_that_cannot_be_written_is_refused(tmp_path: Path) -> None:
    locked = tmp_path / "locked"
    locked.mkdir()
    (locked / "CLAUDE.md").write_text("# Mine\n")
    link = tmp_path / "CLAUDE.md"
    link.symlink_to(locked / "CLAUDE.md")
    locked.chmod(0o555)
    try:
        with pytest.raises(ClaudeMdUnusableError, match="its folder is not writable"):
            check_claude_md(link)
    finally:
        locked.chmod(0o755)


def test_a_session_start_skips_a_claude_md_it_cannot_write(tmp_path: Path, settings: Settings) -> None:
    config = tmp_path / "config"
    config.mkdir()
    (config / "CLAUDE.md").write_bytes(b"\xff not utf-8")

    launch = launch_for("agent", str(config), settings, lambda identity: "the-token")

    assert launch is not None
    assert (config / "CLAUDE.md").read_bytes() == b"\xff not utf-8"
    assert (config / "settings.json").exists()


def test_a_read_only_claude_md_in_a_writable_folder_is_refused(tmp_path: Path) -> None:
    claude_md = tmp_path / "CLAUDE.md"
    claude_md.write_text("# Mine\n")
    claude_md.chmod(0o444)
    try:
        with pytest.raises(ClaudeMdUnusableError, match="is not writable"):
            check_claude_md(claude_md)
    finally:
        claude_md.chmod(0o644)


@pytest.mark.parametrize("skill", ["whaat:memory-recall", "ownpast:memory-recall"])
def test_a_rule_naming_the_skill_under_either_plugin_name_is_replaced_by_the_current_one(
    tmp_path: Path, skill: str
) -> None:
    claude_md = tmp_path / "CLAUDE.md"
    claude_md.write_text(f"<memory_handling>\nRecall through the {skill} skill.\n</memory_handling>\n\n# Mine\n")

    add_recall_rule(claude_md)

    assert claude_md.read_text() == RECALL_RULE + "\n# Mine\n"
