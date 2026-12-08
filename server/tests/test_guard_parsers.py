import io
import json
import os
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import load_hook


@pytest.fixture
def recall_guard(monkeypatch: pytest.MonkeyPatch) -> Any:
    return load_hook(monkeypatch, "recall-guard")


@pytest.fixture
def write_guard(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    module = load_hook(monkeypatch, "memory-write-guard")
    monkeypatch.setattr(module, "CONFIG", str(tmp_path / "config"))
    return module


def run_main(module: Any, monkeypatch: pytest.MonkeyPatch, event: dict[str, Any] | str) -> str:
    out = io.StringIO()
    monkeypatch.setattr("sys.stdin", io.StringIO(event if isinstance(event, str) else json.dumps(event)))
    monkeypatch.setattr("sys.stdout", out)
    module.main()
    return out.getvalue()


@pytest.mark.parametrize(
    ("line", "end"),
    [
        ("cat <<EOF", "EOF"),
        ("cat << EOF", "EOF"),
        ("cat <<-END", "END"),
        ("cat <<'EOF' > out.txt", "EOF"),
        ('cat <<"EOF"', "EOF"),
        ('cat <<<"text"', None),
        ('echo "a << b"', None),
        ("cat a.md", None),
    ],
)
def test_heredoc_end_names_the_delimiter_a_line_opens(recall_guard: Any, line: str, end: str | None) -> None:
    assert recall_guard.heredoc_end(line) == end


def test_heredoc_bodies_are_left_out_of_the_lines(recall_guard: Any) -> None:
    command = "cat > out.txt <<'EOF'\ncat secret.md\nEOF\ncat after.md"

    assert list(recall_guard.lines(command)) == ["cat > out.txt <<'EOF'", "cat after.md"]


def test_segments_split_on_every_shell_operator(recall_guard: Any) -> None:
    segments = recall_guard.segments("a && b || c; d | e & f")

    assert [s.strip() for s in segments] == ["a", "b", "c", "d", "e", "f"]


def test_commands_split_only_on_unquoted_operators(recall_guard: Any) -> None:
    assert recall_guard.commands('echo "x; cat a.md" | head -1') == [["echo", "x; cat a.md"], ["head", "-1"]]


def test_nested_cuts_a_command_at_substitutions_and_groups(recall_guard: Any) -> None:
    assert recall_guard.nested(["echo", "$(cat", "a.md)"]) == [["echo"], ["cat", "a.md"]]


@pytest.mark.parametrize(
    ("words", "targets"),
    [
        (["cat", "a.md", "b.md"], ["a.md", "b.md"]),
        (["head", "-5", "a.md"], ["a.md"]),
        (["tail", "a.md"], ["a.md"]),
        (["less", "a.md"], ["a.md"]),
        (["more", "a.md"], ["a.md"]),
        (["bat", "a.md"], ["a.md"]),
        (["awk", "1", "a.md"], ["1", "a.md"]),
        (["nl", "a.md"], ["a.md"]),
        (["X=1", "time", "cat", "a.md"], ["a.md"]),
        (["/bin/cat", "a.md"], ["a.md"]),
        (["cat", "a.md", ">", "out.md"], ["a.md"]),
        (["cat", "a.md", ">>", "out.md"], ["a.md"]),
        (["cat", "a.md", "2>", "err.md"], ["a.md"]),
        (["sed", "-i", "s/a/b/", "a.md"], []),
        (["sed", "-i.bak", "s/a/b/", "a.md"], []),
        (["grep", "x", "a.md"], []),
        (["echo", "a.md"], []),
        ([], []),
    ],
)
def test_read_targets_names_what_a_reader_command_reads(
    recall_guard: Any, words: list[str], targets: list[str]
) -> None:
    assert recall_guard.read_targets(words) == targets


def test_expand_fills_known_variables_and_home_and_keeps_unknown_ones(recall_guard: Any) -> None:
    env = {"D": "notes"}

    assert recall_guard.expand("$D/a.md", env) == "notes/a.md"
    assert recall_guard.expand("${D}/a.md", env) == "notes/a.md"
    assert recall_guard.expand("$NOPE/a.md", env) == "$NOPE/a.md"
    assert recall_guard.expand("~/a.md", env) == os.path.expanduser("~/a.md")


@pytest.mark.parametrize(
    ("command", "read"),
    [
        ("cat a.md", ["a.md"]),
        ("cat a.md | head -1", ["a.md"]),
        ('cat "a b.md"', ["a b.md"]),
        ("cd notes && cat a.md", ["notes/a.md"]),
        ("pushd notes; cat a.md", ["notes/a.md"]),
        ("{ cd notes; cat a.md; }", ["notes/a.md"]),
        ("D=notes; cat $D/a.md", ["notes/a.md"]),
        ("export D=notes; cat ${D}/a.md", ["notes/a.md"]),
        ("echo $(cat a.md)", ["a.md"]),
        ("echo `cat a.md`", ["a.md"]),
        ('echo "x; cat a.md"', []),
        ("cat > out.md <<'EOF'\ncat a.md\nEOF", []),
        ("sed -i s/a/b/ a.md", []),
    ],
)
def test_bash_reads_follows_cds_assignments_and_nesting(
    recall_guard: Any, tmp_path: Path, command: str, read: list[str]
) -> None:
    cwd = os.path.realpath(tmp_path)

    assert recall_guard.bash_reads(command, cwd, {}) == [os.path.join(cwd, p) for p in read]


@pytest.mark.parametrize(
    ("command", "read"),
    [
        ("(cd notes; cat a.md)", "notes/a.md"),
        ('cat "a(1).md"', "a(1).md"),
        ("cat a.md 'x", "a.md"),
    ],
)
def test_bash_reads_finds_the_read_among_the_pieces_it_also_returns(
    recall_guard: Any, tmp_path: Path, command: str, read: str
) -> None:
    cwd = os.path.realpath(tmp_path)

    assert os.path.join(cwd, read) in recall_guard.bash_reads(command, cwd, {})


def test_bash_reads_without_a_cd_target_goes_home(recall_guard: Any, tmp_path: Path) -> None:
    assert recall_guard.bash_reads("cd; cat a.md", str(tmp_path), {}) == [
        os.path.realpath(os.path.expanduser("~/a.md"))
    ]


def test_bash_reads_expands_a_glob_to_the_files_there(recall_guard: Any, tmp_path: Path) -> None:
    cwd = os.path.realpath(tmp_path)
    (tmp_path / "b.md").write_text("b")
    (tmp_path / "a.md").write_text("a")
    (tmp_path / "c.txt").write_text("c")

    assert recall_guard.bash_reads("cat *.md", cwd, {}) == [os.path.join(cwd, "a.md"), os.path.join(cwd, "b.md")]


def test_bash_reads_takes_variables_from_the_environment_it_is_given(recall_guard: Any, tmp_path: Path) -> None:
    cwd = os.path.realpath(tmp_path)

    assert recall_guard.bash_reads("cat $MEM/a.md", cwd, {"MEM": "store"}) == [os.path.join(cwd, "store", "a.md")]


@pytest.fixture
def guard_calls(recall_guard: Any, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Any]]:
    calls: list[tuple[str, Any]] = []

    def call(path: str, payload: Any = None) -> dict[str, str]:
        calls.append((path, payload))
        return {"file": "acme/shop/note.md"}

    monkeypatch.setattr(recall_guard.ownpast_hook, "call", call)
    return calls


def test_a_read_of_a_memory_file_is_asked_about_and_declined(
    recall_guard: Any, guard_calls: list[tuple[str, Any]], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cwd = os.path.realpath(tmp_path)
    event = {"session_id": "s1", "cwd": cwd, "tool_name": "Read", "tool_input": {"file_path": "note.md"}}

    out = run_main(recall_guard, monkeypatch, event)

    assert guard_calls == [
        ("/api/v1/memory/recall/guard", {"session": "s1", "paths": [os.path.join(cwd, "note.md")], "must_exist": False})
    ]
    answer = json.loads(out)["hookSpecificOutput"]
    assert answer["permissionDecision"] == "deny"
    assert "open file=acme/shop/note.md" in answer["permissionDecisionReason"]


def test_a_read_path_under_home_is_asked_about_resolved(
    recall_guard: Any, guard_calls: list[tuple[str, Any]], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    event = {"cwd": "/", "tool_name": "Read", "tool_input": {"file_path": "~/note.md"}}

    run_main(recall_guard, monkeypatch, event)

    assert guard_calls[0][1]["paths"] == [os.path.join(os.path.realpath(tmp_path), "note.md")]


def test_a_bash_read_is_asked_about_with_must_exist(
    recall_guard: Any, guard_calls: list[tuple[str, Any]], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cwd = os.path.realpath(tmp_path)
    event = {"session_id": "s1", "cwd": cwd, "tool_name": "Bash", "tool_input": {"command": "cat note.md other.txt"}}

    run_main(recall_guard, monkeypatch, event)

    assert guard_calls == [
        ("/api/v1/memory/recall/guard", {"session": "s1", "paths": [os.path.join(cwd, "note.md")], "must_exist": True})
    ]


def test_a_bash_read_fills_in_the_hook_s_environment(
    recall_guard: Any, guard_calls: list[tuple[str, Any]], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cwd = os.path.realpath(tmp_path)
    monkeypatch.setenv("MEM", os.path.join(cwd, "store"))
    event = {"session_id": "s1", "cwd": "/", "tool_name": "Bash", "tool_input": {"command": "cat $MEM/note.md"}}

    run_main(recall_guard, monkeypatch, event)

    assert guard_calls[0][1]["paths"] == [os.path.join(cwd, "store", "note.md")]


@pytest.mark.parametrize(
    "event",
    [
        {"tool_name": "Read", "tool_input": {"file_path": "notes.txt"}},
        {"tool_name": "Bash", "tool_input": {"command": "ls -la"}},
        {"tool_name": "Write", "tool_input": {"file_path": "note.md"}},
        {"tool_input": {"file_path": "note.md"}},
    ],
)
def test_nothing_but_a_markdown_read_reaches_the_server(
    recall_guard: Any, guard_calls: list[tuple[str, Any]], monkeypatch: pytest.MonkeyPatch, event: dict[str, Any]
) -> None:
    assert run_main(recall_guard, monkeypatch, event) == ""
    assert guard_calls == []


def test_a_read_the_server_lets_through_prints_nothing(
    recall_guard: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(recall_guard.ownpast_hook, "call", lambda path, payload=None: None)
    event = {"cwd": str(tmp_path), "tool_name": "Read", "tool_input": {"file_path": "note.md"}}

    assert run_main(recall_guard, monkeypatch, event) == ""


def test_input_that_is_not_an_event_prints_nothing(recall_guard: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    assert run_main(recall_guard, monkeypatch, "not json") == ""


def test_a_command_the_parser_fails_on_prints_nothing_and_asks_nothing(
    recall_guard: Any, guard_calls: list[tuple[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(command: str, cwd: str, env: dict[str, str]) -> list[str]:
        raise ValueError("embedded null byte")

    monkeypatch.setattr(recall_guard, "bash_reads", fail)
    event = {"tool_name": "Bash", "tool_input": {"command": "cat a.md"}}

    assert run_main(recall_guard, monkeypatch, event) == ""
    assert guard_calls == []


@pytest.mark.parametrize(
    ("segment", "targets"),
    [
        ("echo x > a.md", ["a.md"]),
        ("echo x >a.md", ["a.md"]),
        ("echo x >> a.md", ["a.md"]),
        ("cmd 2> err.log", ["err.log"]),
        ("cmd &> all.log", ["all.log"]),
        ("tee a.md b.md", ["a.md", "b.md"]),
        ("tee -a a.md", ["a.md"]),
        ("touch a.md", ["a.md"]),
        ("mkdir -p notes", ["notes"]),
        ("sed -i s/x/y/ a.md", ["a.md"]),
        ("sed -i.bak s/x/y/ a.md", ["a.md"]),
        ("sed s/x/y/ a.md", []),
        ("cp a.md b.md dest", ["dest"]),
        ("mv -f a.md dest", ["dest"]),
        ("install a.md dest", ["dest"]),
        ("rsync -a src/ dest/", ["dest/"]),
        ("ln -s a.md link.md", ["link.md"]),
        ("X=1 cp a.md dest", ["dest"]),
        ("cp a.md", []),
        ("cat a.md", []),
        ("rm a.md", []),
        ("X=1", []),
    ],
)
def test_write_targets_names_what_a_simple_command_writes(write_guard: Any, segment: str, targets: list[str]) -> None:
    assert write_guard.write_targets(segment) == targets


def test_write_targets_of_an_unbalanced_quote_still_finds_the_redirect(write_guard: Any) -> None:
    assert write_guard.write_targets("echo 'x > a.md") == ["a.md"]


def test_guarded_names_the_auto_memory_and_the_agent_memory_dirs(write_guard: Any, tmp_path: Path) -> None:
    config = os.path.realpath(write_guard.CONFIG)
    cwd = str(tmp_path)

    assert write_guard.guarded(f"{config}/projects/acme-shop/memory/note.md", cwd) == "auto-memory"
    assert write_guard.guarded(f"{config}/projects/acme-shop/memory", cwd) == "auto-memory"
    assert write_guard.guarded("repo/.claude/agent-memory/reviewer/note.md", cwd) == "agent memory"
    assert write_guard.guarded("repo/.claude/agent-memory-local/note.md", cwd) == "agent memory"
    assert write_guard.guarded(f"{config}/agent-memory/reviewer/note.md", cwd) == "agent memory"
    assert write_guard.guarded(f"{config}/projects/acme-shop/notes.md", cwd) is None
    assert write_guard.guarded(f"{config}/projects/acme-shop/memory-old/note.md", cwd) is None
    assert write_guard.guarded("repo/.claude/agent-memoryx/note.md", cwd) is None
    assert write_guard.guarded("repo/docs/note.md", cwd) is None


def test_guarded_follows_the_auto_memory_directory_setting(write_guard: Any, tmp_path: Path) -> None:
    config = Path(write_guard.CONFIG)
    config.mkdir()
    custom = tmp_path / "my-memory"
    (config / "settings.json").write_text(json.dumps({"autoMemoryDirectory": str(custom)}))

    assert write_guard.guarded(str(custom / "note.md"), str(tmp_path)) == "auto-memory"
    assert write_guard.guarded(str(custom), str(tmp_path)) == "auto-memory"
    assert write_guard.guarded(str(tmp_path / "my-memory-2" / "note.md"), str(tmp_path)) is None


def test_guarded_ignores_a_settings_file_it_cannot_read(write_guard: Any, tmp_path: Path) -> None:
    config = Path(write_guard.CONFIG)
    config.mkdir()
    (config / "settings.json").write_text("not json")

    assert write_guard.guarded(str(tmp_path / "note.md"), str(tmp_path)) is None


@pytest.fixture
def answered(write_guard: Any, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    seen: list[tuple[str, str]] = []
    monkeypatch.setattr(write_guard, "answer", lambda path, kind: seen.append((path, kind)))
    return seen


def memory_file(write_guard: Any) -> str:
    return os.path.join(write_guard.CONFIG, "projects", "acme-shop", "memory", "note.md")


@pytest.mark.parametrize("tool", ["Write", "Edit", "MultiEdit"])
def test_a_write_tool_into_the_auto_memory_is_answered(
    write_guard: Any, answered: list[tuple[str, str]], monkeypatch: pytest.MonkeyPatch, tool: str
) -> None:
    path = memory_file(write_guard)

    run_main(write_guard, monkeypatch, {"tool_name": tool, "tool_input": {"file_path": path}})

    assert answered == [(path, "auto-memory")]


def test_a_notebook_edit_into_the_agent_memory_is_answered(
    write_guard: Any, answered: list[tuple[str, str]], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    event = {
        "cwd": str(tmp_path),
        "tool_name": "NotebookEdit",
        "tool_input": {"notebook_path": ".claude/agent-memory/n.ipynb"},
    }

    run_main(write_guard, monkeypatch, event)

    assert answered == [(".claude/agent-memory/n.ipynb", "agent memory")]


@pytest.mark.parametrize(
    "command",
    [
        "echo hi > {m}",
        "cd /tmp && echo hi >> {m}",
        "printf x | tee {m}",
        "cp /tmp/x.md {m}",
        "sed -i s/a/b/ {m}",
    ],
)
def test_a_bash_write_into_the_auto_memory_is_answered(
    write_guard: Any, answered: list[tuple[str, str]], monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    path = memory_file(write_guard)

    run_main(write_guard, monkeypatch, {"tool_name": "Bash", "tool_input": {"command": command.format(m=path)}})

    assert answered == [(path, "auto-memory")]


def test_a_bash_write_under_home_into_the_auto_memory_is_answered(
    write_guard: Any, answered: list[tuple[str, str]], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(write_guard, "CONFIG", str(tmp_path / ".claude"))
    command = "echo x > ~/.claude/projects/acme-shop/memory/note.md"

    run_main(write_guard, monkeypatch, {"cwd": "/", "tool_name": "Bash", "tool_input": {"command": command}})

    assert answered == [("~/.claude/projects/acme-shop/memory/note.md", "auto-memory")]


@pytest.mark.parametrize(
    "command",
    [
        "cat {m}",
        "rm {m}",
        "mv {m} /tmp/out.md",
        "cp {m} /tmp/out.md",
        "cat > /tmp/out.md <<'EOF'\necho hi > {m}\nEOF",
        "echo 'echo hi > {m}' | wc -c",
    ],
)
def test_a_bash_call_that_writes_nothing_into_the_memory_dirs_passes(
    write_guard: Any, answered: list[tuple[str, str]], monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    path = memory_file(write_guard)

    run_main(write_guard, monkeypatch, {"tool_name": "Bash", "tool_input": {"command": command.format(m=path)}})

    assert answered == []


def test_the_write_guard_ignores_input_that_is_not_an_event(
    write_guard: Any, answered: list[tuple[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert run_main(write_guard, monkeypatch, "[]") == ""
    assert answered == []
