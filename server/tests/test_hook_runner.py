import json
import subprocess
import sys
from pathlib import Path

import pytest

from ownpast import hook_runner as runner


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
    try:
        runner.main()
    except SystemExit as stop:
        return stop.code
    return 0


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


@pytest.mark.parametrize(("argv", "error"), [(["nope"], "hooks/nope"), ([], "IndexError")])
def test_a_missing_hook_or_hook_name_ends_with_1_and_names_the_error(argv: list[str], error: str) -> None:
    command = Path(sys.executable).with_name("ownpast-hook")

    done = subprocess.run([command, *argv], capture_output=True, text=True)

    assert done.returncode == 1
    assert error in done.stderr


def test_the_installed_command_runs_a_hook_of_this_package() -> None:
    command = Path(sys.executable).with_name("ownpast-hook")
    event = {"tool_name": "Read", "tool_input": {"file_path": "notes.txt"}, "cwd": "/"}

    done = subprocess.run([command, "recall-guard"], input=json.dumps(event), capture_output=True, text=True)

    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
