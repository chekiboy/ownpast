import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ownpast.memory.layout import HOOK_CAP
from tests.conftest import CHECKOUT_HOOK_RUNNER, load_hook

PLUGIN = Path(__file__).resolve().parents[2] / "connectors" / "claude_code"


def test_every_hook_runs_a_script_of_the_plugin_through_the_checkout_s_ownpast_hook() -> None:
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    commands = [hook for groups in hooks.values() for group in groups for hook in group["hooks"]]

    assert commands
    for hook in commands:
        assert hook["command"] == CHECKOUT_HOOK_RUNNER
        assert (PLUGIN / "hooks" / hook["args"][0]).is_file(), hook["args"][0]
    assert (PLUGIN / CHECKOUT_HOOK_RUNNER.removeprefix("${CLAUDE_PLUGIN_ROOT}/")).is_file()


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


def load_subagent_start(monkeypatch: pytest.MonkeyPatch, text: str) -> Any:
    module = load_hook(monkeypatch, "subagent-start")
    monkeypatch.setattr(module.ownpast_hook, "call", lambda path: {"text": text})
    return module


def subagent_parts(
    module: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], agent_type: str = ""
) -> list[str]:
    printed = []
    for part in range(1, 5):
        event = json.dumps({"agent_type": agent_type}) if agent_type else ""
        monkeypatch.setattr(sys, "stdin", io.StringIO(event))
        monkeypatch.setattr(sys, "argv", ["subagent-start", f"{part}/4"])
        module.main()
        out = capsys.readouterr().out
        printed.append(json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else "")
    return printed


INDEX_CALL = (
    "[memory] The memory index is not in this context: before your first reply, call the Skill tool with skill"
    ' `ownpast:memory-recall` and args `index task="<what the message asks for>"` and read every part it gives.\n'
)


def test_a_subagent_s_last_hook_part_ends_with_the_skill_tool_call_that_gives_the_index(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = load_subagent_start(monkeypatch, "## Personal core for every agent\nWatch.\n\n## Memory map\n")

    printed = subagent_parts(module, monkeypatch, capsys)

    assert printed == [
        "[memory] for this subagent, part 1/1:\n## Personal core for every agent\nWatch.\n\n## Memory map\n\n"
        + INDEX_CALL,
        "",
        "",
        "",
    ]


@pytest.mark.parametrize("agent_type", ["claude-code-guide", "statusline-setup"])
def test_an_agent_type_without_the_skill_tool_gets_the_core_and_map_without_skill_tool_calls(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], agent_type: str
) -> None:
    text = (
        "## Personal core for every agent\n(personal:core/watch_list.md)\n"
        + ("~" * 99 + "\n") * 200
        + "When unsure, call the Skill tool rather than guess.\n\n## Memory map\n"
        "For a task in another repo than the current one, read its index: call the Skill tool with skill"
        ' `ownpast:memory-recall` and args `index task="<what you are doing>" repo=<dir>`.\n'
    )
    module = load_subagent_start(monkeypatch, text)

    printed = subagent_parts(module, monkeypatch, capsys, agent_type)

    assert "When unsure, call the Skill tool rather than guess." in "".join(printed)
    assert "## Memory map" in "".join(printed)
    assert not any("`ownpast:memory-recall`" in part for part in printed)


def test_an_agent_type_with_the_skill_tool_keeps_the_map_s_skill_call_and_the_index_call(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    map_line = (
        "For a task in another repo than the current one, read its index: call the Skill tool with skill"
        ' `ownpast:memory-recall` and args `index task="<what you are doing>" repo=<dir>`.\n'
    )
    module = load_subagent_start(monkeypatch, "## Personal core for every agent\nWatch.\n\n## Memory map\n" + map_line)

    first = subagent_parts(module, monkeypatch, capsys, "Explore")[0]

    assert map_line in first
    assert first.endswith(INDEX_CALL)


def open_call(name: str) -> str:
    return (
        "  call the Skill tool with skill `ownpast:memory-recall` and args"
        f' `open file=personal:core/{name} because="subagent start: core" purpose=load`\n'
    )


def test_a_subagent_core_too_long_for_the_hooks_names_an_open_call_for_each_core_file_it_cut(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    core = "## Personal core for every agent\n" + "\n\n".join(
        f"(personal:core/{name}.md)\n" + f"- a {name} line\n" * lines
        for name, lines in (("a_self", 900), ("b_list", 1500), ("c_rules", 100), ("d_notes", 100), ("e_tone", 100))
    )
    module = load_subagent_start(monkeypatch, core + "\n## Memory map\n- `group/repo` (3)\n")

    printed = subagent_parts(module, monkeypatch, capsys)

    assert all(part.startswith(f"[memory] for this subagent, part {n}/4:\n") for n, part in enumerate(printed, 1))
    assert INDEX_CALL not in "".join(printed[:3])
    assert printed[3].endswith(
        "\n[memory] the every-agent core does not fit the hooks; before your first reply, open each core file it cut,"
        " one Skill tool call per file:\n"
        + "".join(open_call(f"{name}.md") for name in ("b_list", "c_rules", "d_notes", "e_tone"))
        + "\n"
        + INDEX_CALL
    )
    assert "(personal:core/b_list.md)" in "".join(printed)
    assert all(len(part) < 10_000 for part in printed)


def test_a_memory_map_heading_inside_a_core_file_still_lets_the_cut_core_files_be_named(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    core = "## Personal core for every agent\n" + "\n\n".join(
        f"(personal:core/{name}.md)\n" + ("## Memory map\n" if name == "a_self" else "") + f"- a {name} line\n" * 600
        for name in ("a_self", "b_list", "c_rules", "d_notes", "e_tone")
    )
    module = load_subagent_start(monkeypatch, core + "\n## Memory map\n- `group/repo` (3)\n")

    printed = subagent_parts(module, monkeypatch, capsys)

    assert open_call("e_tone.md") in printed[3]
    assert open_call("a_self.md") not in printed[3]


def test_a_memory_map_too_long_for_the_hooks_says_so_and_ends_with_the_skill_tool_call(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = load_subagent_start(monkeypatch, "## Memory map\n" + "- `group/repo` (3)\n" * 3000)

    printed = subagent_parts(module, monkeypatch, capsys)

    assert printed[3].endswith(
        "\n[memory] the end of the memory map does not fit the hooks; the call below gives the memory index.\n\n"
        + INDEX_CALL
    )
    assert all(len(part) < 10_000 for part in printed)


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("## Memory map\n" + "x\n" * 4632, id="just over one part"),
        pytest.param("## Memory map\n" + "x\n" * 30000, id="runs past the hooks"),
    ],
)
def test_every_subagent_part_with_its_head_and_the_index_call_stays_within_the_hook_s_cap(
    text: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = load_subagent_start(monkeypatch, text)

    printed = [part for part in subagent_parts(module, monkeypatch, capsys) if part]

    assert printed[-1].endswith(INDEX_CALL)
    assert max(len(part) for part in printed) <= module.CAP
    assert max(len(part) for part in printed) > module.CAP - 250


def test_session_start_puts_in_the_core_and_the_map_but_no_index_part() -> None:
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]

    levels = [hook["args"][2:4] for group in hooks["SessionStart"] for hook in group["hooks"]]

    assert levels == [
        ["map", "1/1"],
        ["personal", "1/4"],
        ["personal", "2/4"],
        ["personal", "3/4"],
        ["personal", "4/4"],
    ]


def test_the_map_at_session_start_ends_with_the_skill_tool_call_that_gives_the_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    module = load_hook(monkeypatch, "session-start")
    memory_map = "## Memory map\n- `group/repo` (3)\n"
    asked: list[str] = []
    monkeypatch.setattr(module.ownpast_hook, "call", lambda path, body: asked.append(path) or {"text": memory_map})
    monkeypatch.setattr(sys, "argv", ["session-start", "--context", "map", "1/1"])
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"cwd": str(tmp_path), "session_id": "s"})))

    module.main()

    assert asked == ["/api/v1/memory/recall/start"]
    assert capsys.readouterr().out == memory_map + INDEX_CALL + "\n"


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


def test_the_write_guard_names_the_memory_skill_call_and_the_dir_not_a_hand_written_index_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = load_hook(monkeypatch, "memory-write-guard")
    monkeypatch.setattr(module.ownpast_hook, "call", lambda path: {"personal": "/id/personal", "memory": "/id/memory"})

    module.answer("/config/projects/x/memory/note.md", "auto-memory")

    reason = json.loads(capsys.readouterr().out)["hookSpecificOutput"]["permissionDecisionReason"]
    personal_bullet = reason.split("\n  - ")[1]
    assert "/id/personal" in personal_bullet
    assert "call the Skill tool with skill `ownpast:memory` and args `<what to remember>`" in reason
    assert "ownpast memory save" not in reason
    assert "MEMORY.md" not in reason


def test_the_subagent_hook_splits_its_core_at_the_cap_the_server_splits_the_personal_core_at(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = load_hook(monkeypatch, "subagent-start")

    assert module.CAP == HOOK_CAP


def test_memory_frame_hands_a_changed_index_answer_to_the_per_agent_check(monkeypatch: pytest.MonkeyPatch) -> None:
    frame = load_hook(monkeypatch, "memory-frame")
    sent: list[dict[str, object]] = []
    monkeypatch.setattr(frame.ownpast_hook, "call", lambda path, body: sent.append(body) or {"note": None})
    stdout = (
        "index bbbbbbbbbbbb (2 parts) changed since index aaaaaaaaaaaa (3 parts), which you read whole: only these"
        " lines differ\n~ feedback_x.md — When x\n"
    )

    frame.index_notes({"session_id": "s1", "agent_id": "a1"}, stdout)

    assert sent == [
        {
            "session": "s1",
            "agent": "a1",
            "digest": "bbbbbbbbbbbb",
            "part": None,
            "parts": 2,
            "unchanged": False,
            "since": "aaaaaaaaaaaa",
            "since_parts": 3,
        }
    ]


def test_memory_frame_sends_no_changed_fields_for_a_part(monkeypatch: pytest.MonkeyPatch) -> None:
    frame = load_hook(monkeypatch, "memory-frame")
    sent: list[dict[str, object]] = []
    monkeypatch.setattr(frame.ownpast_hook, "call", lambda path, body: sent.append(body) or {"note": None})

    frame.index_notes({"session_id": "s1", "agent_id": ""}, "store /s\nindex cccccccccccc part 1/2 (once you have)\n")

    assert sent == [{"session": "s1", "agent": "", "digest": "cccccccccccc", "part": 1, "parts": 2, "unchanged": False}]


@pytest.mark.parametrize(
    ("given", "sent"),
    [
        ({"file": "acme/feedback_x.md", "because": "b"}, [["acme/feedback_x.md"]]),
        ({"file": "acme/feedback_x.md", "because": "b", "purpose": "recall"}, [["acme/feedback_x.md"]]),
        ({"file": "acme/feedback_x.md", "because": "b", "purpose": "save"}, []),
        ({"because": "b"}, []),
    ],
)
def test_memory_frame_names_the_agent_of_an_mcp_open_and_puts_no_text_in_again(
    monkeypatch: pytest.MonkeyPatch, given: dict[str, str], sent: list[list[str]]
) -> None:
    frame = load_hook(monkeypatch, "memory-frame")
    calls: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(frame.ownpast_hook, "call", lambda path, body: calls.append((path, body)) or {"files": []})
    event = {"session_id": "s1", "agent_id": "a1", "tool_name": "mcp__ownpast__memory_open", "tool_input": given}

    output = frame.post_tool_use(event)

    assert output is None
    assert [body["files"] for _, body in calls] == sent
    assert all(path == "/api/v1/memory/recall/delivered" and body["agent"] == "a1" for path, body in calls)


@pytest.mark.parametrize("tool", ["mcp__ownpast__memory_open", "mcp__plugin_ownpast_ownpast__memory_open"])
def test_an_mcp_memory_open_runs_memory_frame_after_it(tool: str) -> None:
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["PostToolUse"]

    scripts = [h["args"][0] for g in hooks if re.fullmatch(g["matcher"], tool) for h in g["hooks"]]

    assert scripts == ["memory-frame"]


@pytest.mark.parametrize(
    ("line", "command", "force"),
    [
        ("opened: acme/x.md -> /m/App Data/acme/x.md force=1", 'ownpast memory open "$OPEN"', True),
        (
            "opened: acme/x.md -> /m/App Data/acme/x.md",
            'ownpast memory open file=acme/x.md because="no force=1"',
            False,
        ),
    ],
)
def test_memory_frame_reads_a_forced_open_from_the_opened_line_not_the_command(
    monkeypatch: pytest.MonkeyPatch, line: str, command: str, force: bool
) -> None:
    frame = load_hook(monkeypatch, "memory-frame")
    sent: list[dict[str, object]] = []
    monkeypatch.setattr(frame.ownpast_hook, "call", lambda path, body: sent.append(body) or {"context": None})
    event = {"session_id": "s1", "tool_name": "Bash", "tool_input": {"command": command}}

    frame.post_tool_use({**event, "tool_response": {"stdout": line + "\n(the text arrives as a hook note)\n"}})

    assert sent[0]["opened"] == [{"file": "acme/x.md", "path": "/m/App Data/acme/x.md"}]
    assert sent[0]["force"] is force
