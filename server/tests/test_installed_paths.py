import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "src" / "ownpast"
PRINT_LOOKUPS = """
import json, pathlib, ownpast, ownpast.agent, ownpast.config, ownpast.memory.curation_brief as brief
print(json.dumps({
    "package": ownpast.__file__,
    "ui": str(ownpast.config.load_settings(pathlib.Path("no-settings.json")).ui_dir),
    "connector": str(ownpast.agent.CONNECTOR),
    "curation skill": str(brief.SKILL_DIR),
    "curation cli": str(brief.CLI),
}))
"""
LOOKUPS = [
    ("ui", "ui/dist", "ui_dist"),
    ("connector", "connectors/claude_code", "connector"),
    ("curation skill", "connectors/claude_code/skills/memory-curation", "connector/skills/memory-curation"),
    ("curation cli", "connectors/claude_code/scripts/ownpast", "connector/scripts/ownpast"),
]


def lookups(site: Path) -> dict[str, str]:
    """The paths the package at `site` reads, with the build's copies of the UI and the connector inside it."""
    shutil.copytree(SOURCE, site / "ownpast", ignore=shutil.ignore_patterns("__pycache__", "ui_dist", "connector"))
    (site / "ownpast" / "ui_dist").mkdir()
    (site / "ownpast" / "connector").mkdir()
    env = {name: value for name, value in os.environ.items() if not name.startswith(("OWNPAST_", "WHAAT_"))}
    result = subprocess.run(
        [sys.executable, "-c", PRINT_LOOKUPS],
        env={**env, "PYTHONPATH": str(site), "OWNPAST_STATE_DIR": str(site / "state")},
        cwd=site,
        capture_output=True,
        text=True,
        check=True,
    )
    found: dict[str, str] = json.loads(result.stdout)
    assert found.pop("package") == str(site / "ownpast" / "__init__.py")
    return found


@pytest.fixture(scope="module")
def checkout(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, str]]:
    repo = tmp_path_factory.mktemp("checkout").resolve()
    (repo / "server").mkdir()
    (repo / "server" / "pyproject.toml").write_text("")
    return repo, lookups(repo / "server" / "src")


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, str]]:
    site = tmp_path_factory.mktemp("tool").resolve() / "lib" / "python3.11" / "site-packages"
    return site, lookups(site)


@pytest.mark.parametrize(("lookup", "in_checkout", "in_package"), LOOKUPS)
def test_a_checkout_reads_its_own_folders_even_when_the_build_copied_them_into_the_package(
    checkout: tuple[Path, dict[str, str]], lookup: str, in_checkout: str, in_package: str
) -> None:
    repo, found = checkout

    assert found[lookup] == str(repo / in_checkout)


@pytest.mark.parametrize(("lookup", "in_checkout", "in_package"), LOOKUPS)
def test_an_installed_package_reads_the_copies_the_build_put_into_it(
    installed: tuple[Path, dict[str, str]], lookup: str, in_checkout: str, in_package: str
) -> None:
    site, found = installed

    assert found[lookup] == str(site / "ownpast" / in_package)
