from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from ownpast.curation import guards
from ownpast.identities.registry import IdentityRegistry
from ownpast.journal.exceptions import (
    CurationReportNotFoundError,
    DecisionsAlreadySentError,
    DecisionsNotFoundError,
    InvalidStoredDocumentError,
    UndecidedRowsError,
    UnknownIdentityError,
    UnknownRowsError,
)
from ownpast.journal.schemas import (
    CurationAppliedCall,
    CurationReport,
    CurationRowsSaved,
    DecisionsCollectCall,
    DecisionsCollected,
    DecisionsSave,
    JournalEntry,
    SavedCurationReport,
    SavedDecisions,
    SavedJournalEntry,
    SavedSessionReport,
    SessionReport,
)
from ownpast.journal.service import JournalService
from ownpast.memory.service import MEMORY_DIR
from ownpast.security import require_identity

router = APIRouter(prefix="/api/v1/journal", tags=["journal"])


def get_journal_service(request: Request) -> JournalService:
    service: JournalService = request.app.state.journal_service
    return service


JournalServiceDep = Annotated[JournalService, Depends(get_journal_service)]
IdentityDep = Annotated[str, Depends(require_identity)]


@router.post("/entries", response_model=SavedJournalEntry, status_code=status.HTTP_201_CREATED)
def save_journal_entry(entry: JournalEntry, service: JournalServiceDep, identity: IdentityDep) -> SavedJournalEntry:
    try:
        return service.save_entry(entry, identity)
    except UnknownIdentityError as err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(err)) from err
    except InvalidStoredDocumentError as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err)) from err


@router.post("/session-reports", response_model=SavedSessionReport, status_code=status.HTTP_201_CREATED)
def save_session_report(report: SessionReport, service: JournalServiceDep, identity: IdentityDep) -> SavedSessionReport:
    try:
        return service.save_session_report(report, identity)
    except UnknownIdentityError as err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(err)) from err
    except InvalidStoredDocumentError as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err)) from err


@router.post("/curation-reports", response_model=SavedCurationReport, status_code=status.HTTP_201_CREATED)
def save_curation_report(
    request: Request, report: CurationReport, service: JournalServiceDep, identity: IdentityDep
) -> SavedCurationReport:
    """memory-curation's report: one per day in the identity's private folder; a later save that day replaces it. A
    row without what its actions require (a target, evidence, an existing memory) is refused, each named."""
    registry: IdentityRegistry = request.app.state.registry
    if identity in registry.folders():
        refused = guards.problems(str(registry.folder_of(identity) / MEMORY_DIR), report.report.rows)
        if refused:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=refused)
    try:
        return service.save_curation_report(report, identity)
    except UnknownIdentityError as err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(err)) from err
    except InvalidStoredDocumentError as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err)) from err


@router.post("/curation-reports/applied", response_model=CurationRowsSaved)
def save_curation_applied(
    call: CurationAppliedCall, service: JournalServiceDep, identity: IdentityDep
) -> CurationRowsSaved:
    """apply-rows' Applied cells on the identity's own curation report; the rest of the report stays as it is."""
    try:
        _, commit, warnings = service.save_curation_applied(call.report_id, identity, call.rows)
    except CurationReportNotFoundError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err)) from err
    except (UnknownRowsError, UndecidedRowsError) as err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(err)) from err
    except InvalidStoredDocumentError as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err)) from err
    return CurationRowsSaved(commit=commit, warnings=warnings)


@router.post("/decisions", response_model=SavedDecisions, status_code=status.HTTP_201_CREATED)
def save_decisions(page: DecisionsSave, service: JournalServiceDep, identity: IdentityDep) -> SavedDecisions:
    """A decisions page in the identity's private folder, one per session and slug; saving it again replaces its
    questions until the user answered it (then 409)."""
    try:
        return service.save_decisions(page, identity)
    except UnknownIdentityError as err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(err)) from err
    except (DecisionsAlreadySentError, InvalidStoredDocumentError) as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err)) from err


@router.post("/decisions/collect", response_model=DecisionsCollected)
def collect_decisions(
    call: DecisionsCollectCall, service: JournalServiceDep, identity: IdentityDep
) -> DecisionsCollected:
    """The waiting session's call on its own page: `sent` false until the user answered; then the answer as lines."""
    try:
        return service.collect_decisions(call.report_id, identity)
    except DecisionsNotFoundError as err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err)) from err
    except InvalidStoredDocumentError as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err)) from err
