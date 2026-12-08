import json
import subprocess
import sys
from pathlib import Path

import pytest

from ownpast import hook as runner


@pytest.fixture
def hooks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    connector = tmp_path / "connector"
    (connector / "hooks").mkdir(parents=True)
    (connector / "hooks" / "shared.py").write_text("GREETING = 'from the shared module'\n")
    monkeypatch.setattr(runner, "CONNECTOR", connector)
    monkeypatch.setattr(sys, "path", list(sys.path))
    return connector / "hooks"


def run(monkeypatch: pytest.MonkeyPatch, *argv: str) -> str | int | None:
    monkeypatch.setattr(sys, "argv", ["ownpast-hook", *argv])
    with pytest.raises(SystemExit) as stop:
        runner.main()
    return stop.value.code


def test_a_hook_runs_with_its_args_and_its_shared_module(
    hooks: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (hooks / "greet").write_text(
        "import sys, shared\nprint(shared.GREETING, sys.argv[1:], __file__.endswith('greet'), __name__)\n"
    )

    assert run(monkeypatch, "greet", "--context", "map") == 0
    assert capsys.readouterr().out == "from the shared module ['--context', 'map'] True __main__\n"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ("import sys; sys.exit(2)", 1),
        ("raise RuntimeError('boom')", 1),
        ("import sys; sys.exit(3)", 3),
        ("import sys; sys.exit(0)", 0),
        ("import sys; sys.exit('usage: greet')", "usage: greet"),
    ],
)
def test_a_hook_s_exit_passes_through_except_the_blocking_2(
    hooks: Path, monkeypatch: pytest.MonkeyPatch, body: str, code: str | int
) -> None:
    (hooks / "greet").write_text(body + "\n")

    assert run(monkeypatch, "greet") == code


def test_a_missing_hook_or_no_hook_name_fails_without_blocking(
    hooks: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(monkeypatch, "nope") == 1
    assert run(monkeypatch) == 1
    assert capsys.readouterr().err.count("ownpast-hook: ") == 2


def test_the_installed_command_runs_a_hook_of_this_package() -> None:
    command = Path(sys.executable).with_name("ownpast-hook")
    event = {"tool_name": "Read", "tool_input": {"file_path": "notes.txt"}, "cwd": "/"}

    done = subprocess.run([command, "recall-guard"], input=json.dumps(event), capture_output=True, text=True)

    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
