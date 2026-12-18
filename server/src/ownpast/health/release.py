"""Whether a newer Ownpast release is out, asked of PyPI."""

import http.client
import json
import urllib.request
from importlib.metadata import metadata

PYPI_URL = "https://pypi.org/pypi/ownpast/json"
TIMEOUT_SECONDS = 5.0


def fetch_latest() -> str | None:
    """The latest version on PyPI."""
    try:
        with urllib.request.urlopen(PYPI_URL, timeout=TIMEOUT_SECONDS) as response:
            return str(json.load(response)["info"]["version"])
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        return None


def is_newer(latest: str, running: str) -> bool:
    """Whether `latest` is a later release than `running`; False when either is not plain dotted numbers."""
    try:
        return tuple(map(int, latest.split("."))) > tuple(map(int, running.split(".")))
    except ValueError:
        return False


def changelog_url() -> str | None:
    """The changelog link the installed package names in its metadata."""
    urls = metadata("ownpast").get_all("Project-URL") or []
    return next((url.split(",", 1)[1].strip() for url in urls if url.lower().startswith("changelog,")), None)
