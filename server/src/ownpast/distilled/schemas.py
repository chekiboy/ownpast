from pydantic import BaseModel, ConfigDict, Field


class Labelled(BaseModel):
    label: str
    color: str


class DistilledNode(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    type: str
    label: str
    detail: str = ""
    date: str = ""
    mem: str | None = None


class DistilledEdge(BaseModel):
    source: str
    target: str
    kind: str


class HeatRow(BaseModel):
    id: str
    label: str
    ep: list[int] = Field(description="The batches (1-based) with a named case.")
    mention: list[int] = Field(description="The batches where it is only mentioned.")
    verdict: str
    note: str


class Phase(BaseModel):
    span: str
    title: str
    me: str
    user: str | None = None


class LadderStep(BaseModel):
    date: str
    text: str


class ChangedView(BaseModel):
    date: str
    old: str
    new: str


class HubSession(BaseModel):
    id: str
    date: str
    n: str
    text: str


class DistilledGraph(BaseModel):
    """distilled/graph/graph.json: the distillate's nodes and edges, and its analysis sets."""

    model_config = ConfigDict(extra="allow")

    types: dict[str, Labelled]
    kinds: dict[str, Labelled]
    nodes: list[DistilledNode]
    edges: list[DistilledEdge]
    first: str = ""
    batches: list[str] = []
    heat: list[HeatRow] = []
    phases: list[Phase] = []
    ladder: list[LadderStep] = []
    changed: list[ChangedView] = []
    hubs: list[HubSession] = []


class ReadingParagraph(BaseModel):
    lead: str
    text: str


class Reading(BaseModel):
    """A reading of the distillate's analysis, with its caveats, kept as data in graph/reading.json."""

    title: str
    paragraphs: list[ReadingParagraph]
    caveats: list[str]


class DistilledAnalysis(BaseModel):
    """The distillate's analysis sets for the memory page's analysis view, with the span they cover."""

    first: str = Field(description="The distillate's first day: the graph's own `first`, else its earliest node date.")
    last: str = Field(description="The latest node date, the span's end.")
    batches: list[str]
    heat: list[HeatRow]
    phases: list[Phase]
    ladder: list[LadderStep]
    changed: list[ChangedView]
    hubs: list[HubSession]
    reading: Reading | None
