"""memory-validity and memory-outcome on one identity's memory: scores, read and outcome logs, the Read hook's note.

A score starts at the `source` weight and loses 0.2 per 30 days since its anchor: the latest of `confirmed` and the
file's first commit, moved to each day it held. A use within 30 days of the previous one moves the anchor to that day; a
use after a longer silence moves it forward by one week only. A memory without a `source` weighs
0.9, or 0.8 when it is a codebase's fact or recipe (a repo dir's `project` or `reference`), which the code can outdate.
A superseded file without an index line is history and is not scored. The logs
(memory-reads.log, memory-outcomes.log: one tab-separated line per event) and memory-validity.json sit in the
identity's state dir. The personal dir is left out everywhere: it is not scored,
its reads are not logged, and its outcomes are not recorded.
"""

import datetime
import json
import os
import re
import subprocess
import tempfile
from typing import NamedTuple

from ownpast.identities.registry import STATE_DIR_NAME
from ownpast.memory.layout import DIR_MODE, INDEX_NAME, MEMORY_MAP, PERSONAL, PERSONAL_DIR
from ownpast.memory.recall import Roots, index_entry, log_events

SOURCE_BASE: dict[str | None, float] = {"measured": 1.0, "user-decision": 1.0, "inference": 0.75, None: 0.9}
UNSET_CODE_BASE = 0.8
CODE_TYPES = ("project", "reference")
DECAY_DAYS = 30
DECAY_PER_DAY = 0.2 / DECAY_DAYS
HELD_AFTER_SILENCE_DAYS = 7
LEVELS = ((0.8, "certain"), (0.6, "likely"), (0.4, "uncertain"), (0.0, "stale"))
UNQUOTED_FIELDS = ("source", "confirmed", "supersedes")
SCORES_FILE = "memory-validity.json"
READS_LOG = "memory-reads.log"
OUTCOMES_LOG = "memory-outcomes.log"
OUTCOMES = ("held", "misled", "irrelevant")
UNJUDGED = "unjudged"
RECORDABLE = (*OUTCOMES, UNJUDGED)
ORIGINS_FILE = "memory-origins.json"
WEAK_TRUTH = "⚠ Weak truthness: {why}."


class OutcomeError(ValueError):
    """A call memory-outcome would refuse, with its message."""


def is_personal(rel: str) -> bool:
    return rel == PERSONAL_DIR or rel.startswith(PERSONAL_DIR + os.sep)


def git(directory: str, *args: str) -> str | None:
    try:
        result = subprocess.run(["git", "-C", directory, *args], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def parse(path: str) -> tuple[dict[str, str] | None, str]:
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if not m:
        return None, text
    fm: dict[str, str] = {}
    for line in m.group(1).splitlines():
        kv = re.match(r"\s*(\w+):\s*(.*)", line)
        if kv:
            value = kv.group(2).strip()
            fm.setdefault(kv.group(1), value.strip("\"'") if kv.group(1) in UNQUOTED_FIELDS else value)
    return fm, m.group(2)


def index_entries(idx: str) -> dict[str, str]:
    entries = {}
    if os.path.exists(idx):
        with open(idx, encoding="utf-8") as handle:
            for line in handle:
                entry = index_entry(line)
                if entry and "/" not in entry.file:
                    entries[entry.file] = entry.trigger
    return entries


def load_origins(store: str) -> dict[str, dict[str, str]]:
    """The source dates a migration carried in (state/memory-origins.json beside the memory dir): per path as it was
    imported, the source's first and last commit day and the import day."""
    try:
        with open(os.path.join(os.path.dirname(store), STATE_DIR_NAME, ORIGINS_FILE), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def commit_dates(store: str) -> tuple[dict[str, str], dict[str, str]]:
    """Per current path: the day it was first added and the day it last changed, as `commit_times` finds them."""
    added, last = commit_times(store)
    return days_of(added), days_of(last)


def days_of(times: dict[str, str]) -> dict[str, str]:
    return {path: time[:10] for path, time in times.items()}


class Change(NamedTuple):
    when: str  # the commit's ISO time
    status: str  # A, M, D, or R<similarity> for a rename or move
    paths: tuple[str, ...]  # the path, or the old and the new one of a rename


def store_log(store: str) -> list[Change]:
    """Every change of a file in the store's history, oldest first, a moved file followed as a rename. `--relative`
    limits the log to the memory dir and names paths from it, as in a store that is its own repo; `-z` keeps a path
    with quotes or non-ASCII letters as it is."""
    out = git(store, "log", "--relative", "-M", "--reverse", "--format=@%cI", "-z", "--name-status") or ""
    changes: list[Change] = []
    when = None
    tokens = iter(out.split("\0"))
    for token in tokens:
        token = token.strip("\n")
        if token.startswith("@"):
            when = token[1:]
        elif when and token:
            count = 2 if token[0] in "RC" else 1
            changes.append(Change(when, token, tuple(next(tokens, "").strip("\n") for _ in range(count))))
    return changes


def commit_times(store: str) -> tuple[dict[str, str], dict[str, str]]:
    """Per current path: when it was first added (followed across renames and moves) and when it last changed, as ISO
    commit times. A file a migration brought in keeps its source's days: the import commit counts as neither its first
    nor its last change. A move that leaves the content as it was (R100) is not a change either, so a misled stays
    counted."""
    origins = load_origins(store)
    added: dict[str, str] = {}
    last: dict[str, str] = {}
    for day, status, paths in store_log(store):
        path = paths[-1]
        if status.startswith("R") and len(paths) == 2:
            added[path] = added.pop(paths[0], day)
            before = last.pop(paths[0], None)
            if status == "R100" and before is not None:
                last[path] = before
                continue
        elif status.startswith("D"):
            added.pop(path, None)
            last.pop(path, None)
            continue
        elif path not in added and (origin := origins.get(path)) and origin.get("imported") == day[:10]:
            added[path] = origin.get("added") or day
            last[path] = origin.get("last") or day
            continue
        else:
            added.setdefault(path, day)
        last[path] = day
    return added, last


def recall_outcomes(state: str, changed: dict[str, str]) -> tuple[dict[str, list[str]], dict[str, dict[str, int]]]:
    """From the outcome log, per memory name: the days it held, in order, and the outcome counts since the memory last
    changed, each session counted once per outcome."""
    path = os.path.join(state, OUTCOMES_LOG)
    held: dict[str, set[str]] = {}
    counts: dict[str, dict[str, int]] = {}
    seen: set[tuple[str, str, str]] = set()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                parts = line.rstrip("\n").split("\t")
                if len(parts) != 4:
                    continue
                day, outcome, rel, session = parts
                stem = os.path.basename(rel)[:-3]
                if stem not in changed:
                    continue
                if _after(day, changed[stem]) and (stem, outcome, session) not in seen:
                    seen.add((stem, outcome, session))
                    counts.setdefault(stem, {}).setdefault(outcome, 0)
                    counts[stem][outcome] += 1
                if outcome == "held":
                    held.setdefault(stem, set()).add(day[:10])
    return {stem: sorted(days) for stem, days in held.items()}, counts


def _after(event: str, change: str) -> bool:
    """An outcome logged after the change: by the second when both carry a time (the same second counts, as a commit
    and an outcome on it can share one), else by the day, strictly, since an outcome of the change's own day may have
    come before it."""
    if len(event) > 10 and len(change) > 10:
        return datetime.datetime.fromisoformat(event) >= datetime.datetime.fromisoformat(change)
    return event[:10] > change[:10]


def as_date(value: object) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def code_memory(rel: str, fm: dict[str, str]) -> bool:
    """A codebase's fact or recipe: a `project` or `reference` memory in a repo dir."""
    return len(rel.replace(os.sep, "/").split("/")) > 2 and fm.get("type") in CODE_TYPES


def source_weight(rel: str, fm: dict[str, str]) -> float:
    source = fm.get("source")
    if source and source in SOURCE_BASE:
        return SOURCE_BASE[source]
    return UNSET_CODE_BASE if code_memory(rel, fm) else SOURCE_BASE[None]


def misled_since_change(roots: Roots, rels: list[str]) -> set[str]:
    """Those of `rels` with a `misled` outcome since their own last commit."""
    _, changed = commit_times(roots.store)
    _, counts = recall_outcomes(str(roots.state), {os.path.basename(rel)[:-3]: changed.get(rel, "") for rel in rels})
    return {rel for rel in rels if counts.get(os.path.basename(rel)[:-3], {}).get("misled")}


def with_measured_source(text: str, day: str) -> str:
    """The memory's text with `source: measured` and `confirmed: <day>` in its frontmatter, replacing any earlier
    `source` or `confirmed` line."""
    m = re.match(r"(---\n)(.*?)(\n---\n?)(.*)", text, re.S)
    if not m:
        return text
    kept = [line for line in m.group(2).splitlines() if not re.match(r"\s*(source|confirmed):", line)]
    return m.group(1) + "\n".join([*kept, "source: measured", f"confirmed: {day}"]) + m.group(3) + m.group(4)


def anchor_day(start: list[str | None], held: list[str]) -> datetime.date | None:
    """The day a score's age counts from, as the module says; None with no start and no held day."""
    starts = [d for d in map(as_date, start) if d]
    used = sorted({d for d in map(as_date, held) if d})
    if not starts and not used:
        return None
    anchor = previous = max(starts) if starts else used[0]
    for day in used:
        if day > anchor:
            if (day - previous).days <= DECAY_DAYS:
                anchor = day
            else:
                anchor += datetime.timedelta(days=HELD_AFTER_SILENCE_DAYS)
        previous = max(previous, day)
    return anchor


def validity(
    rel: str, fm: dict[str, str], start: list[str | None], held: list[str], today: datetime.date
) -> tuple[float, str, int] | None:
    anchor = anchor_day(start, held)
    if anchor is None:
        return None
    age = (today - anchor).days
    score = max(0.0, source_weight(rel, fm) - DECAY_PER_DAY * age)
    return score, next(name for floor, name in LEVELS if score >= floor), age


def is_memory_file(directory: str, name: str, store: str) -> bool:
    if not name.endswith(".md") or name == INDEX_NAME:
        return False
    return name != MEMORY_MAP or os.path.realpath(directory) != os.path.realpath(store)


def personal_names_and_supersedes(personal: str) -> tuple[set[str], dict[str, str]]:
    """The personal dir's memory names, core included, and what its files supersede ({old name: `personal:<name>`}),
    so a store link to a personal memory resolves and a store file a personal memory supersedes is history."""
    stems: set[str] = set()
    superseded: dict[str, str] = {}
    for d, dirs, names in os.walk(personal):
        dirs[:] = sorted(x for x in dirs if not x.startswith("."))
        for n in sorted(names):
            if not is_memory_file(d, n, personal):
                continue
            stems.add(n[:-3])
            parsed, _ = parse(os.path.join(d, n))
            old = (parsed or {}).get("supersedes")
            if old:
                superseded.setdefault(old, f"{PERSONAL}{n[:-3]}")
    return stems, superseded


def score_store(store: str, state: str, today: datetime.date) -> dict[str, dict[str, object]]:
    """{rel path: entry} for every memory file outside the personal dir; history files carry `history`."""
    files: dict[str, tuple[dict[str, str], bool]] = {}
    for d, dirs, names in os.walk(store):
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and not (d == store and x == PERSONAL_DIR))
        index = index_entries(os.path.join(d, INDEX_NAME))
        for n in sorted(x for x in names if is_memory_file(d, x, store)):
            rel = os.path.relpath(os.path.join(d, n), store)
            fm, _ = parse(os.path.join(d, n))
            files[rel] = (fm or {}, n in index)
    _, by_personal = personal_names_and_supersedes(os.path.join(store, PERSONAL_DIR))
    superseded = {
        **by_personal,
        **{fm["supersedes"]: rel for rel, (fm, _) in sorted(files.items()) if fm.get("supersedes")},
    }
    first, changed = commit_times(store)
    added = days_of(first)
    held, counts = recall_outcomes(state, {os.path.basename(p)[:-3]: changed.get(p, "") for p in files})
    entries: dict[str, dict[str, object]] = {}
    for rel, (fm, indexed) in sorted(files.items()):
        stem = os.path.basename(rel)[:-3]
        held_days = held.get(stem, [])
        anchors = {
            "confirmed": fm.get("confirmed"),
            "held": held_days[-1] if held_days else None,
            "first_commit": added.get(rel),
        }
        entry: dict[str, object] = {
            "description": fm.get("description", "").strip("\"'"),
            "source": fm.get("source"),
            "anchors": {k: v for k, v in anchors.items() if as_date(v)},
            "weight": source_weight(rel, fm),
        }
        if counts.get(stem):
            entry["outcomes"] = counts[stem]
        if stem in superseded and not indexed:
            entry["history"] = superseded[stem]
        else:
            v = validity(rel, fm, [anchors["confirmed"], anchors["first_commit"]], held_days, today)
            if v:
                entry.update(score=round(v[0], 3), level=v[1], age_days=v[2])
        entries[rel] = entry
    return entries


def refresh(roots: Roots) -> dict[str, object]:
    store, state, today = roots.store, str(roots.state), datetime.date.today()
    data: dict[str, object] = {
        "generated": today.isoformat(),
        "store": store,
        "tree": tree_of(store),
        "rule": "source weight ("
        + ", ".join(f"{k or 'unset'} {v}" for k, v in SOURCE_BASE.items())
        + f"; unset in a repo dir's {' or '.join(CODE_TYPES)} {UNSET_CODE_BASE}) minus 0.2 per {DECAY_DAYS} days since"
        f" the anchor (latest of confirmed and first commit, moved to each held day; after more than {DECAY_DAYS} days"
        f" of silence a held day moves it {HELD_AFTER_SILENCE_DAYS} days only)",
        "levels": {name: floor for floor, name in LEVELS},
        "memories": score_store(store, state, today),
    }
    roots.state.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
    # a partial of its own: two requests may rescore at once, where write_atomic's one partial name would collide
    fd, partial = tempfile.mkstemp(dir=state, prefix=".memory-validity.")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)
        handle.write("\n")
    os.replace(partial, os.path.join(state, SCORES_FILE))
    return data


def tree_of(store: str) -> str | None:
    """The store's tree in the HEAD of its repository: a memory save, delete, move or revert changes it unless it brings
    back files exactly as they were, while a journal or report committed beside the store leaves it as it was."""
    tree = git(store, "rev-parse", "HEAD:./")
    return tree.strip() if tree else None


def load(roots: Roots) -> dict[str, object]:
    """The stored scores; rescored first when the file is missing, from an earlier day, of another store, or older
    than the store's memory as committed now."""
    path = roots.state / SCORES_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    stale = (
        not data
        or data.get("generated") != datetime.date.today().isoformat()
        or data.get("store") != roots.store
        or data.get("tree") != tree_of(roots.store)
    )
    if stale:
        data = refresh(roots)
    return data or {}


def entry_of(path: str, data: dict[str, object]) -> tuple[str, dict[str, object] | None]:
    store = str(data["store"])
    absolute = os.path.realpath(path if os.path.isabs(path) else os.path.join(store, path))
    rel = os.path.relpath(absolute, store)
    memories = data["memories"]
    return rel, memories.get(rel) if isinstance(memories, dict) else None


def refresh_summary(roots: Roots) -> str:
    data = refresh(roots)
    tally: dict[str, int] = {}
    memories = data["memories"]
    for entry in memories.values() if isinstance(memories, dict) else []:
        key = "history" if "history" in entry else entry.get("level", "undated")
        tally[key] = tally.get(key, 0) + 1
    return f"{roots.state / SCORES_FILE}: {', '.join(f'{k} {v}' for k, v in sorted(tally.items()))}"


def levels(roots: Roots, paths: list[str]) -> str:
    """The scores leave out a memory written without a commit, so a path missing from them rescores once."""
    data = load(roots)
    found = [entry_of(path, data) for path in paths]
    if any(entry is None for _, entry in found):
        data = refresh(roots)
        found = [entry_of(path, data) for path in paths]
    lines = []
    for rel, entry in found:
        if entry is None:
            lines.append(f"{rel}: not a memory in the store")
        elif "history" in entry:
            lines.append(f"{rel}: history, superseded by {entry['history']}")
        elif "level" not in entry:
            lines.append(f"{rel}: undated")
        else:
            source = entry["source"] or "unset"
            lines.append(f"{rel}: {entry['level']} {entry['score']:.2f} ({entry['age_days']} days, source {source})")
    return "\n".join(lines)


def _append(roots: Roots, name: str, fields: list[str]) -> None:
    roots.state.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
    with (roots.state / name).open("a", encoding="utf-8") as handle:
        handle.write("\t".join([datetime.datetime.now().astimezone().isoformat(timespec="seconds"), *fields]) + "\n")


def read_note(roots: Roots, session: str, path: str) -> str | None:
    """memory-outcome --hook: log a Read of a memory (not an index, not personal) and name a history, uncertain or
    stale one; None when there is nothing to say."""
    rel = os.path.relpath(os.path.realpath(path), roots.store)
    if rel.startswith("..") or not rel.endswith(".md") or os.path.basename(rel) == INDEX_NAME or is_personal(rel):
        return None
    _append(roots, READS_LOG, ["read", rel, session[:8]])
    _, entry = entry_of(path, load(roots))
    if not entry:
        return None
    if "history" in entry:
        note = f"superseded by {entry['history']}: history, never act on it"
    elif entry.get("level") in ("uncertain", "stale"):
        note = (
            f"{entry['level']} ({entry['score']:.2f}, scored as {entry['age_days']} days old): check that it still "
            "holds before acting on it"
        )
    else:
        return None
    return f"Memory {rel} is {note}."


class Move(NamedTuple):
    when: datetime.datetime
    old: str
    new: str


def store_moves(store: str) -> list[Move]:
    """Every move or rename in the store's history, oldest first."""
    return [
        Move(datetime.datetime.fromisoformat(when), *paths)
        for when, status, paths in store_log(store)
        if status.startswith("R")
    ]


def at_time(value: object) -> datetime.datetime | None:
    """A log line's time, aware: the recall log writes local time without its offset."""
    try:
        return datetime.datetime.fromisoformat(str(value)).astimezone()
    except ValueError:
        return None


class Read(NamedTuple):
    rel: str
    at: datetime.datetime | None  # None for a log line written without a time


class Recalled(NamedTuple):
    now: str
    was: str


def path_now(rel: str, at: datetime.datetime | None, moves: list[Move]) -> str:
    """Where the file read at `rel` at `at` is now: each move committed since (in the same second counts) takes it
    along, and a later memory saved at its old path is another file."""
    for when, old, new in moves:
        if old == rel and (at is None or when >= at):
            rel = new
    return rel


def session_reads(roots: Roots, session: str) -> tuple[list[Read], list[dict[str, object]]]:
    """A session's Read-tool reads of store memories and its recall log events."""
    session = session[:8]
    read: list[Read] = []
    path = roots.state / READS_LOG
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if len(parts) == 4 and parts[3] == session:
                read.append(Read(parts[2], at_time(parts[0])))
    return read, [event for event in log_events(roots) if event.get("session") == session]


def event_files(event: dict[str, object]) -> list[str]:
    if event.get("op") == "open":
        return [str(event.get("file"))]
    if event.get("op") == "dump" and isinstance(files := event.get("files"), list):
        return list(map(str, files))
    return []


def reads(roots: Roots, session: str) -> str:
    """Each store memory the session read, opened or dumped, under the path it has now: one a move took away since is
    named where it went, with where it was, so its outcome can be recorded."""
    moves = store_moves(str(roots.store))

    def named(rel: str, at: datetime.datetime | None) -> str:
        now = path_now(rel, at, moves)
        return f"{now} (moved from {rel})" if now != rel else rel

    seen: list[str] = []
    read, events = session_reads(roots, session)
    for rel, at in read:
        if (name := named(rel, at)) not in seen:
            seen.append(name)
    for event in events:
        for rel in event_files(event):
            name = named(rel, at_time(event.get("at")))
            entry = f"{name} — {event.get('purpose', 'recall')}, because: {event.get('because', '')}"
            seen = [s for s in seen if s != name]
            if entry not in seen:
                seen.append(entry)
    return "\n".join(seen) if seen else f"no store reads logged for session {session[:8]}"


def session_memories(roots: Roots, session: str, moves: list[Move]) -> list[Recalled]:
    """The store memories this session recalled (opened to recall) or read with the Read tool, leaving out a Read of a
    file it opened only to save, curate or review, or dumped, in the order they were read (a line logged without a
    time first)."""
    read, events = session_reads(roots, session)
    recalled: list[Read] = []
    handled: set[str] = set()
    for event in events:
        if event.get("op") == "open" and event.get("purpose", "recall") == "recall":
            recalled.append(Read(str(event.get("file")), at_time(event.get("at"))))
        else:
            handled.update(event_files(event))
    kept = recalled + [r for r in read if r.rel not in handled]
    kept.sort(key=lambda r: (r.at is not None, r.at or datetime.datetime.min))
    return [Recalled(path_now(r.rel, r.at, moves), r.rel) for r in kept]


def accept(roots: Roots, session: str, outcome: str, paths: list[str]) -> tuple[list[str], list[str]]:
    """The memories among `paths` that the session read or recalled, as store paths, and a line for each left out."""
    if outcome not in RECORDABLE:
        raise OutcomeError(f"outcome must be one of {', '.join(RECORDABLE)}")
    session = session[:8]
    if not session:
        raise OutcomeError("no session id: pass <session8>, or run inside Claude Code")
    lines: list[str] = []
    accepted: list[str] = []
    store = os.path.realpath(roots.store)
    recalls = session_memories(roots, session, store_moves(store))
    seen = {r.now for r in recalls}
    # where an old path two moved memories share, the later read wins
    moved_from = {r.was: r.now for r in recalls if r.was != r.now}
    for given in paths:
        rel = (
            given
            if given.startswith(PERSONAL)
            else os.path.relpath(os.path.realpath(os.path.join(store, given)), store)
        )
        if rel not in seen:
            rel = moved_from.get(rel, rel)
        path = os.path.join(store, rel)
        if rel.startswith(PERSONAL) or is_personal(rel):
            lines.append(f"skipped {given}: personal memories are not scored, so their outcomes are not recorded")
        elif not is_memory_file(os.path.dirname(path), os.path.basename(rel), store) or not os.path.isfile(path):
            lines.append(f"skipped {given}: not a memory file in the store (use the path `reads` prints)")
        elif rel not in seen:
            lines.append(f"skipped {given}: session {session} did not read or recall it, so it has no outcome to judge")
        else:
            accepted.append(rel)
    return lines, accepted


def record(roots: Roots, session: str, outcome: str, rels: list[str]) -> str:
    """Log the outcome for memories `accept` let through; the caller rescores."""
    for rel in rels:
        _append(roots, OUTCOMES_LOG, [outcome, rel, session[:8]])
    return f"recorded {outcome} for {len(rels)} memories"


def quality(roots: Roots, file: str, data: dict[str, object]) -> str:
    """Truthness and validity of a memory as `index` names it, for the note that brings it back, on one line: what backs
    it and how its recalls went since its last change, then its level, score and age in days (or history). When one of
    them is weak, a `⚠` line follows that names the state of that knowledge, not what to do: the recall skill says what
    each level asks for. A personal memory is not scored; its truthness comes from its frontmatter alone."""
    if file.startswith(PERSONAL):
        fm, _ = parse(os.path.join(roots.personal, file[len(PERSONAL) :]))
        source = (fm or {}).get("source")
        lines = [f"Truthness: {source or 'unset'} · Validity: not scored (personal)"]
        if source == "inference":
            lines.append(WEAK_TRUTH.format(why="it was inferred, not measured or decided by the user"))
        return "\n".join(lines)
    _, entry = entry_of(file, data)
    if entry is None and os.path.isfile(os.path.join(roots.store, file)):
        _, entry = entry_of(file, refresh(roots))  # added after today's scores were written
    if entry is None:
        return "Truthness: unknown · Validity: not scored"
    raw = entry.get("outcomes")
    outcomes: dict[str, int] = raw if isinstance(raw, dict) else {}
    tally = ", ".join(f"{name} {outcomes.get(name, 0)}" for name in OUTCOMES)
    truthness = f"Truthness: {entry.get('source') or 'unset'}; {tally}"
    if "history" in entry:
        history = entry["history"]
        return f"{truthness} · Validity: history, superseded by {history}\n⚠ History: {history} replaced it."
    if "level" not in entry:
        lines = [f"{truthness} · Validity: undated"]
    else:
        lines = [f"{truthness} · Validity: {entry['level']} {entry['score']:.2f}, {entry['age_days']} d"]
        if entry["level"] in ("uncertain", "stale"):
            lines.append(
                f"⚠ {str(entry['level']).capitalize()}: scored as {entry['age_days']} days old; a confirmation, or a"
                f" use within {DECAY_DAYS} days of the previous evidence, resets the age; a use after a longer silence"
                f" takes {HELD_AFTER_SILENCE_DAYS} days off only."
            )
    reasons = []
    if entry.get("source") == "inference":
        reasons.append("it was inferred, not measured or decided by the user")
    if outcomes.get("misled"):
        reasons.append(f"it misled {outcomes['misled']} time(s) since its last change")
    if reasons:
        lines.append(WEAK_TRUTH.format(why=" and ".join(reasons)))
    return "\n".join(lines)
