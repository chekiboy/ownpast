from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from ownpast.reports.types.base import AtomDatetime
from ownpast.reports.types.decisions import DecisionsContent
from ownpast.reports.types.journal import JournalContent
from ownpast.reports.types.memory_curation import CurationReportContent
from ownpast.reports.types.session_report import SessionReportContent

# waiting: a decisions page the user has not answered yet
ReportState = Literal["done", "applied", "waiting"]
EnvelopeSource = Literal["meta", "embedded", "derived"]


class Envelope(BaseModel):
    v: int = 1
    kind: str
    title: str
    created_date: date | None = None
    created_at: AtomDatetime | None = None
    session: str | None = None
    repo: str | None = None
    ticket: str | None = None
    writer: str | None = None
    identity: str | None = None
    tags: list[str] = Field(default_factory=list)


class ReportSummary(BaseModel):
    id: str
    key: str = Field(description="An opaque handle for the report, so a URL does not show its path.")
    root: str
    path: str
    envelope: Envelope
    envelope_source: EnvelopeSource
    private: bool
    state: ReportState
    warnings: list[str]


class ReportSection(BaseModel):
    heading: str
    level: int
    markdown: str


class ReportBody(BaseModel):
    format: Literal["markdown"] = "markdown"
    title: str
    pins: list[str]
    sections: list[ReportSection]


ReportContent = Annotated[
    ReportBody | JournalContent | SessionReportContent | CurationReportContent | DecisionsContent,
    Field(discriminator="format"),
]


class ReportDetail(ReportSummary):
    body: ReportContent


class ReportOpened(BaseModel):
    url: str = Field(description="The report's address in the UI.")
