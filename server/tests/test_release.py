import http.client
import io
import json

import pytest
from fastapi.testclient import TestClient

from ownpast import __version__
from ownpast.health import release, router
from ownpast.health.release import changelog_url, fetch_latest, is_newer
from tests.conftest import CLAUDE_TOKEN, TOKEN

ADMIN = {"Authorization": f"Bearer {TOKEN}"}
URL = "/api/v1/health/release"


def bumped(version: str) -> str:
    major, minor, *_ = version.split(".")
    return f"{major}.{int(minor) + 1}.0"


@pytest.mark.parametrize(
    ("answer", "newer"), [(lambda: bumped(__version__), True), (lambda: __version__, False), (lambda: None, False)]
)
def test_the_check_names_pypi_s_latest_release_whether_it_is_newer_and_the_changelog(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, answer, newer: bool
) -> None:
    monkeypatch.setattr(router, "fetch_latest", answer)

    checked = client.post(URL, headers=ADMIN).json()

    assert checked == {"latest": answer(), "newer": newer, "changelog": changelog_url()}
    assert checked["changelog"].startswith("https://")


def test_only_the_admin_starts_a_check(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    asked = []
    monkeypatch.setattr(router, "fetch_latest", lambda: asked.append(1))

    assert client.post(URL).status_code == 401
    assert client.post(URL, headers={"Authorization": f"Bearer {CLAUDE_TOKEN}"}).status_code == 403
    assert asked == []


def test_versions_compare_by_their_numbers() -> None:
    assert is_newer("0.10.0", "0.9.1")
    assert not is_newer("0.9.0", "0.9.0")
    assert not is_newer("0.8.9", "0.9.0")
    assert not is_newer("1.0.0rc1", "0.9.0")


def answering(body: bytes | Exception):
    def urlopen(url: str, timeout: float) -> io.BytesIO:
        assert (url, timeout) == (release.PYPI_URL, release.TIMEOUT_SECONDS)
        if isinstance(body, Exception):
            raise body
        return io.BytesIO(body)

    return urlopen


@pytest.mark.parametrize(
    ("body", "latest"),
    [
        (json.dumps({"info": {"version": "1.2.3"}}).encode(), "1.2.3"),
        (b"{}", None),
        (b"not json", None),
        (b"[1]", None),
        (OSError("offline"), None),
        (http.client.IncompleteRead(b""), None),
    ],
)
def test_fetch_latest_reads_pypi_s_version_and_names_nothing_when_pypi_fails(
    monkeypatch: pytest.MonkeyPatch, body: bytes | Exception, latest: str | None
) -> None:
    monkeypatch.setattr(release.urllib.request, "urlopen", answering(body))

    assert fetch_latest() == latest
