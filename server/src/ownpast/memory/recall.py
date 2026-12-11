"""memory-recall's index, open and dump on one identity's memory, with the same memory-recall.log lines.

The identity's personal dir sits inside its memory root; it is reached only as `personal:…`, so a `personal/…` path
is no memory of the store here either.
"""

import datetime
import hashlib
import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

from ownpast.memory.layout import DIR_MODE, FILE_MODE, HOOK_CAP, INDEX_NAME, MEMORY_MAP, PERSONAL
from ownpast.platform.files import write_atomic

PURPOSES = ("recall", "save", "curate", "review", "load")
DUMP_PURPOSES = ("save", "curate", "review")
RECALL_PURPOSES = ("recall", "load")  # the opens whose text the hook, not the output, puts into the context
LOG_NAME = "memory-recall.log"
# the agent of a call that cannot say which agent made it (an MCP client sends no agent id): never the main agent's
UNKNOWN_AGENT = "unknown"
PART_BUDGET = 8000
SNAPSHOTS_DIR = "index-snapshots"
SNAPSHOTS_KEPT = 20


class RecallError(ValueError):
    """A call memory-recall would refuse, with its message."""


class Roots:
    def __init__(self, memory: Path, personal: Path, state: Path) -> None:
        self.store = os.path.realpath(memory)
        self.personal = os.path.realpath(personal)
        self.state = state

    def root_of(self, rel: str) -> tuple[str, str, str]:
        """(root dir, path inside it, prefix) for a store path or a `personal:` one."""
        if rel.startswith(PERSONAL):
            return self.personal, rel[len(PERSONAL) :], PERSONAL
        return self.store, rel, ""

    def inside(self, root: str, path: str) -> bool:
        """Under root; the store's own copy of the personal dir counts as outside it."""
        if root == self.store and (path == self.personal or path.startswith(self.personal + os.sep)):
            return False
        return path == root or path.startswith(root + os.sep)


def log(roots: Roots, session: str, event: dict[str, object]) -> None:
    roots.state.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
    line = {"at": datetime.datetime.now().isoformat(timespec="seconds"), "session": session[:8], **event}
    with (roots.state / LOG_NAME).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")


def index_line(store: str, rel: str) -> str | None:
    """The line naming rel in its own dir's index, else in the root index by its relative path (personal core/)."""
    for idx, name in (
        (os.path.join(store, os.path.dirname(rel), INDEX_NAME), os.path.basename(rel)),
        (os.path.join(store, INDEX_NAME), rel),
    ):
        if os.path.exists(idx):
            for line in Path(idx).read_text(encoding="utf-8").splitlines(keepends=True):
                if index_match(line, name):
                    return line.strip()
    return None


def index_match(line: str, name: str) -> re.Match[str] | None:
    """The match of an index line that lists `name`; its group is what stands before the name."""
    return re.match(rf"(\s*-\s*\[?){re.escape(name)}\b", line)


INDEX_ENTRY = re.compile(r"\s*-\s*\[?([\w.-]+(?:/[\w.-]+)*\.md)")


class IndexEntry(NamedTuple):
    file: str
    trigger: str


def index_entry(line: str) -> IndexEntry | None:
    """An index line's file, as the line names it, and its trigger: what follows the name and its link target, past
    dashes, en dashes or a colon. Recall, lint, the scores and the curation view read a memory's line through this, so
    they agree on what is indexed."""
    m = INDEX_ENTRY.match(line)
    if not m:
        return None
    return IndexEntry(m.group(1), re.sub(r"^\]?(?:\([^)]*\))?\s*[\u2014\u2013:-]*\s*", "", line[m.end() :]).strip())


def reason(because: str, what: str) -> str:
    because = because.strip()
    hint = "which words of its trigger match the task" if what == "open" else "why"
    if len(because) < 10:
        raise RecallError(f'memory-recall {what}: because="<{hint}>" is required')
    return because


def purpose_of(purpose: str | None, allowed: tuple[str, ...]) -> str:
    purpose = allowed[0] if purpose is None else purpose
    if purpose not in allowed:
        raise RecallError(f"memory-recall: purpose must be one of {', '.join(allowed)}")
    return purpose


def index(
    roots: Roots,
    session: str,
    task: str,
    cwd: str,
    repo: str | None,
    key: list[str] | None,
    known: str | None = None,
    part: int = 1,
) -> dict[str, object]:
    """The global, project, repo and personal indexes; key is the (project, repo) the caller resolved from cwd.

    The index comes in parts of about PART_BUDGET characters, so a tool result never outgrows what a client shows in
    full; each answer carries one part and the digest of the whole index. When `known` is that digest and this session
    got every part of it since its last compaction, the sections are left out: the caller still holds them."""
    task = task.strip()
    if len(task) < 10:
        raise RecallError('memory-recall index: task="<what you are doing>" is required: the log ties each open to it')
    store = roots.store
    found: tuple[str, ...] | None
    project_only = None
    if repo:
        parts = tuple(p for p in repo.strip("/").split("/") if p)
        directory = os.path.realpath(os.path.join(store, *parts)) if parts else store
        if not parts or not os.path.isdir(directory) or not roots.inside(store, directory):
            raise RecallError(
                f"memory-recall index: repo={repo!r} is no memory dir in the store; the memory map in"
                " CLAUDE.md lists them"
            )
        found = parts if len(parts) == 2 else None
        project_only = parts[0] if len(parts) == 1 else None
    else:
        found = tuple(key) if key else None
    dirs = [("global", store, "")]
    if found:
        dirs += [
            ("project", os.path.join(store, found[0]), found[0] + "/"),
            ("repo", os.path.join(store, *found), "/".join(found) + "/"),
        ]
    elif project_only:
        dirs.append(("project", os.path.join(store, project_only), project_only + "/"))
    dirs.append(("personal", roots.personal, PERSONAL))
    sections = []
    for label, directory, prefix in dirs:
        idx = os.path.join(directory, INDEX_NAME)
        entries = None
        if os.path.exists(idx):
            entries = []
            for line in Path(idx).read_text(encoding="utf-8").splitlines(keepends=True):
                if entry := index_entry(line):
                    entries.append({"file": prefix + entry.file, "trigger": entry.trigger})
        sections.append({"label": label, "prefix": prefix, "entries": entries})
    digest = hashlib.sha256(json.dumps(sections, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    pages = in_parts(sections)
    if not 1 <= part <= len(pages):
        raise RecallError(f"memory-recall index: part={part} is out of range; this index has {len(pages)} part(s)")
    events = log_events(roots)
    changed = changed_lines(roots, session, known, sections, events) if known and known != digest else None
    keep_snapshot(roots, digest, len(pages), sections)  # after the old snapshot is read: keeping one may prune it
    every = set(range(1, len(pages) + 1))
    got, first = parts_given(roots, session, digest, len(pages), events)
    since = first if known == digest and got >= every else None
    event = {"op": "index", "task": task, "cwd": cwd, "repo": repo, "digest": digest}
    answer = {"store": store, "digest": digest, "part": part, "parts": len(pages)}
    if changed:
        diff, old_parts = changed
        log(roots, session, {**event, "unchanged": False, "changed_from": known})
        text = (
            f"index {digest} ({len(pages)} parts) changed since index {known} ({old_parts} parts): + is new, ~ has"
            " a new trigger, - is gone; open from your copy with these lines and pass known="
            f"{digest} next time. If your copy is no longer in your context, run index again without known=.\n"
            f"{OPEN_LINE}\n{diff}"
        )
        return {
            **answer,
            "part": len(pages),
            "sections": None,
            "unchanged_since": None,
            "missing": [],
            "text": text,
            "footer": "",
        }
    log(roots, session, {**event, "part": part, "parts": len(pages), "unchanged": bool(since)})
    if since:
        text = (
            f"index {digest} unchanged since {since[11:16]} ({len(pages)} parts): it is above in your context, open"
            " from it. If it is no longer there, run index again without known=.\n"
        )
        return {**answer, "sections": None, "unchanged_since": since, "missing": [], "text": text, "footer": ""}
    missing = sorted(every - got - {part}) if part == len(pages) else []
    no_repo = part == 1 and not found and not project_only
    text = part_text(store, digest, part, len(pages), pages[part - 1], no_repo)
    footer = index_footer(part, len(pages), missing)
    return {
        **answer,
        "sections": pages[part - 1],
        "unchanged_since": None,
        "missing": missing,
        "text": text,
        "footer": footer,
    }


def changed_lines(
    roots: Roots, session: str, known: str, sections: list[dict[str, Any]], events: list[dict[str, object]]
) -> tuple[str, int] | None:
    """What changed since the index `known` and how many parts it had, when this session read every part of it, its
    layers are those of `sections` and the change fits in one part; else None, and the index comes whole."""
    old = snapshot(roots, known)
    if not old or layers(old["sections"]) != layers(sections):
        return None
    if not parts_given(roots, session, known, old["parts"], events)[0] >= set(range(1, old["parts"] + 1)):
        return None
    diff = changes(old["sections"], sections)
    return (diff, old["parts"]) if len(diff) <= PART_BUDGET else None


def keep_snapshot(roots: Roots, digest: str, parts: int, sections: list[dict[str, Any]]) -> None:
    """The index as it was, kept under its digest so a later `known=` of it can be answered with what changed; only
    the newest ones are kept."""
    folder = roots.state / SNAPSHOTS_DIR
    path = folder / f"{digest}.json"
    try:  # a lost snapshot only means a later answer is the whole index
        if path.exists():
            return
        folder.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
        write_atomic(path, json.dumps({"parts": parts, "sections": sections}), FILE_MODE)
        for stale in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime)[:-SNAPSHOTS_KEPT]:
            stale.unlink(missing_ok=True)
    except OSError:
        return


def snapshot(roots: Roots, digest: str) -> dict[str, Any] | None:
    if not re.fullmatch(r"[0-9a-f]{12}", digest):
        return None
    try:
        found = json.loads((roots.state / SNAPSHOTS_DIR / f"{digest}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    shaped = isinstance(found, dict) and isinstance(found.get("parts"), int) and isinstance(found.get("sections"), list)
    return found if shaped else None


def layers(sections: list[dict[str, Any]]) -> list[tuple[str, str]]:
    return [(str(s["label"]), str(s["prefix"])) for s in sections]


def changes(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> str:
    """The index lines that differ: + added, ~ trigger changed, - gone."""

    def lines(sections: list[dict[str, Any]]) -> dict[str, str]:
        return {e["file"]: e["trigger"] for s in sections for e in s.get("entries") or []}

    before, after = lines(old), lines(new)
    out = [f"+ {f} — {t}" for f, t in after.items() if f not in before]
    out += [f"~ {f} — {t}" for f, t in after.items() if f in before and before[f] != t]
    out += [f"- {f} (no longer in the index)" for f in before if f not in after]
    return "\n".join(out or ["(no index line differs)"]) + "\n"


OPEN_LINE = 'Open a memory only through: ownpast memory open file=<path below> because="<trigger words that match>"'


def part_text(store: str, digest: str, part: int, parts: int, sections: list[dict[str, Any]], no_repo: bool) -> str:
    lines = [
        f"store {store}",
        f"index {digest} part {part}/{parts} (once you have read every part, pass known={digest} next time)",
        OPEN_LINE,
        "",
    ]
    if no_repo:
        lines += [
            "## project and repo: left out",
            "(no git repo here: for work in a repo of the memory map, run index again with repo=<group>/<repo>; for"
            " other work nothing is missing)",
            "",
        ]
    for section in sections:
        lines.append(f"## {section['label']}: {section['prefix'] or '(store root)'}")
        if section["entries"] is None:
            lines.append("(no index)")
        else:
            lines += [f"- {entry['file']} — {entry['trigger']}" for entry in section["entries"]]
        lines.append("")
    return "\n".join(lines) + "\n"


def index_footer(part: int, parts: int, missing: list[int]) -> str:
    if part < parts:
        return (
            f"Part {part} of {parts}: run index again with part={part + 1} for the next part, in a call of its own:"
            " several parts in one call outgrow what the client shows whole.\n"
        )
    if missing:
        gaps = ", ".join(str(n) for n in missing)
        return (
            f"Not complete yet: this session has not read part {gaps}. Run index again with part={missing[0]},"
            " then each other part named here, each in a call of its own.\n"
        )
    return f"That was the last part ({parts} of {parts}).\n"


def in_parts(sections: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """The sections split into parts of about PART_BUDGET characters of index lines; a long section continues in the
    next part under the same label."""
    parts: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    size = 0
    for section in sections:
        entries = section["entries"]
        head = {**section, "entries": None if entries is None else []}
        current.append(head)
        header = len(str(section["label"])) + len(str(section["prefix"])) + 8
        size += header
        for entry in entries if isinstance(entries, list) else []:
            line = len(entry["file"]) + len(entry["trigger"]) + 5
            held = head["entries"]
            if size + line > PART_BUDGET and (held or len(current) > 1):
                if not held:
                    current.pop()
                parts.append(current)
                head = {**section, "entries": []}
                current = [head]
                size = header
            head["entries"].append(entry)
            size += line
    parts.append(current)
    return parts


def record_seen(
    roots: Roots,
    session: str,
    agent: str,
    digest: str,
    part: int | None,
    parts: int,
    unchanged: bool,
    since: str | None = None,
    since_parts: int | None = None,
) -> str | None:
    """memory-frame's check of an index answer against what this agent itself read, since the CLI counts parts per
    session and a subagent runs under its main agent's session: the part logged for this agent, and a correcting
    line where the answer counted parts it did not read."""
    session = session[:8]
    if since and since_parts:
        if parts_seen(log_events(roots), session, agent, since) >= set(range(1, since_parts + 1)):
            for n in range(1, parts + 1):
                log(roots, session, {"op": "seen", "agent": agent, "digest": digest, "part": n, "parts": parts})
            return None
        return (
            f"[memory] this agent has not read every part of index {since} itself (it shares its session with"
            " other agents), so the changed lines alone do not give it the index: run index again without known=."
        )
    if not unchanged and part is not None:
        log(roots, session, {"op": "seen", "agent": agent, "digest": digest, "part": part, "parts": parts})
    events = log_events(roots)
    mine = parts_seen(events, session, agent, digest)
    every = set(range(1, parts + 1))
    if unchanged and not mine >= every:
        return (
            f"[memory] this agent has not read every part of index {digest} itself (it shares its session with"
            " other agents): run index again without known=."
        )
    if not unchanged and part == parts:
        missing = sorted(every - mine)
        if missing and missing != sorted(every - parts_given(roots, session, digest, parts, events)[0]):
            gaps = ", ".join(str(n) for n in missing)
            return (
                f"[memory] this agent has not read part {gaps} of index {digest} itself: run index again with"
                f" part={missing[0]}, then each other part named here, each in a call of its own."
            )
    return None


def parts_seen(events: list[dict[str, object]], session: str, agent: str, digest: str) -> set[int]:
    """The parts of the index with this digest that this agent got, as memory-frame logged them, since this agent's
    last compaction; only the main agent has one."""
    got: set[int] = set()
    for event in events:
        if event.get("session") != session:
            continue
        if event.get("op") == "compact" and not agent:
            got = set()
        elif (
            event.get("op") == "seen"
            and (event.get("agent") or "") == agent
            and event.get("digest") == digest
            and isinstance(seen_part := event.get("part"), int)
        ):
            got.add(seen_part)
    return got


LINK = re.compile(r"\[\[([\w.-]+)\]\]")
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def memory_names(roots: Roots) -> dict[str, str]:
    """Each memory's name (its file name without .md) and its path as index names it, personal ones as personal:…."""
    names: dict[str, str] = {}
    for root, prefix in ((roots.store, ""), (roots.personal, PERSONAL)):
        for directory, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith(".") and roots.inside(root, os.path.join(directory, d))]
            for name in files:
                if name.endswith(".md") and name not in (INDEX_NAME, MEMORY_MAP):
                    rel = os.path.relpath(os.path.join(directory, name), root)
                    names.setdefault(name[:-3], prefix + rel)
    return names


def related(
    roots: Roots, names: Callable[[], dict[str, str]], rel: str, text: str, describe: Callable[[str], str]
) -> list[str]:
    """The memories this one links to, each by its index line, not by its text; how far one can be trusted only where
    it is weak (a `⚠` line), since a sound one says nothing a reader must weigh."""
    own = os.path.basename(rel)[:-3]
    wanted = [name for name in dict.fromkeys(LINK.findall(text)) if name != own]
    if not wanted:
        return []
    lines = ["Related:"]
    for name in wanted:
        found = names().get(name)
        if found is None:
            lines.append(f"- [[{name}]]: no memory of that name")
            continue
        root, inner, _ = roots.root_of(found)
        entry = index_entry(line) if (line := index_line(root, inner)) else None
        trigger = entry.trigger if entry else "(no index line)"
        trust = describe(found).splitlines()
        weak = [part for part in trust if part.startswith("⚠")]
        lines.append(f"- {found} — {trigger}" + (f"\n  {trust[0]} {' '.join(weak)}" if weak else ""))
    return lines


def without_frontmatter(text: str) -> tuple[str, str]:
    """The memory's type and what it supersedes, as a header part, and its text without the frontmatter, whose name,
    trigger and dates repeat the file name, the index line and the trust line."""
    match = FRONTMATTER.match(text)
    if not match:
        return "", text
    fields = dict(re.findall(r"^\s*(type|supersedes):\s*(\S.*?)\s*$", match.group(1), re.M))
    head = f" ({fields['type']})" if "type" in fields else ""
    if "supersedes" in fields:
        head += f" · supersedes {fields['supersedes']}"
    return head, text[match.end() :].lstrip("\n")


def parts_given(
    roots: Roots, session: str, digest: str, parts: int, events: list[dict[str, object]] | None = None
) -> tuple[set[int], str | None]:
    """The parts of the index with this digest this session got since its last compaction, and when it got the
    first of them. A logged index line without a part counts as the whole index."""
    got: set[int] = set()
    since = None
    for event in log_events(roots) if events is None else events:
        if event.get("session") != session[:8]:
            continue
        if event.get("op") == "compact":
            got, since = set(), None
        elif event.get("op") == "index" and event.get("digest") == digest and not event.get("unchanged"):
            got |= {given} if isinstance(given := event.get("part"), int) else set(range(1, parts + 1))
            at = event.get("at")
            since = since or (at if isinstance(at, str) else None)
    return got, since


def version_of(content: bytes) -> str:
    """A memory file's version: a save based on it is refused once the file no longer has it."""
    return hashlib.sha256(content).hexdigest()[:12]


def text_of(content: bytes) -> str:
    """A memory file's text with \\n newlines, as a text-mode read gives it on any system."""
    return content.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


class Memory(NamedTuple):
    name: str  # as an index names it: from the store, or `personal:` and from the personal dir
    store: str  # the dir it lives in: the store or the personal dir
    rel: str  # its path from that dir
    path: str


def memory_named(roots: Roots, file: str) -> Memory | None:
    """The memory file `file` names in the store or the personal dir; None when it names none."""
    store, rel, prefix = roots.root_of(file)
    path = os.path.realpath(os.path.join(store, rel))
    if not rel.endswith(".md") or not roots.inside(store, path) or not os.path.isfile(path):
        return None
    rel = os.path.relpath(path, store)
    return Memory(prefix + rel, store, rel, path)


def open_memory(roots: Roots, session: str, file: str, because: str, purpose: str | None) -> dict[str, object]:
    memory = memory_named(roots, file)
    if memory is None:
        raise RecallError(f"memory-recall open: {file!r} is not a memory in the store; use a path that `index` printed")
    because, purpose = reason(because, "open"), purpose_of(purpose, PURPOSES)
    trigger = index_line(memory.store, memory.rel)
    content = Path(memory.path).read_bytes()
    text = None if purpose in RECALL_PURPOSES else text_of(content)
    log(
        roots,
        session,
        {"op": "open", "file": memory.name, "trigger": trigger, "because": because, "purpose": purpose},
    )
    return {
        "file": memory.name,
        "path": memory.path,
        "trigger": trigger,
        "purpose": purpose,
        "text": text,
        "version": version_of(content),
    }


def delivered(roots: Roots, session: str, agent: str, files: list[str]) -> list[str]:
    """A client hook's word that a tool result put these memories into this agent's context (an MCP open, whose server
    cannot tell the agent): each memory among them that this session opened to recall or load is logged as put in for
    that agent, so a hook firing after a refused open logs nothing; the ones logged, as named."""
    opened = {
        event.get("file")
        for event in log_events(roots)
        if event.get("session") == session[:8] and event.get("op") == "open" and event.get("purpose") in RECALL_PURPOSES
    }
    logged = [m.name for file in files if (m := memory_named(roots, file)) and m.name in opened]
    for file in logged:
        log(roots, session, {"agent": agent, "op": "inject", "file": file})
    return logged


def dump(roots: Roots, session: str, dir: str, because: str, purpose: str | None) -> dict[str, object]:
    store, rel, prefix = roots.root_of(dir)
    directory = os.path.realpath(os.path.join(store, rel))
    if not roots.inside(store, directory) or not os.path.isdir(directory):
        raise RecallError(f"memory-recall dump: {dir!r} is not a dir of the store")
    if purpose is None:
        raise RecallError("memory-recall dump: purpose=curate|review|save is required: a whole dir is never a recall")
    purpose, because = purpose_of(purpose, DUMP_PURPOSES), reason(because, "dump")
    names = sorted(
        n
        for n in os.listdir(directory)
        if n.endswith(".md")
        and os.path.isfile(os.path.join(directory, n))
        and not (n == MEMORY_MAP and directory == store)
    )
    rels = [prefix + os.path.relpath(os.path.join(directory, n), store) for n in names]
    files = [
        {"file": shown, "text": Path(directory, name).read_text(encoding="utf-8")}
        for shown, name in zip(rels, names, strict=True)
    ]
    log(
        roots,
        session,
        {
            "op": "dump",
            "dir": prefix + os.path.relpath(directory, store),
            "files": rels,
            "because": because,
            "purpose": purpose,
        },
    )
    return {"files": files}


CORE_LOAD_BECAUSE = "session start: core (hook)"
MCP_CORE_LOAD_BECAUSE = "identity_load: core (MCP)"


def log_events(roots: Roots) -> list[dict[str, object]]:
    try:
        lines = (roots.state / LOG_NAME).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    events = []
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def already_in(roots: Roots, session: str, agent: str, rel: str) -> str | None:
    """When this agent's context already holds rel, the time it got there, else None. The session start's core load
    and a compaction concern the main agent only; a subagent starts empty and has its own agent id."""
    at = None
    for event in log_events(roots):
        if event.get("session") != session:
            continue
        mine = (event.get("agent") or "") == agent
        injected = event.get("op") == "inject" and mine
        core_load = (
            not agent
            and event.get("op") == "open"
            and event.get("because") in (CORE_LOAD_BECAUSE, MCP_CORE_LOAD_BECAUSE)
        )
        if event.get("op") == "compact" and not agent:
            at = None
        elif (injected or core_load) and event.get("file") == rel:
            at = event.get("at")
    return at if isinstance(at, str) else None


def with_room(lines: list[str], room: int | None) -> str:
    """The lines that fit into room characters, in order, and a line naming how many did not."""
    out, used = "", 0
    for n, line in enumerate(lines):
        rest = len(lines) - n
        tail = f"({rest} related line(s) left out: over the size limit)\n"
        fits = used + len(line) + 1 <= (room if rest == 1 else room - len(tail)) if room is not None else True
        if not fits:
            return out + tail
        out += line + "\n"
        used += len(line) + 1
    return out


def frame(
    roots: Roots,
    session: str,
    agent: str,
    opened: list[tuple[str, str]],
    force: bool,
    describe: Callable[[str], str],
    uncapped: bool = False,
) -> str | None:
    """memory-frame's PostToolUse note for the `opened: <rel> -> <path>` lines of a recall or load: each memory once
    per agent, headed by what `describe` says of it (its truthness and validity, beyond the live
    note), the summed blocks under the hook cap; None when no line names a memory of this identity."""
    session = session[:8]
    hits = [
        (rel, path)
        for rel, path in opened
        if any(os.path.realpath(path).startswith(root + os.sep) for root in (roots.store, roots.personal))
    ]
    if not hits:
        return None
    blocks: list[str] = []
    left_out: list[str] = []
    put_in: list[str] = []
    known_names: dict[str, str] = {}

    def names() -> dict[str, str]:
        if not known_names:
            known_names.update(memory_names(roots))
        return known_names

    for n, (rel, path) in enumerate(hits):
        at = None if force else already_in(roots, session, agent, rel)
        if at:
            blocks.append(
                f"[memory] {rel} is already in your context (put in at {at[11:16]}); not repeated. "
                "If it is no longer there, open it again with force=1."
            )
            continue
        try:
            content = Path(path).read_bytes()
            text = text_of(content).strip()
        except (OSError, UnicodeDecodeError):
            left_out.append(rel)
            continue
        kind, body = without_frontmatter(text)
        trust = describe(rel).splitlines()
        header = f"Memory: {rel}{kind}" + (f" · {trust[0]}" if trust else "") + f" · version {version_of(content)}"
        block = "\n".join([header, *trust[1:], "", body]) + "\n"
        # Room is kept for the not-put-in line naming every memory still to come, which goes first.
        reserve = len(not_put_in([*left_out, *(later for later, _ in hits[n:])]))
        room = HOOK_CAP - sum(map(len, blocks)) - len(block) - reserve
        if not uncapped and room < 0:
            left_out.append(rel)
            continue
        block += with_room(related(roots, names, rel, text, describe), None if uncapped else room)
        blocks.append(block)
        put_in.append(rel)
    if put_in:
        roots.state.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
        at = datetime.datetime.now().isoformat(timespec="seconds")
        with (roots.state / LOG_NAME).open("a", encoding="utf-8") as handle:
            for rel in put_in:
                line = {"at": at, "session": session, "agent": agent, "op": "inject", "file": rel}
                handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    if left_out:
        blocks.insert(0, not_put_in(left_out))
    return "\n".join(blocks)


def not_put_in(rels: list[str]) -> str:
    """The line that names the memories a note left out; it opens the note, so it is read before the memories."""
    return (
        f"[memory] not put in: {', '.join(rels)}. One call's note holds about {HOOK_CAP:,} characters, and these did "
        "not fit (or could not be read): their text has not reached you. Open each again with force=1, in its own "
        "call.\n"
    )


def guard(roots: Roots, session: str, paths: list[str], must_exist: bool) -> str | None:
    """recall-guard's check: the first of these absolute paths that is a memory this session has not opened or dumped
    through recall, as `index` names it; None when the read may go. A Read is checked as it is, a reader command only
    on files that exist."""
    session = session[:8]
    events = [e for e in log_events(roots) if e.get("session") == session]
    for path in paths:
        real = os.path.realpath(os.path.expanduser(path))
        if not real.endswith(".md"):
            continue
        for root, prefix in ((roots.personal, PERSONAL), (roots.store, "")):
            if real.startswith(root + os.sep):
                rel = prefix + os.path.relpath(real, root)
                break
        else:
            continue
        if must_exist and not os.path.isfile(real):
            continue
        opened = any(
            (e.get("op") == "open" and e.get("file") == rel)
            or (e.get("op") == "dump" and isinstance(files := e.get("files"), list) and rel in files)
            for e in events
        )
        if not opened:
            return rel
    return None
