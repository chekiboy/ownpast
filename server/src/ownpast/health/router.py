from functools import cache
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from ownpast import __version__
from ownpast.config import REPO_ROOT
from ownpast.health.release import changelog_url, fetch_latest, is_newer
from ownpast.identities.registry import Principal
from ownpast.platform.repo_key import git_output
from ownpast.security import require_admin

# the name a server answers its health with; "whaat" is how a server before 0.6 answers
APP_NAMES = ("ownpast", "whaat")

router = APIRouter(prefix="/api/v1/health", tags=["health"])


class Health(BaseModel):
    status: str
    app: str
    version: str
    commit: str | None = Field(
        description='The short hash of the code this server runs, "+dirty" when it has uncommitted changes;'
        " null unless the code runs from the top of a git checkout."
    )
    instance: str
    started: int = Field(description="When this server process started, in Unix seconds; a restart changes it.")


def commit_of(root: Path) -> str | None:
    """None unless `root` is the top of a git checkout: an installed package can sit inside someone else's repository,
    such as a home folder kept in git, whose commit is not this code's."""
    top = git_output(root, "rev-parse", "--show-toplevel")
    if top is None or Path(top).resolve() != root.resolve():
        return None
    commit = git_output(root, "rev-parse", "--short", "HEAD")
    if commit and git_output(root, "status", "--porcelain", "--untracked-files=no"):
        return f"{commit}+dirty"
    return commit


@cache
def code_commit() -> str | None:
    """Read once, as create_app starts the server, so it names the code the running process loaded."""
    return commit_of(REPO_ROOT)


@router.get("", response_model=Health)
def get_health(request: Request) -> Health:
    return Health(
        status="ok",
        app=APP_NAMES[0],
        version=__version__,
        commit=code_commit(),
        instance=request.app.state.settings.instance,
        started=request.app.state.started,
    )


class Release(BaseModel):
    latest: str | None = Field(description="The latest version on PyPI; null when PyPI did not answer.")
    newer: bool = Field(description="Whether it is a later release than the one this server runs.")
    changelog: str | None = Field(description="The changelog link the installed package names.")


@router.post("/release", response_model=Release)
def check_release(_: Annotated[Principal, Depends(require_admin)]) -> Release:
    """Ask PyPI for the latest release."""
    latest = fetch_latest()
    return Release(latest=latest, newer=bool(latest and is_newer(latest, __version__)), changelog=changelog_url())


class Restart(BaseModel):
    ui_built: bool = Field(
        description="Whether `pnpm build` rebuilt the checkout's UI first; false for an `OWNPAST_UI_DIR`."
    )


@router.post(
    "/restart",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=Restart,
    responses={409: {"description": "The UI build failed; the server keeps running, and the detail ends its output."}},
)
def restart_server(request: Request, _: Annotated[Principal, Depends(require_admin)]) -> Restart:
    """Build the checkout's UI, then restart the server with the code on disk a moment after this answer; the UI waits
    for a new `started`. A failed build leaves the running server as it is."""
    build = request.app.state.build_ui()
    if build.error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=build.error)
    request.app.state.restart()
    return Restart(ui_built=build.built)


@router.post("/stop", status_code=status.HTTP_202_ACCEPTED)
def stop_server(request: Request, _: Annotated[Principal, Depends(require_admin)]) -> None:
    """Stop the server a moment after this answer, as Ctrl-C would; it starts again only from outside (the app or
    `ownpast serve`)."""
    request.app.state.stop()
