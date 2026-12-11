"""The SessionStart blocks on one identity's memory: index parts, the memory map, the personal core, the load log lines.

A setup without ownpast can put the global index, the `reach: every-agent` core files and the memory map in through
CLAUDE.md imports; ownpast writes no imports, so the global index and the map are SessionStart levels of their own,
the every-agent files stay in the core block of the main session, and a subagent gets them and the map from a
SubagentStart hook (subagent_core); no agent gets the index at its start, it reads it through the recall skill.
In Claude Code a subagent and an in-process teammate run SubagentStart and no SessionStart, and a teammate in its own
tmux pane runs SessionStart and no SubagentStart, so each agent gets the text once. Each hook's output is capped at
10,000 characters, so the core is split across several hook commands (part N of M).
"""

import datetime
import json
import os
import re
from pathlib import Path

from ownpast.memory.layout import DIR_MODE, HOOK_CAP, INDEX_NAME, PERSONAL
from ownpast.memory.recall import CORE_LOAD_BECAUSE, LOG_NAME, MCP_CORE_LOAD_BECAUSE, Roots

LEVELS = ("global", "map", "project", "repo", "personal")
OVERSIZED_BECAUSE = "session start: core file too large for a hook"
EVERY_AGENT = re.compile(r"\A---\n(?:.*\n)*?reach:\s*every-agent\s*\n(?:.*\n)*?---\n", re.M)


def _append(roots: Roots, lines: list[dict[str, object]]) -> None:
    roots.state.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
    with (roots.state / LOG_NAME).open("a", encoding="utf-8") as handle:
        for line in lines:
            handle.write(json.dumps(line, ensure_ascii=False) + "\n")


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def index_block(label: str, directory: str, part: int, parts: int) -> str:
    """Part `part` of `parts` of the index; empty when the index needs fewer parts."""
    index = os.path.join(directory, INDEX_NAME)
    head = f"[memory] {label} dir {directory}"
    if not os.path.isfile(index):
        return head + " — no memories yet" if part == 1 else ""
    chunks, current = [], ""
    with open(index, encoding="utf-8") as handle:
        lines = handle.read().strip().splitlines(keepends=True)
    for line in lines:
        if current and len(current) + len(line) > HOOK_CAP - len(head) - 40:
            chunks.append(current)
            current = ""
        current += line
    chunks.append(current)
    if part > len(chunks):
        return ""
    text = f"{head} — index part {part}/{len(chunks)}:\n{chunks[part - 1].rstrip()}"
    if part == parts and len(chunks) > parts:
        shown = sum(chunk.count("\n") for chunk in chunks[:parts])
        text += (
            f"\n[memory] index continues beyond the hooks (line {shown + 1} on): call the Skill tool with skill"
            ' `ownpast:memory-recall` and args `index task="<what you are doing>" path=<repo>`'
        )
    return text


def memory_dirs(roots: Roots) -> list[tuple[str, int]]:
    """Every dir below this identity's memory root that holds an index, with its memory count, sorted; the personal
    dir inside the root is left out."""
    store, personal = os.path.realpath(roots.store), os.path.realpath(roots.personal)
    found = []
    for root, dirs, files in os.walk(store):
        dirs[:] = sorted(
            d for d in dirs if not d.startswith(".") and os.path.realpath(os.path.join(root, d)) != personal
        )
        if root != store and INDEX_NAME in files:
            with open(os.path.join(root, INDEX_NAME), encoding="utf-8") as handle:
                count = sum(1 for line in handle if line.lstrip().startswith("- "))
            found.append((os.path.relpath(root, store), count))
    return found


def memory_map(roots: Roots) -> str:
    """The memory map: the dirs below the root with their memory counts and what each kind of dir holds, built at
    session start rather than kept in a file."""
    rows = [f"- `{rel}` ({count})" for rel, count in memory_dirs(roots)]
    return (
        "## Memory map\n"
        "Built by ownpast when a session or a subagent starts; there is no file to edit."
        " Kinds: the global index (the store root) holds cross-project practice;"
        " `<group>/` holds what is true for every repo of a group; `<group>/<repo>/` holds one codebase's facts;"
        " the personal dir (paths `personal:…`) holds the user and working together."
        " Types: feedback (how to work), project (a fact about a codebase or domain),"
        " reference (a recipe or pointer).\n"
        "Memory dirs below the root (memory count):\n" + "\n".join(rows) + "\n"
        "For a task in another repo than the current one, read its index: call the Skill tool with skill"
        ' `ownpast:memory-recall` and args `index task="<what you are doing>" repo=<dir>`.\n'
    )


def core_files(core: str) -> list[str]:
    """The core's memory files by name; a folder, even one named like a memory, is none."""
    return sorted(path.name for path in Path(core).glob("*.md") if path.is_file())


def reaches_every_agent(path: str) -> bool:
    """A core file whose frontmatter says `reach: every-agent` goes to subagents too, not only to the main session."""
    with open(path, encoding="utf-8") as handle:
        return bool(EVERY_AGENT.match(handle.read()))


SUBAGENT_CORE_HEAD = "## Personal core for every agent\n"


def every_agent_text(core: str, names: list[str]) -> str:
    """The core files marked `reach: every-agent`, frontmatter dropped."""
    parts = []
    for name in names:
        path = os.path.join(core, name)
        if reaches_every_agent(path):
            with open(path, encoding="utf-8") as handle:
                body = EVERY_AGENT.sub("", handle.read(), count=1).strip()
            parts.append(f"(personal:core/{name})\n{body}")
    return SUBAGENT_CORE_HEAD + ("\n\n".join(parts) if parts else "(no core file has reach: every-agent)") + "\n"


def subagent_core(roots: Roots) -> str:
    """What a subagent's prompt gets in front: the every-agent core files when one is marked, then the memory map;
    the SubagentStart hook splits it under the cap. The index is left out, as at session start: a long one would fill
    the hooks and push the core out, and the recall skill gives all of it."""
    parts = []
    core = os.path.join(roots.personal, "core")
    names = core_files(core)
    marked = [n for n in names if reaches_every_agent(os.path.join(core, n))]
    if marked:
        parts.append(every_agent_text(core, marked))
    parts.append(memory_map(roots))
    return "\n".join(parts)


def closing_lines(rest: list[str], too_large: list[tuple[str, int, int]]) -> str:
    text = ""
    if rest:
        text += (
            "\n[memory] core continues beyond the hooks; before your first reply, open each core file it cut,"
            " one Skill tool call per file:\n"
        ) + "\n".join(
            "  call the Skill tool with skill `ownpast:memory-recall` and args"
            f' `open file={PERSONAL}core/{name} because="session start: core" purpose=load`'
            for name in rest
        )
    for name, size, limit in too_large:
        text += (
            f"\n[memory] {PERSONAL}core/{name} is too large for one start hook ({size:,} characters, at most"
            f" {limit:,}): it is not in your context. Before your first reply, read it with this Skill tool call:\n"
            "  call the Skill tool with skill `ownpast:memory-recall` and args"
            f' `open file={PERSONAL}core/{name} because="{OVERSIZED_BECAUSE}" purpose=review`\n'
            "  Then tell the user that this core file needs splitting into smaller ones."
        )
    return text


def personal_start(roots: Roots, source: str, part: int, parts: int, session: str) -> str | None:
    """Part `part` of `parts` of the personal core, whole files packed under the cap. Each file put in is logged like
    a recall open (purpose=load). Through MCP (source `mcp`) the text is a tool's answer, not a hook's, so a large file
    comes whole."""
    personal, session = roots.personal, session[:8]
    core = os.path.join(personal, "core")
    names = core_files(core)
    if not names:
        return None
    mcp = source == "mcp"
    heads = [
        f"[memory] personal dir {personal}\n{when} core, read at every session start"
        ' (other personal memories are listed by memory-recall index under "personal"):'
        for when in ("Your", "The context was just compacted; your")
    ]
    head = heads[source == "compact"]
    # one room for every start, so a file that fits at startup still fits after a compaction
    room = HOOK_CAP - max(map(len, heads)) - 400
    chunks: list[list[tuple[str, str]]] = []
    current: list[tuple[str, str]] = []
    too_large: list[tuple[str, int, int]] = []
    for name in names:
        heading = f"# personal:core/{name}\n"
        with open(os.path.join(core, name), encoding="utf-8") as handle:
            content = handle.read().strip()
        text = f"{heading}{content}\n"
        if len(text) > room and not mcp:
            too_large.append((name, len(content), room - len(heading) - 1))
            continue
        if current and sum(len(t) for _, t in current) + len(text) > room:
            chunks.append(current)
            current = []
        current.append((name, text))
    chunks.append(current)
    last = min(len(chunks), parts)
    if part > last:
        return None
    prefix = head + "\n" if part == 1 else f"[memory] personal core, part {part}:\n"
    shown = chunks[part - 1]
    rest = [name for chunk in chunks[parts:] for name, _ in chunk]
    while True:
        body = "\n".join(text for _, text in shown) + (closing_lines(rest, too_large) if part == last else "")
        if part < last or len(prefix) + len(body) <= HOOK_CAP or mcp or not shown:
            break
        rest.insert(0, shown.pop()[0])
    at = _now()
    _append(
        roots,
        [
            {
                "at": at,
                "session": session,
                "op": "open",
                "file": f"{PERSONAL}core/{name}",
                "trigger": None,
                "because": MCP_CORE_LOAD_BECAUSE if mcp else CORE_LOAD_BECAUSE,
                "purpose": "load",
            }
            for name, _ in shown
        ],
    )
    return prefix + body


OUTLINE_SENTENCE = 200


def personal_outline(roots: Roots) -> str | None:
    """One line per personal core file: its description and the first sentence of its body; nothing is logged, since
    the core itself is not put in. For a client whose instructions cannot hold the whole core."""
    core = os.path.join(roots.personal, "core")
    names = core_files(core)
    lines = []
    for name in names:
        with open(os.path.join(core, name), encoding="utf-8") as handle:
            text = handle.read()
        m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
        front, body = (m.group(1), m.group(2)) if m else ("", text)
        found = re.search(r"^description:\s*(.*)$", front, re.M)
        description = found.group(1).strip().strip("\"'") if found else ""
        first = re.split(r"(?<=[.!?])\s", " ".join(body.split()), maxsplit=1)[0][:OUTLINE_SENTENCE]
        lines.append(f"- {PERSONAL}core/{name} — {description}: {first}")
    return "\n".join(lines) or None


def session_start(
    roots: Roots,
    level: str,
    part: int,
    parts: int,
    session: str,
    source: str,
    key: list[str] | None,
    outline: bool = False,
) -> dict[str, object]:
    """What one SessionStart hook prints: plain text for an index level, additionalContext for the personal core."""
    if level == "compact":
        _append(roots, [{"at": _now(), "session": session[:8], "op": "compact"}])
        return {"text": None, "additional_context": False}
    if level == "personal" and outline:
        return {"text": personal_outline(roots), "additional_context": False}
    if level == "personal":
        text = personal_start(roots, source, part, parts, session)
        return {"text": text, "additional_context": True}
    if level == "global":
        return {"text": index_block("global", roots.store, part, parts) or None, "additional_context": False}
    if level == "map":
        return {"text": memory_map(roots) if part == 1 else None, "additional_context": False}
    lines = []
    if level == "project" and part == 1:
        lines.append(
            f"[memory] store {roots.store} — global index via the global SessionStart hook;"
            " save/update/delete → ownpast:memory skill"
        )
        if not key:
            lines.append("[memory] not in a git repo — no project/repo memory")
    if key:
        if level == "project":
            block = index_block(f"project {key[0]}", os.path.join(roots.store, key[0]), part, parts)
        else:
            block = index_block(f"repo {key[0]}/{key[1]}", os.path.join(roots.store, *key), part, parts)
        if block:
            lines.append(block)
    return {"text": "\n".join(lines) or None, "additional_context": False}
