import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ownpast.config import Settings
from tests.conftest import TOKEN, write

PLUGIN = Path(__file__).resolve().parents[2] / "connectors" / "claude_code"


def test_every_hook_runs_its_script_through_uv_without_the_session_repo_s_python_pins_or_uv_settings() -> None:
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    commands = [hook for groups in hooks.values() for group in groups for hook in group["hooks"]]

    assert commands
    for hook in commands:
        assert (hook["command"], hook["args"][:6]) == (
            "uv",
            ["run", "--no-project", "--no-config", "--quiet", "python", "-B"],
        )
        script = hook["args"][6].replace("${CLAUDE_PLUGIN_ROOT}", str(PLUGIN))
        assert Path(script).is_file(), script


SESSION_START = PLUGIN / "hooks" / "session-start"
MEMORY_FRAME = PLUGIN / "hooks" / "memory-frame"


def test_the_per_message_note_names_the_skill_tool_call_not_a_shell_command() -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OWNPAST_", "WHAAT_"))}

    out = subprocess.run(
        [sys.executable, str(MEMORY_FRAME)],
        input=json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "s"}),
        capture_output=True,
        text=True,
        env={**env, "OWNPAST_TOKEN": "t"},
        check=True,
    ).stdout

    note = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert note.startswith(
        "Memory: before you reply, call the Skill tool with skill `ownpast:memory-recall` and args"
        ' `index task="<what this message asks for>"`'
    )
    assert "run memory-recall" not in note


def test_a_subagent_core_too_long_for_the_hooks_ends_with_the_skill_tool_call(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.syspath_prepend(str(PLUGIN / "hooks"))
    loader = importlib.machinery.SourceFileLoader("subagent_start", str(PLUGIN / "hooks" / "subagent-start"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    monkeypatch.setattr(module.ownpast_hook, "call", lambda path: {"text": "- a memory line\n" * 2000})
    monkeypatch.setattr(sys, "argv", ["subagent-start", "1/1"])

    module.main()

    context = json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]
    assert context.endswith(
        "[memory] the rest does not fit the hooks: call the Skill tool with skill `ownpast:memory-recall` and"
        ' args `index task="<what you are doing>"`\n'
    )


def test_an_index_longer_than_the_hooks_ends_the_last_hook_with_the_skill_tool_call_for_the_next_part(
    client: TestClient,
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from ownpast.memory import recall

    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(write(tmp_path / "gitconfig", "[user]\n\tname = T\n\temail = t@x\n")))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    token = client.post("/api/v1/identities", json={"id": "trial"}, headers={"Authorization": f"Bearer {TOKEN}"})
    auth = {"Authorization": f"Bearer {token.json()['token']}"}
    memory = settings.state_dir / "identities" / "trial" / "memory"
    write(memory / "MEMORY.md", "".join(f"- feedback_g{n}.md — When g{n} happens\n" for n in range(40)))
    monkeypatch.setattr(recall, "PART_BUDGET", 80)
    monkeypatch.syspath_prepend(str(PLUGIN / "hooks"))
    loader = importlib.machinery.SourceFileLoader("session_start", str(SESSION_START))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    monkeypatch.setattr(
        module.ownpast_hook, "call", lambda path, body, refused=None: client.post(path, json=body, headers=auth).json()
    )

    module.print_index_part({"session_id": "s"}, str(tmp_path), 3, 7)
    middle = capsys.readouterr().out
    module.print_index_part({"session_id": "s"}, str(tmp_path), 7, 7)
    last = capsys.readouterr().out

    total = int(last.split("\n")[1].split(" part 7/")[1].split(" ")[0])
    assert total > 8
    assert middle.startswith("store ") and "index continues" not in middle and "run index again" not in middle
    assert last.endswith(
        f"[memory] the index continues in part 8 of {total}: call the Skill tool with skill"
        ' `ownpast:memory-recall` and args `index task="<what you are doing>" part=8`\n'
    )
    assert "run index again" not in last


@pytest.mark.parametrize(
    ("where", "rule", "noted"),
    [
        ("config", "Recall through the whaat:memory-recall skill.", True),
        ("project", "Recall through the whaat:memory-recall skill.", True),
        ("config", "Recall through the ownpast:memory-recall skill.", False),
    ],
)
def test_a_session_whose_claude_md_names_the_old_skill_is_told_the_new_name(
    tmp_path: Path, where: str, rule: str, noted: bool
) -> None:
    config, project = tmp_path / "config", tmp_path / "project" / "sub"
    config.mkdir()
    project.mkdir(parents=True)
    (config if where == "config" else project.parent).joinpath("CLAUDE.md").write_text(rule, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OWNPAST_", "WHAAT_"))}

    out = subprocess.run(
        [sys.executable, str(SESSION_START), "--context", "map", "1/1"],
        input=json.dumps({"cwd": str(project), "session_id": "s"}),
        capture_output=True,
        text=True,
        env={**env, "CLAUDE_CONFIG_DIR": str(config)},
        check=True,
    ).stdout

    assert ("use `ownpast:<name>`" in out) is noted
    assert (str(config / "CLAUDE.md") in out or str(project.parent / "CLAUDE.md") in out) is noted
