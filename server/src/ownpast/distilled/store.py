"""An identity's distillate, static data in its private folder: `distilled/` holds `layers/`, `graph/`, `pilot/` and
`notes/`, sorted by kind."""

from pathlib import Path

from ownpast.distilled.schemas import DistilledAnalysis, DistilledGraph, Reading

DISTILLED_DIR = "distilled"
GRAPH_FILE = Path("graph") / "graph.json"
READING_FILE = Path("graph") / "reading.json"


def load_graph(folder: Path) -> DistilledGraph | None:
    """The identity's distillate graph, or None when it has none."""
    path = folder / DISTILLED_DIR / GRAPH_FILE
    if not path.is_file():
        return None
    return DistilledGraph.model_validate_json(path.read_text(encoding="utf-8"))


def load_analysis(folder: Path) -> DistilledAnalysis | None:
    """The analysis sets of the identity's distillate and the reading of them, or None when it keeps no distillate."""
    graph = load_graph(folder)
    if graph is None:
        return None
    reading = folder / DISTILLED_DIR / READING_FILE
    dates = [n.date for n in graph.nodes if n.date]
    return DistilledAnalysis(
        first=graph.first or min(dates, default=""),
        last=max(dates, default=""),
        batches=graph.batches,
        heat=graph.heat,
        phases=graph.phases,
        ladder=graph.ladder,
        changed=graph.changed,
        hubs=graph.hubs,
        reading=Reading.model_validate_json(reading.read_text(encoding="utf-8")) if reading.is_file() else None,
    )
