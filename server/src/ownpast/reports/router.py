import subprocess
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from ownpast.identities.registry import Principal
from ownpast.journal.exceptions import (
    DecisionsAlreadySentError,
    DecisionsNotFoundError,
    InvalidAnswerError,
    InvalidStoredDocumentError,
)
from ownpast.journal.schemas import CurationRowsSaved, DecisionsAnswer
from ownpast.journal.service import JournalService
from ownpast.reports.exceptions import ReportNotFoundError
from ownpast.reports.schemas import ReportDetail, ReportOpened, ReportSummary
from ownpast.reports.service import ReportService
from ownpast.reports.store import FileReportStore, report_key
from ownpast.security import PrincipalDep, require_admin

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


def get_report_service(request: Request, principal: PrincipalDep) -> ReportService:
    """The reports this caller may see: the admin all of them, an identity only its own folder."""
    return ReportService(FileReportStore(request.app.state.registry.roots_for(principal)))


ReportServiceDep = Annotated[ReportService, Depends(get_report_service)]


@router.get("", response_model=list[ReportSummary])
def list_reports(
    service: ReportServiceDep,
    kind: str | None = None,
    identity: str | None = None,
    tag: str | None = None,
    session: str | None = None,
) -> list[ReportSummary]:
    return service.list_reports(kind, identity, tag, session)


@router.get("/by-key/{key}", response_model=ReportDetail)
def get_report_by_key(key: str, service: ReportServiceDep) -> ReportDetail:
    try:
        return service.get_report_by_key(key)
    except ReportNotFoundError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err)) from err


@router.post("/{report_id:path}/open", response_model=ReportOpened)
def open_report(report_id: str, request: Request, service: ReportServiceDep) -> ReportOpened:
    """Open one of the caller's reports in the UI, in this machine's browser; the address comes back either way."""
    try:
        service.get_report(report_id)
    except ReportNotFoundError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err)) from err
    settings = request.app.state.settings
    url = f"{settings.public_url}/ui/reports/{report_key(report_id)}"
    try:
        request.app.state.open_url(url, settings.browser)
    except (OSError, subprocess.CalledProcessError) as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"could not open {url}: {err}") from err
    return ReportOpened(url=url)


@router.post("/{report_id:path}/answer", response_model=CurationRowsSaved)
def answer_decisions(
    report_id: str, body: DecisionsAnswer, request: Request, _: Annotated[Principal, Depends(require_admin)]
) -> CurationRowsSaved:
    """The user's answer on a decisions page: each named row's choice and note, and the page's sent stamp; once."""
    journal: JournalService = request.app.state.journal_service
    try:
        commit, warnings = journal.answer_decisions(report_id, body.rows)
    except DecisionsNotFoundError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err)) from err
    except (DecisionsAlreadySentError, InvalidStoredDocumentError) as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err)) from err
    except InvalidAnswerError as err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(err)) from err
    return CurationRowsSaved(commit=commit, warnings=warnings)


@router.get("/{report_id:path}", response_model=ReportDetail)
def get_report(report_id: str, service: ReportServiceDep) -> ReportDetail:
    try:
        return service.get_report(report_id)
    except ReportNotFoundError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err)) from err
