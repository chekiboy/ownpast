import hashlib
import importlib.machinery
import importlib.util
import os
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ownpast.config import SETTING_PREFIXES, Settings
from ownpast.main import create_app

TOKEN = "test-token"
CLAUDE_TOKEN = "claude-test-token"
HOOKS = Path(__file__).resolve().parents[2] / "connectors" / "claude_code" / "hooks"
CHECKOUT_HOOK_RUNNER = "${CLAUDE_PLUGIN_ROOT}/../../server/.venv/bin/ownpast-hook"


def load_hook(monkeypatch: pytest.MonkeyPatch, file_name: str) -> types.ModuleType:
    monkeypatch.syspath_prepend(str(HOOKS))
    loader = importlib.machinery.SourceFileLoader(file_name.replace("-", "_"), str(HOOKS / file_name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    artifacts = tmp_path / "artifacts"
    legacy_state = tmp_path / "legacy"
    claude = tmp_path / "claude-archive"
    second = tmp_path / "second-archive"
    write(
        artifacts / "reviews/acme/shop/ABC-101/20261028-remove-metrics.md",
        "# Review: ABC-101\n\n## Context pin\n\n- Repository: shop\n\n## Verdict: Approve\n\nShip it.\n",
    )
    write(artifacts / "reviews/acme/shop/ABC-102/20261027-v2-development.md", "# Development: ABC-102\n")
    write(legacy_state / "memory-curation/2026-10-26.md", "# Memory curation — 2026-10-26\n\n27 rows.\n")
    write(legacy_state / "memory-curation/2026-10-26.sent.jsonl", "{}\n")
    write(
        claude / "session-reports/2026-10-28_session-report_4c2f638a_abc-102-and-skills.md",
        "# Session — ABC-102\n\n- Type: session report\n- Repo: acme/tools (main)\n",
    )
    write(
        claude / "journal/2026-10-29_38e0994a.md",
        "# 2026-10-29 · session 38e0994a\n\n## 08:26\n- Reviewed three MRs.\n",
    )
    write(claude / ".private", "")
    write(second / "journal/2026-10-29_5011e7aa.md", "# 2026-10-29 · session 5011e7aa\n\n## 09:00\n- First day.\n")
    write(second / ".private", "")
    write(tmp_path / "state/tokens/claude", hashlib.sha256(CLAUDE_TOKEN.encode()).hexdigest())
    return Settings(
        shared_roots={"artifacts": artifacts, "legacy": legacy_state},
        shared_report_dirs={"artifacts": ("reviews", "investigations"), "legacy": ("memory-curation",)},
        identities={"claude": claude, "second": second},
        state_dir=tmp_path / "state",
        default_identity="claude",
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings, TOKEN))


@pytest.fixture(autouse=True)
def no_machine_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never read this machine's settings (its live identities, token, port): a test sets what it needs."""
    for name in list(os.environ):
        if name.startswith(SETTING_PREFIXES):
            monkeypatch.delenv(name)
