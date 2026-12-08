import io
import json
import shutil
import subprocess
import sys
import urllib.error
from email.message import Message
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

import ownpast.cli.main as cli
from ownpast.cli.main import ForeignInstanceError, _open_or_say, running_instance
from ownpast.config import Settings

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def dev(settings: Settings) -> Settings:
    from dataclasses import replace

    return replace(settings, instance="dev")


def test_nothing_answering_means_start_one(dev: Settings) -> None:
    assert running_instance(dev, None) is False


def test_our_instance_answering_is_used(dev: Settings) -> None:
    assert running_instance(dev, {"app": "ownpast", "instance": "dev"}) is True


@pytest.mark.parametrize("health", [{"app": "ownpast", "instance": "live"}, {"app": "ownpast"}])
def test_another_or_an_unnamed_instance_is_refused(dev: Settings, health: dict[str, object]) -> None:
    with pytest.raises(ForeignInstanceError, match="refusing"):
        running_instance(dev, health)


def test_without_a_browser_to_open_the_address_is_printed_for_the_user(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_opener(url: str, browser: str | None) -> None:
        raise FileNotFoundError("xdg-open")

    monkeypatch.setattr("ownpast.cli.main.open_url", no_opener)

    with pytest.raises(typer.Exit):
        _open_or_say("http://ownpast.localhost:1111/ui/reports/abc", None)

    out = capsys.readouterr()
    assert out.out.strip() == "http://ownpast.localhost:1111/ui/reports/abc"
    assert "could not open a browser" in out.err


def test_the_state_dir_command_prints_the_instance_s_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("OWNPAST_STATE_DIR", str(tmp_path / "state"))

    result = CliRunner().invoke(cli.app, ["state-dir"])

    assert (result.exit_code, result.stdout.strip()) == (0, str(tmp_path / "state"))


def test_a_server_out_of_reach_that_cannot_be_started_here_says_how_to_allow_it(
    dev: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_write(folder: Path) -> None:
        raise OSError(30, "Read-only file system", str(folder))

    monkeypatch.setattr("ownpast.cli.main._probe", lambda settings: None)
    monkeypatch.setattr("ownpast.cli.main.make_state_dir", no_write)

    with pytest.raises(typer.Exit):
        cli._start_unless_running(dev)

    err = capsys.readouterr().err
    assert "sandbox" in err and f"{dev.host}:{dev.port}" in err and str(dev.state_dir) in err


@pytest.mark.parametrize(
    ("args", "query"),
    [(["--reason", "moved to acme/web"], "?reason=moved+to+acme%2Fweb"), (["--reason", ""], "?reason="), ([], "")],
)
def test_a_delete_sends_its_reason_to_ownpast(monkeypatch: pytest.MonkeyPatch, args: list[str], query: str) -> None:
    sent: list[str] = []

    class Answer:
        def __enter__(self) -> "Answer":
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def read(self) -> bytes:
            return b"{}"

    def urlopen(request: object, timeout: float) -> Answer:
        sent.append(request.full_url)  # type: ignore[attr-defined]
        return Answer()

    monkeypatch.setattr(cli, "_identity_token", lambda settings: "t")
    monkeypatch.setattr(cli, "_ensure_running", lambda settings: "running")
    monkeypatch.setattr(cli.urllib.request, "urlopen", urlopen)

    result = CliRunner().invoke(cli.app, ["memory", "delete", "acme/shop/feedback_x.md", *args])

    assert result.exit_code == 0
    assert sent[0].endswith("/api/v1/memory/memories/acme/shop/feedback_x.md" + query)


@pytest.mark.parametrize("args", [["journal", "discarded"], ["memory", "where"], ["show", "private-x:journal/a.json"]])
def test_a_refused_read_prints_one_line_and_no_traceback(monkeypatch: pytest.MonkeyPatch, args: list[str]) -> None:
    def urlopen(request: object, timeout: float) -> None:
        body = io.BytesIO(b'{"detail":"missing or wrong token"}')
        raise urllib.error.HTTPError("http://x", 401, "Unauthorized", Message(), body)

    monkeypatch.setattr(cli, "_identity_token", lambda settings: "t")
    monkeypatch.setattr(cli, "_ensure_running", lambda settings: "running")
    monkeypatch.setattr(cli.urllib.request, "urlopen", urlopen)

    result = CliRunner().invoke(cli.app, args)

    assert result.stderr == 'running\nownpast refused it (401): {"detail":"missing or wrong token"}\n'
    assert result.exit_code == 1


def test_a_move_posts_its_paths_target_and_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    posted: list[tuple[str, dict[str, object]]] = []
    monkeypatch.setattr(cli, "_identity_token", lambda settings: "t")
    monkeypatch.setattr(cli, "_post_to_ownpast", lambda settings, path, body, token: posted.append((path, body)))

    args = ["memory", "move", "acme/shop/feedback_x.md", "acme/shop/reference_y.md", "--to", "", "--reason", "global"]
    result = CliRunner().invoke(cli.app, args)

    assert result.exit_code == 0, result.output
    assert posted == [
        (
            "/api/v1/memory/memories/move",
            {"paths": ["acme/shop/feedback_x.md", "acme/shop/reference_y.md"], "to": "", "reason": "global"},
        )
    ]


@pytest.mark.parametrize(("app", "found"), [("ownpast", True), ("whaat", True), ("something-else", False)])
def test_a_server_answering_under_either_name_counts_as_running(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, app: str, found: bool
) -> None:
    class Answer:
        def __enter__(self) -> "Answer":
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps({"app": app}).encode()

    monkeypatch.setattr(cli.urllib.request, "urlopen", lambda url, timeout: Answer())

    assert (cli._probe(Settings(shared_roots={}, identities={}, state_dir=tmp_path)) is not None) is found


def test_the_command_still_runs_under_its_old_name() -> None:
    old = Path(sys.executable).parent / "whaat"
    assert old.is_file(), "the whaat console script is not installed"

    result = subprocess.run([str(old), "--help"], capture_output=True, text=True)

    assert (result.returncode, "openapi" in result.stdout, "connect" in result.stdout) == (0, True, True)


def test_the_plugin_script_under_its_old_name_runs_the_ownpast_cli() -> None:
    forwarder = REPO / "connectors" / "claude_code" / "scripts" / "whaat"

    result = subprocess.run([str(forwarder), "state-dir", "--help"], capture_output=True, text=True)

    assert (result.returncode, "state folder" in result.stdout) == (0, True)


def executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def run_plugin_script(script: Path, tmp_path: Path, installed_as: str | None = "bin/ownpast") -> str:
    """The plugin's CLI script, with a uv that names `tmp_path/tools` as its tool folder and echoes anything else."""
    tools = tmp_path / "tools"
    executable(
        tmp_path / "bin" / "uv",
        f'#!/bin/sh\nif [ "$1 $2" = "tool dir" ]; then echo "{tools}"; else echo "uv $*"; fi\n',
    )
    if installed_as:
        executable(tools / "ownpast" / installed_as, '#!/bin/sh\necho "installed ownpast $*"\n')
    result = subprocess.run(
        [str(script), "state-dir"],
        env={"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin", "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() or result.stderr.strip()


def test_the_plugin_script_in_a_checkout_runs_the_checkouts_cli(tmp_path: Path) -> None:
    plugin = REPO / "connectors" / "claude_code"

    assert run_plugin_script(plugin / "scripts" / "ownpast", tmp_path) == (
        f"uv run --quiet --project {plugin}/../../server ownpast state-dir"
    )


def test_the_plugin_script_outside_a_checkout_runs_the_uv_tool_installs_cli(tmp_path: Path) -> None:
    plugin = tmp_path / "site-packages" / "ownpast" / "connector"
    shutil.copytree(REPO / "connectors" / "claude_code" / "scripts", plugin / "scripts")

    assert run_plugin_script(plugin / "scripts" / "ownpast", tmp_path) == "installed ownpast state-dir"


def test_the_plugin_script_outside_a_checkout_runs_a_windows_tool_installs_cli(tmp_path: Path) -> None:
    plugin = tmp_path / "site-packages" / "ownpast" / "connector"
    shutil.copytree(REPO / "connectors" / "claude_code" / "scripts", plugin / "scripts")

    assert run_plugin_script(plugin / "scripts" / "ownpast", tmp_path, "Scripts/ownpast.exe") == (
        "installed ownpast state-dir"
    )


def test_the_plugin_script_without_a_tool_install_names_the_posix_cli_it_looked_for(tmp_path: Path) -> None:
    plugin = tmp_path / "site-packages" / "ownpast" / "connector"
    shutil.copytree(REPO / "connectors" / "claude_code" / "scripts", plugin / "scripts")

    error = run_plugin_script(plugin / "scripts" / "ownpast", tmp_path, installed_as=None)

    assert "ownpast/bin/ownpast" in error and "Scripts" not in error


def test_the_plugin_script_reads_uvs_tool_folder_without_colour_codes_when_colour_is_forced(tmp_path: Path) -> None:
    plugin = tmp_path / "site-packages" / "ownpast" / "connector"
    shutil.copytree(REPO / "connectors" / "claude_code" / "scripts", plugin / "scripts")
    executable(tmp_path / "tools" / "ownpast" / "bin" / "ownpast", '#!/bin/sh\necho "installed ownpast $*"\n')
    uv = shutil.which("uv")
    assert uv

    result = subprocess.run(
        [str(plugin / "scripts" / "ownpast"), "state-dir"],
        env={
            "PATH": f"{Path(uv).parent}:/usr/bin:/bin",
            "HOME": str(tmp_path),
            "UV_TOOL_DIR": str(tmp_path / "tools"),
            "FORCE_COLOR": "1",
        },
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.stdout.strip() == "installed ownpast state-dir", result.stderr


def test_the_plugin_script_copied_beside_a_server_folder_still_runs_the_uv_tool_installs_cli(tmp_path: Path) -> None:
    plugin = tmp_path / "state" / "connector"
    shutil.copytree(REPO / "connectors" / "claude_code" / "scripts", plugin / "scripts")
    (tmp_path / "server").mkdir()
    (tmp_path / "server" / "pyproject.toml").write_text("")

    assert run_plugin_script(plugin / "scripts" / "ownpast", tmp_path) == "installed ownpast state-dir"


def test_the_committed_api_contract_is_what_the_openapi_command_prints(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("OWNPAST_STATE_DIR", str(tmp_path / "state"))

    result = CliRunner().invoke(cli.app, ["openapi"])

    assert result.exit_code == 0
    assert result.stdout == (REPO / "openapi.json").read_text(), (
        "openapi.json is behind the code: run `uv run ownpast openapi > ../openapi.json`, then `pnpm api` in ui/"
    )


@pytest.mark.parametrize("flag", ["--version", "-v"])
def test_the_cli_prints_its_version(flag: str) -> None:
    result = CliRunner().invoke(cli.app, [flag])

    assert (result.exit_code, result.output) == (0, f"ownpast {cli.__version__}\n")


@pytest.mark.parametrize(("args", "suffix"), [([], ""), (["force=1"], " force=1")])
def test_a_recall_open_names_a_forced_open_on_its_opened_line(
    monkeypatch: pytest.MonkeyPatch, args: list[str], suffix: str
) -> None:
    opened = {"file": "acme/shop/feedback_x.md", "path": "/m/acme/shop/feedback_x.md", "text": None}
    monkeypatch.setattr(cli, "_recall", lambda op, payload: opened)

    result = CliRunner().invoke(cli.app, ["memory", "open", "file=acme/shop/feedback_x.md", "because=x", *args])

    assert result.exit_code == 0, result.output
    assert result.output.splitlines()[0] == "opened: acme/shop/feedback_x.md -> /m/acme/shop/feedback_x.md" + suffix


@pytest.mark.parametrize("args", [["-h"], ["memory", "-h"], ["memory", "open", "-h"]])
def test_minus_h_prints_the_help_as_help_does(args: list[str]) -> None:
    short, long = (CliRunner().invoke(cli.app, [*args[:-1], flag]) for flag in ("-h", "--help"))

    assert (short.exit_code, short.output) == (0, long.output)
    assert "Usage: " in short.output
