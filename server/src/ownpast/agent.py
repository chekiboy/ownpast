"""Starting an identity's own agent: when the identity has an agent config dir, its session runs claude with
`CLAUDE_CONFIG_DIR` set to it and ownpast's plugin, and ownpast writes the identity's kept token into that config's
settings, so the agent works as the identity chosen. The token goes into the file only: the start line the UI shows
carries none."""

import json
import logging
import os
import re
import shutil
import subprocess
import sysconfig
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ownpast.config import CONNECTOR, IN_CHECKOUT, SETTING_PREFIXES, Settings
from ownpast.platform.files import write_atomic
from ownpast.platform.system import system

RULE_BEGIN = "<memory_handling>"
RULE_END = "</memory_handling>"
RECALL_RULE = f"""{RULE_BEGIN}
## Memory

Before every reply, recall your memories: call the Skill tool with skill `ownpast:memory-recall` and args
`index task="<what the message asks for>"`. While an index you yourself read in full is still in your context,
pass its digest as `known=<digest>` and you get one line back; with none in your context, leave `known` out and
read every part it gives. Then open each memory whose trigger matches. No match is a valid result: say so. When
ownpast answers that no token is set, this session has no identity: skip recall for it.
{RULE_END}
"""


class AgentTokenMissingError(RuntimeError):
    def __init__(self, identity: str) -> None:
        super().__init__(
            f"ownpast keeps no token for {identity}: give it a new token in Settings, then start the session again"
        )


@dataclass(frozen=True)
class Launch:
    argv: list[str]
    env: dict[str, str] = field(default_factory=dict)


PLUGIN_DIRS = "CLAUDE_CODE_PLUGIN_DIRS"


def _read_settings(settings_file: Path) -> dict[str, Any]:
    data = _parsed(settings_file)
    return data if isinstance(data, dict) else {}


def _env_of(data: dict[str, Any]) -> dict[str, Any]:
    env = data.get("env")
    return env if isinstance(env, dict) else {}


def agent_env(token: str, settings: Settings) -> dict[str, str]:
    """What an agent needs to call this instance as its identity."""
    values = {"TOKEN": token, "INSTANCE": settings.instance, "PORT": str(settings.port)}
    return {prefix + name: value for prefix in SETTING_PREFIXES for name, value in values.items()}


# the connector's plugin name, then its name before 0.6: another checkout's connector under either would load twice
PLUGIN_NAMES = ("ownpast", "whaat")


def _manifest(folder: Path) -> dict[str, Any]:
    try:
        manifest = json.loads((folder / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return manifest if isinstance(manifest, dict) else {}


def _is_ownpast_plugin(folder: str) -> bool:
    """A plugin folder whose manifest names it as ours: another checkout's connector, which would load beside this
    one."""
    return _manifest(Path(folder).expanduser()).get("name") in PLUGIN_NAMES


HOOK_RUNNER = Path(sysconfig.get_path("scripts")) / ("ownpast-hook.exe" if system() == "windows" else "ownpast-hook")


def _run_hooks_from_this_install(plugin: Path) -> None:
    """A copy's hooks start this install's `ownpast-hook` by its full path, without uv or PATH. Every hook's command
    is replaced, so every hook in hooks.json must be an `ownpast-hook` launch."""
    file = plugin / "hooks" / "hooks.json"
    hooks = json.loads(file.read_text(encoding="utf-8"))
    for groups in hooks["hooks"].values():
        for group in groups:
            for hook in group["hooks"]:
                hook["command"] = str(HOOK_RUNNER)
    file.write_text(json.dumps(hooks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def plugin_dir(settings: Settings) -> Path:
    """The plugin folder Claude Code loads: a checkout's own connector, or for an installed package its copy in the
    state folder, since the package's own path names a Python version that a later upgrade can change."""
    return CONNECTOR if IN_CHECKOUT else settings.state_dir / "connector"


def refresh_plugin(settings: Settings, force: bool = False) -> Path:
    """So the plugin always comes with the installed server. A server start copies only another version, since
    running sessions load from that folder; `connect` copies with `force`, because a user asked for it. The copy's
    hook scripts never run: `ownpast-hook` runs the package's own."""
    if IN_CHECKOUT:
        return CONNECTOR
    target = plugin_dir(settings)
    packaged = _manifest(CONNECTOR).get("version")
    if packaged is None or (not force and _manifest(target).get("version") == packaged):
        return target
    part = target.with_name(target.name + ".part")
    try:
        shutil.rmtree(part, ignore_errors=True)
        shutil.copytree(CONNECTOR, part, ignore=shutil.ignore_patterns("__pycache__"))
        _run_hooks_from_this_install(part)
        shutil.rmtree(target, ignore_errors=True)
        os.replace(part, target)
    except OSError as err:
        shutil.rmtree(part, ignore_errors=True)
        logging.getLogger(__name__).warning(
            "the ownpast plugin in %s could not be refreshed (%s): run `ownpast connect` again", target, err
        )
    return target


def plugin_problem() -> str | None:
    """Why the registered plugin could not run ownpast, with the fix."""
    if not _manifest(CONNECTOR):
        return (
            "Claude Code sessions will load an earlier ownpast plugin, or none: this ownpast carries none"
            f" ({CONNECTOR} is missing); build the package with scripts/build-dist, or install it with"
            " `uv tool install ownpast`"
        )
    if IN_CHECKOUT:
        return None
    try:
        tools = subprocess.run(
            ["uv", "tool", "dir"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
            env={**os.environ, "NO_COLOR": "1"},
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return (
            "ownpast's skills will fail and a session cannot start the server: the plugin runs ownpast through uv,"
            " which does not answer here; install uv, then `uv tool install ownpast`"
        )
    cli = Path(tools.strip()) / "ownpast" / ("Scripts/ownpast.exe" if os.name == "nt" else "bin/ownpast")
    if not cli.is_file():
        return (
            "ownpast's skills will fail and a session cannot start the server: the plugin runs ownpast as uv's tool"
            f" install, and {cli} does not exist; run `uv tool install ownpast`"
        )
    return None


def with_connector(plugin_dirs: object, plugin: Path) -> str:
    """Claude Code's plugin folders with this ownpast plugin in place of any other ownpast connector, once; the other
    plugins stay, in their order."""
    dirs = [part.strip() for part in plugin_dirs.split(os.pathsep)] if isinstance(plugin_dirs, str) else []
    kept = [
        part
        for part in dirs
        if part and Path(part).expanduser().resolve() != plugin.resolve() and not _is_ownpast_plugin(part)
    ]
    return os.pathsep.join([*kept, str(plugin)])


class SettingsUnreadableError(RuntimeError):
    def __init__(self, settings_file: Path) -> None:
        super().__init__(f"{settings_file} is not a JSON object: fix it first, ownpast leaves it as it is")


def check_writable(settings_file: Path) -> None:
    """A user's settings file that exists but does not read as a JSON object is never written over."""
    if settings_file.exists() and not isinstance(_parsed(settings_file), dict):
        raise SettingsUnreadableError(settings_file)


def _parsed(settings_file: Path) -> object:
    try:
        return json.loads(settings_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def add_connector(settings_file: Path, plugin: Path) -> None:
    """Load ownpast's plugin in every session that reads this settings file; Claude Code takes the plugin folders from
    the user's settings only, not from a project's."""
    current = _env_of(_read_settings(settings_file)).get(PLUGIN_DIRS)
    write_agent_env(settings_file, {PLUGIN_DIRS: with_connector(current, plugin)})


class ClaudeMdUnusableError(RuntimeError):
    def __init__(self, claude_md: Path, why: str) -> None:
        super().__init__(f"{claude_md} {why}: fix it first, ownpast leaves it as it is")


# the recall rule names its skill; a rule written before 0.6 names it under the plugin's old name
RULE_MARKS = ("ownpast:memory-recall", "whaat:memory-recall")


def check_claude_md(claude_md: Path) -> None:
    """A CLAUDE.md ownpast could not read as text or write back is never touched."""
    target = claude_md.resolve()
    if target.exists():
        try:
            target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as err:
            raise ClaudeMdUnusableError(claude_md, "cannot be read as UTF-8 text") from err
        if not os.access(target, os.W_OK):
            raise ClaudeMdUnusableError(claude_md, "is not writable")
    if target.parent.exists() and not os.access(target.parent, os.W_OK):
        raise ClaudeMdUnusableError(claude_md, "cannot be written: its folder is not writable")


def add_recall_rule(claude_md: Path) -> None:
    """Puts ownpast's recall rule at the top of this CLAUDE.md in place of an earlier one, so connecting again changes
    nothing else."""
    target = claude_md.resolve()
    old = target.read_text(encoding="utf-8") if target.exists() else ""
    text = old
    for block in re.findall(rf"{re.escape(RULE_BEGIN)}.*?{re.escape(RULE_END)}\n?", old, re.S):
        if any(mark in block for mark in RULE_MARKS):
            text = text.replace(block, "", 1)
    rest = text.lstrip("\n")
    text = RECALL_RULE + ("\n" + rest if rest else "")
    if text == old:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(target, text, target.stat().st_mode & 0o7777 if target.exists() else None)


def write_agent_env(settings_file: Path, values: dict[str, str]) -> None:
    """Set these keys in the config's settings.json `env` and keep the rest; written whole, owner-only."""
    data = _read_settings(settings_file)
    data["env"] = {**_env_of(data), **values}
    settings_file.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(settings_file, json.dumps(data, indent=2, ensure_ascii=False) + "\n", 0o600)


def launch_for(
    identity: str, config_dir: str | None, settings: Settings, stored_token: Callable[[str], str | None]
) -> Launch | None:
    """How a session of this identity starts."""
    if not config_dir:
        return None
    token = stored_token(identity)
    if not token:
        raise AgentTokenMissingError(identity)
    write_agent_env(Path(config_dir) / "settings.json", agent_env(token, settings))
    try:
        check_claude_md(Path(config_dir) / "CLAUDE.md")
        add_recall_rule(Path(config_dir) / "CLAUDE.md")
    except ClaudeMdUnusableError as err:
        logging.getLogger(__name__).warning("recall rule not written: %s", err)
    return Launch(argv=["claude", "--plugin-dir", str(plugin_dir(settings))], env={"CLAUDE_CONFIG_DIR": config_dir})
