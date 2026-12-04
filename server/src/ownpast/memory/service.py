import contextlib
import datetime
import re
import threading
from pathlib import Path

from ownpast.git import GitCommitError, GitCommitter
from ownpast.identities.registry import STATE_DIR_NAME, IdentityRegistry
from ownpast.memory import recall, validity
from ownpast.memory.exceptions import (
    InvalidMemoryLayerError,
    InvalidMemoryPathError,
    MemoryChangedError,
    MemoryMoveError,
    MemoryNotFoundError,
)
from ownpast.memory.layout import CORE_DIR, DIR_MODE, FILE_MODE, INDEX_NAME, MEMORY_DIR, PERSONAL, PERSONAL_DIR
from ownpast.memory.schemas import (
    CardValidity,
    GraphEdge,
    GraphNode,
    IdentityMemory,
    MemoryCard,
    MemoryGraph,
    MemoryLayerView,
    MemoryMove,
    MemoryRoots,
    MemorySave,
    MovedMemories,
    SavedMemory,
)
from ownpast.platform.files import write_atomic

NOT_A_REPOSITORY = "the identity's folder is not a git repository; it is not committed"


def index_of(root: Path, path: Path) -> tuple[Path, str]:
    """The index that lists this memory and the name it is listed under: a core file is `core/<name>.md` in the
    personal index."""
    if path.parent == root / PERSONAL_DIR / CORE_DIR:
        return root / PERSONAL_DIR / INDEX_NAME, f"{CORE_DIR}/{path.name}"
    return path.parent / INDEX_NAME, path.name


LINK = re.compile(r"\[\[([^\]\n]+)\]\]")
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n?(.*)\Z", re.DOTALL)


def layer_of(rel: Path) -> str:
    parts = rel.parent.parts
    if parts[:2] == (PERSONAL_DIR, CORE_DIR):
        return "core"
    if parts[:1] == (PERSONAL_DIR,):
        return "personal"
    return {0: "global", 1: "project"}.get(len(parts), "repo")


def card_of(root: Path, path: Path) -> MemoryCard:
    text = path.read_text(encoding="utf-8")
    match = FRONTMATTER.match(text)
    head, body = (match.group(1), match.group(2)) if match else ("", text)
    fields = dict(line.split(":", 1) for line in head.splitlines() if ":" in line)
    index, name = index_of(root, path)
    indexed = index.exists() and any(names(line, name) for line in index.read_text(encoding="utf-8").splitlines())
    return MemoryCard(
        path=path.relative_to(root).as_posix(),
        frontmatter={key.strip(): value.strip() for key, value in fields.items()},
        body=body.strip(),
        indexed=indexed,
    )


def when_of(card: MemoryCard) -> list[str]:
    return [w.strip() for w in card.frontmatter.get("when", "").strip("[]").split(",") if w.strip()]


def name_of(card: MemoryCard) -> str:
    return card.frontmatter.get("name") or Path(card.path).stem


def names(line: str, name: str) -> bool:
    return recall.index_match(line, name) is not None


class MemoryService:
    """Deterministic saving: the agent decides what, where, the file and its trigger; this writes them as given."""

    def __init__(self, registry: IdentityRegistry, committer: GitCommitter) -> None:
        self._registry = registry
        self._committer = committer
        self._lock = threading.Lock()

    @property
    def lock(self) -> threading.Lock:
        """Held by every write of a memory or an index, the migration's included."""
        return self._lock

    @property
    def committer(self) -> GitCommitter:
        return self._committer

    def folder_of(self, identity: str) -> Path:
        return self._registry.folder_of(identity)

    def identity_folders(self) -> list[Path]:
        return list(self._registry.folders().values())

    def where(self, identity: str, key: str | None = None) -> MemoryRoots:
        folder = self._registry.folder_of(identity)
        root = folder / MEMORY_DIR
        roots = MemoryRoots(memory=str(root), personal=str(root / PERSONAL_DIR), state=str(folder / STATE_DIR_NAME))
        if key is None:
            return roots
        parts = key.split("/")
        if len(parts) != 2 or any(part in ("", ".", "..") or "\\" in part for part in parts):
            raise InvalidMemoryPathError(f"key {key!r} is not <project>/<repo>")
        roots.project, roots.repo = str(root / parts[0]), str(root / parts[0] / parts[1])
        return roots

    def roots(self, identity: str) -> recall.Roots:
        """The identity's memory, personal and state dirs, for memory-recall's index, open and dump."""
        folder = self._registry.folder_of(identity)
        return recall.Roots(folder / MEMORY_DIR, folder / MEMORY_DIR / PERSONAL_DIR, folder / STATE_DIR_NAME)

    def browse(self, identities: list[str]) -> list[IdentityMemory]:
        """Every memory of these identities, layer by layer, with its score, for reading in the UI; nothing is logged,
        but the scores are refreshed first when they are from an earlier day."""
        result = []
        for identity in identities:
            root = self._registry.folder_of(identity) / MEMORY_DIR
            scores = validity.load(self.roots(identity)) if root.is_dir() else {}
            memories = scores.get("memories")
            scored = memories if isinstance(memories, dict) else {}
            layers: dict[tuple[str, str], list[MemoryCard]] = {}
            for path in sorted(root.rglob("*.md")) if root.is_dir() else []:
                if path.name == INDEX_NAME or path.name.startswith(".") or not path.is_file():
                    continue
                rel = path.relative_to(root)
                card = card_of(root, path)
                entry = scored.get(rel.as_posix())
                if isinstance(entry, dict):
                    card.validity = CardValidity.model_validate(entry, strict=False)
                layers.setdefault((layer_of(rel), rel.parent.as_posix()), []).append(card)
            result.append(
                IdentityMemory(
                    identity=identity,
                    layers=[
                        MemoryLayerView(layer=layer, dir=d, memories=cards) for (layer, d), cards in layers.items()
                    ],
                )
            )
        return result

    def graph(self, identity: str) -> MemoryGraph:
        """The identity's memories as a graph: a node per memory file, an edge per [[link]] (to the memory whose
        frontmatter name it names) and per `supersedes`; a link target with no memory becomes a ghost node."""
        root = self._registry.folder_of(identity) / MEMORY_DIR
        cards = (
            [card for layer in self.browse([identity])[0].layers for card in layer.memories] if root.is_dir() else []
        )
        nodes: dict[str, GraphNode] = {}
        for card in cards:
            rel = Path(card.path)
            name = name_of(card)
            nodes[name] = GraphNode(
                id=name,
                path=card.path,
                layer=layer_of(rel),
                dir=rel.parent.as_posix(),
                type=card.frontmatter.get("type"),
                trigger=card.frontmatter.get("description"),
                when=when_of(card),
                indexed=card.indexed,
                validity=card.validity,
            )
        by_stem = {Path(card.path).stem: name_of(card) for card in cards}
        edges: list[GraphEdge] = []
        for card in cards:
            source = name_of(card)
            for target in dict.fromkeys(LINK.findall(card.body)):
                edges.append(GraphEdge(source=source, target=target, kind="link"))
            if card.frontmatter.get("supersedes"):
                edges.append(GraphEdge(source=source, target=card.frontmatter["supersedes"], kind="supersedes"))
        for edge in edges:
            if edge.target not in nodes and edge.target in by_stem:
                edge.target = by_stem[edge.target]  # a supersedes or link naming the file, not the frontmatter name
            if edge.target not in nodes:
                nodes[edge.target] = GraphNode(id=edge.target, ghost=True, indexed=False)
        return MemoryGraph(identity=identity, nodes=list(nodes.values()), edges=edges)

    def save(self, identity: str, memory: MemorySave) -> SavedMemory:
        folder = self._registry.folder_of(identity)
        root = folder / MEMORY_DIR
        path = self._inside(root, memory.path)
        if any(part.lower().endswith(".md") for part in path.relative_to(root).parent.parts):
            raise InvalidMemoryPathError(memory.path, "a memory path: a folder in it ends in .md")
        superseded = [self._inside(root, rel) for rel in memory.unindex]
        warnings: list[str] = []
        with self._lock:
            created = not path.exists()
            if memory.base is not None:
                current = None if created else path.read_bytes()
                version = None if current is None else recall.version_of(current)
                if version != memory.base:
                    raise MemoryChangedError(memory.path, version, None if current is None else recall.text_of(current))
            write_file(folder, path, memory.content)
            index, name = index_of(root, path)
            changed = {path, set_index_line(folder, index, name, f"- {name} — {memory.trigger}")}
            for old in superseded:
                old_index, old_name = index_of(root, old)
                changed.add(set_index_line(folder, old_index, old_name, None))
            rel = path.relative_to(root).as_posix()
            message = f"memory: {'add' if created else 'update'} {rel}{reason_suffix(memory.reason)}"
            commit = commit_or_warn(self._committer, folder, sorted(changed), message, warnings, "saved")
            version = recall.version_of(path.read_bytes())
        return SavedMemory(path=rel, created=created, commit=commit, warnings=warnings, version=version)

    def mark_measured(self, identity: str, rel_paths: list[str]) -> list[str]:
        """Give each codebase fact or recipe among these memories that has no `source` the source `measured`,
        confirmed today, in one commit: a use that held has checked it against the code. One that misled since its
        last change needs a fix instead, and is left as it is. The answer's lines."""
        folder = self._registry.folder_of(identity)
        root = folder / MEMORY_DIR
        marked: dict[str, Path] = {}
        warnings: list[str] = []
        with self._lock:
            unsourced: dict[str, Path] = {}
            for rel in rel_paths:
                path = self._inside(root, rel)
                fm, _ = validity.parse(str(path))
                if fm is not None and not fm.get("source") and validity.code_memory(rel, fm):
                    unsourced[rel] = path
            misled = validity.misled_since_change(self.roots(identity), list(unsourced)) if unsourced else set()
            for rel, path in unsourced.items():
                if rel in misled:
                    continue
                text = path.read_text(encoding="utf-8")
                write_file(folder, path, validity.with_measured_source(text, datetime.date.today().isoformat()))
                marked[rel] = path
            if marked:
                message = f"memory: source measured on {', '.join(marked)}"
                commit_or_warn(self._committer, folder, list(marked.values()), message, warnings, "saved")
        return [f"source measured, confirmed today: {rel}" for rel in marked] + warnings

    def delete(self, identity: str, rel_path: str, reason: str | None = None) -> SavedMemory:
        folder = self._registry.folder_of(identity)
        root = folder / MEMORY_DIR
        path = self._inside(root, rel_path)
        warnings: list[str] = []
        with self._lock:
            if not path.exists():
                raise MemoryNotFoundError(rel_path)
            path.unlink()
            index, name = index_of(root, path)
            changed = [path, set_index_line(folder, index, name, None)]
            rel = path.relative_to(root).as_posix()
            message = f"memory: delete {rel}{reason_suffix(reason)}"
            commit = commit_or_warn(self._committer, folder, changed, message, warnings, "saved")
        return SavedMemory(path=rel, created=False, commit=commit, warnings=warnings)

    def move(self, identity: str, move: MemoryMove) -> MovedMemories:
        """One commit, so git sees each file as renamed and validity follows it."""
        folder = self._registry.folder_of(identity)
        root = folder / MEMORY_DIR
        target = self._layer_inside(root, move.to)
        moves = [(src, target / src.name) for src in (self._inside(root, rel) for rel in move.paths)]
        layer = target.relative_to(root).as_posix() if target != root else "the root"
        with self._lock:
            for part in (target, *target.parents):
                if part.is_relative_to(root) and part.exists() and not part.is_dir():
                    raise MemoryMoveError(f"{part.relative_to(root).as_posix()} is a file, not a dir; nothing moved")
            for src, dst in moves:
                if not src.is_file():
                    raise MemoryNotFoundError(src.relative_to(root).as_posix())
                if src.parent == target:
                    raise MemoryMoveError(f"{src.relative_to(root).as_posix()} is already in {layer}; nothing moved")
                if dst.exists():
                    raise MemoryMoveError(f"{dst.relative_to(root).as_posix()} already exists; nothing moved")
            if len({dst for _, dst in moves}) < len(moves):
                raise MemoryMoveError("two of these memories have the same name; nothing moved")
            touched = {index_of(root, path)[0] for pair in moves for path in pair}
            before = {index: index.read_bytes() if index.exists() else None for index in sorted(touched)}
            new_dirs = [d for d in (target, *target.parents) if d.is_relative_to(folder) and not d.exists()]
            try:
                return self._move(folder, root, moves, layer, move.reason)
            except Exception:
                for index, content in before.items():
                    with contextlib.suppress(OSError):
                        if content is None:
                            index.unlink(missing_ok=True)
                        else:
                            index.write_bytes(content)
                for src, dst in moves:
                    with contextlib.suppress(OSError):
                        if dst.exists() and not src.exists():
                            dst.rename(src)
                for directory in new_dirs:
                    with contextlib.suppress(OSError):
                        directory.rmdir()
                raise

    def _move(
        self, folder: Path, root: Path, moves: list[tuple[Path, Path]], layer: str, reason: str | None
    ) -> MovedMemories:
        warnings: list[str] = []
        indexes: set[Path] = set()
        for src, dst in moves:
            old_index, old_name = index_of(root, src)
            new_index, new_name = index_of(root, dst)
            line = _index_line(old_index, old_name)
            if line is None:
                warnings.append(f"{src.relative_to(root).as_posix()} had no index line; it has none after the move")
                continue
            indexes.add(set_index_line(folder, old_index, old_name, None))
            indexes.add(set_index_line(folder, new_index, new_name, line[0] + new_name + line[1]))
        make_dirs(folder, moves[0][1].parent)
        moved = [dst.relative_to(root).as_posix() for _, dst in moves]
        sources = ", ".join(src.relative_to(root).as_posix() for src, _ in moves)
        message = f"memory: move {sources} to {layer}{reason_suffix(reason)}"
        if not self._committer.is_repository(folder):
            for src, dst in moves:
                src.rename(dst)
            warnings.append(NOT_A_REPOSITORY)
            return MovedMemories(moved=moved, commit=None, warnings=warnings)
        try:
            commit = self._committer.move(folder, moves, message, also=sorted(indexes))
        except GitCommitError as err:
            self._committer.unstage(folder, [path for pair in moves for path in pair] + sorted(indexes))
            raise MemoryMoveError(f"git refused the move, nothing moved: {err}") from err
        return MovedMemories(moved=moved, commit=commit, warnings=warnings)

    def revert(self, identity: str, commits: list[str]) -> list[str]:
        """revert-applied-rows: undo these commits of the identity's memory, newest first; GitCommitError refuses or
        reports an aborted run, which changes nothing."""
        folder = self._registry.folder_of(identity)
        with self._lock:
            return self._committer.revert(folder, commits, MEMORY_DIR)

    @staticmethod
    def _inside(root: Path, rel_path: str) -> Path:
        """A memory's path below the root; `personal:x.md`, as recall names a personal memory, is `personal/x.md`."""
        if rel_path.startswith(PERSONAL):
            rel_path = f"{PERSONAL_DIR}/{rel_path[len(PERSONAL) :]}"
        path = (root / rel_path).resolve()  # an absolute path inside the root is taken as it is
        if not path.is_relative_to(root.resolve()) or path.suffix != ".md" or path.name == INDEX_NAME:
            raise InvalidMemoryPathError(rel_path)
        if path.exists() and not path.is_file():
            raise InvalidMemoryPathError(rel_path, "a memory file: a folder has that name")
        return root / path.relative_to(root.resolve())

    @staticmethod
    def _layer_inside(root: Path, rel_dir: str) -> Path:
        """A layer dir recall reads: the root for an empty one, <group>, <group>/<repo>, personal or personal/core;
        `personal:` and `personal:core`, as recall names them, are the personal ones."""
        sent = rel_dir
        if rel_dir.startswith(PERSONAL):
            rel_dir = f"{PERSONAL_DIR}/{rel_dir[len(PERSONAL) :]}"
        base, path = root.resolve(), (root / rel_dir).resolve()
        parts = path.relative_to(base).parts if path.is_relative_to(base) else (".",)
        personal = parts[:1] == (PERSONAL_DIR,)
        if (
            any(part.startswith(".") or part.lower().endswith(".md") for part in parts)
            or len(parts) > 2
            or (personal and parts[1:] not in ((), (CORE_DIR,)))
        ):
            raise InvalidMemoryLayerError(sent)
        return root / path.relative_to(base)


def reason_suffix(reason: str | None) -> str:
    return f" — {reason}" if reason else ""


def set_index_line(folder: Path, index: Path, name: str, line: str | None) -> Path:
    """Replace the memory's index line in place or add it at the end; None removes it. Other lines stay."""
    lines = index.read_text(encoding="utf-8").splitlines(keepends=True) if index.exists() else []
    kept = [existing for existing in lines if not names(existing, name)]
    at = next((i for i, existing in enumerate(lines) if names(existing, name)), None)
    if line is not None:
        if kept and not kept[-1].endswith("\n"):
            kept[-1] += "\n"
        kept.insert(at if at is not None else len(kept), line + "\n")
    write_file(folder, index, "".join(kept))
    return index


def _index_line(index: Path, name: str) -> tuple[str, str] | None:
    """The memory's index line split around its name, so the same line can list it under another name."""
    if not index.exists():
        return None
    for line in index.read_text(encoding="utf-8").splitlines():
        if (found := recall.index_match(line, name)) is not None:
            return found.group(1), line[found.end() :]
    return None


def make_dirs(folder: Path, directory: Path) -> None:
    current = folder
    for part in directory.relative_to(folder).parts:
        current = current / part
        current.mkdir(mode=DIR_MODE, exist_ok=True)


def write_file(folder: Path, path: Path, content: str | bytes) -> None:
    """Atomically and private, its missing folders below `folder` created private."""
    make_dirs(folder, path.parent)
    write_atomic(path, content, FILE_MODE)


def commit_or_warn(
    committer: GitCommitter, folder: Path, paths: list[Path], message: str, warnings: list[str], done: str
) -> str | None:
    """The commit, or None with a warning that the files are `done` (saved, copied) but not committed."""
    if not committer.is_repository(folder):
        warnings.append(NOT_A_REPOSITORY)
        return None
    try:
        return committer.commit(folder, paths, message)
    except GitCommitError as err:
        warnings.append(f"{done} but not committed: {err}")
        return None
