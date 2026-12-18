import importlib.machinery
import importlib.util
import json
import types
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

import ownpast.cli.main as cli
from ownpast.config import Settings
from ownpast.memory import recall
from tests.conftest import TOKEN, write

ADMIN = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = write(tmp_path / "gitconfig", "[user]\n\tname = Test\n\temail = test@example.com\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


@pytest.fixture
def trial(client: TestClient, isolated_git: None) -> dict[str, str]:
    response = client.post("/api/v1/identities", json={"id": "trial"}, headers=ADMIN)
    return {"Authorization": f"Bearer {response.json()['token']}"}


@pytest.fixture
def memory(settings: Settings) -> Path:
    root = settings.state_dir / "identities" / "trial" / "memory"
    write(root / "MEMORY.md", "- feedback_g.md — When g\n")
    write(root / "feedback_g.md", "G.\n")
    write(root / "acme/shop/MEMORY.md", "- [feedback_r.md](feedback_r.md) — When r\n")
    write(root / "acme/shop/feedback_r.md", "R.\n")
    write(root / "personal/MEMORY.md", "- core/claude_self.md — Who I am\n- user_x.md — When x\n")
    write(root / "personal/core/claude_self.md", "Self.\n")
    write(root / "personal/user_x.md", "X.\n")
    write(root.parent / "journal/outside.md", "Not a memory.\n")
    return root


def call(client: TestClient, auth: dict[str, str], op: str, **body: Any) -> Any:
    return client.post(f"/api/v1/memory/recall/{op}", json={"session": "abcd1234", **body}, headers=auth)


def logged(settings: Settings) -> list[dict[str, Any]]:
    text = (settings.state_dir / "identities" / "trial" / "state" / "memory-recall.log").read_text()
    return [json.loads(line) for line in text.splitlines()]


def test_index_lists_each_layer_with_its_prefix_and_logs_the_task(
    client: TestClient, settings: Settings, trial: dict[str, str], memory: Path
) -> None:
    found = call(client, trial, "index", task="review the shop", cwd="/x/shop", key=["acme", "shop"]).json()

    assert found["store"] == str(memory.resolve())
    assert [(s["label"], s["prefix"], s["entries"]) for s in found["sections"]] == [
        ("global", "", [{"file": "feedback_g.md", "trigger": "When g"}]),
        ("project", "acme/", None),
        ("repo", "acme/shop/", [{"file": "acme/shop/feedback_r.md", "trigger": "When r"}]),
        (
            "personal",
            "personal:",
            [
                {"file": "personal:core/claude_self.md", "trigger": "Who I am"},
                {"file": "personal:user_x.md", "trigger": "When x"},
            ],
        ),
    ]
    assert found["unchanged_since"] is None
    [line] = logged(settings)
    assert {k: v for k, v in line.items() if k != "at"} == {
        "session": "abcd1234",
        "op": "index",
        "task": "review the shop",
        "cwd": "/x/shop",
        "repo": None,
        "digest": found["digest"],
        "part": 1,
        "parts": 1,
        "unchanged": False,
    }
    assert (found["part"], found["parts"]) == (1, 1)


def test_a_long_index_comes_in_parts_and_counts_as_known_only_once_every_part_was_read(
    client: TestClient, settings: Settings, trial: dict[str, str], memory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ownpast.memory import recall

    write(memory / "MEMORY.md", "".join(f"- feedback_g{n}.md — When g{n} happens\n" for n in range(6)))
    monkeypatch.setattr(recall, "PART_BUDGET", 80)
    first = call(client, trial, "index", task="review the shop", cwd="/x").json()
    digest, parts = first["digest"], first["parts"]
    early = call(client, trial, "index", task="review the shop", cwd="/x", known=digest).json()
    skipped = call(client, trial, "index", task="review the shop", cwd="/x", part=parts).json()
    rest = [call(client, trial, "index", task="review the shop", cwd="/x", part=n).json() for n in range(2, parts + 1)]
    known = call(client, trial, "index", task="review the shop", cwd="/x", known=digest, part=2).json()
    beyond = call(client, trial, "index", task="review the shop", cwd="/x", part=parts + 1)

    files = [e["file"] for page in [first, *rest] for s in page["sections"] if s["entries"] for e in s["entries"]]
    assert parts > 2
    assert {page["digest"] for page in [first, *rest]} == {digest}
    assert files == [f"feedback_g{n}.md" for n in range(6)] + ["personal:core/claude_self.md", "personal:user_x.md"]
    assert early["sections"] is not None
    assert first["text"].startswith(f"store {memory.resolve()}\nindex {digest} part 1/{parts} ")
    assert "Open a memory only through: ownpast memory open" in first["text"]
    assert first["footer"] == (
        f"Part 1 of {parts}: run index again with part=2 for the next part, in a call of its own: several parts in one"
        " call outgrow what the client shows whole.\n"
    )
    assert skipped["footer"].startswith("Not complete yet: this session has not read part 2,")
    assert skipped["footer"].endswith("each in a call of its own.\n")
    assert "## project and repo: left out\n" in first["text"]
    assert all("left out" not in page["text"] for page in rest)
    assert rest[-1]["footer"] == f"That was the last part ({parts} of {parts}).\n"
    assert f"index {digest} unchanged since " in known["text"] and f"({parts} parts)" in known["text"]
    assert skipped["missing"] == list(range(2, parts))
    assert rest[-1]["missing"] == []
    assert known["sections"] is None
    assert beyond.status_code == 422
    assert "out of range" in beyond.json()["detail"]


def test_a_known_index_comes_back_as_unchanged_only_in_the_session_that_got_it_and_until_a_compaction(
    client: TestClient, settings: Settings, trial: dict[str, str], memory: Path
) -> None:
    first = call(client, trial, "index", task="review the shop", cwd="/x").json()
    digest = first["digest"]
    again = call(client, trial, "index", task="another task", cwd="/x", known=digest).json()
    stale = call(client, trial, "index", task="another task", cwd="/x", known="0" * 12).json()
    elsewhere = client.post(
        "/api/v1/memory/recall/index",
        json={"session": "ffff0000", "task": "another task", "cwd": "/x", "known": digest},
        headers=trial,
    ).json()
    log = settings.state_dir / "identities" / "trial" / "state" / "memory-recall.log"
    with log.open("a") as handle:
        handle.write(json.dumps({"at": "2026-11-17T12:00:00", "session": "abcd1234", "op": "compact"}) + "\n")
    compacted = call(client, trial, "index", task="another task", cwd="/x", known=digest).json()
    write(memory / "MEMORY.md", "- feedback_g.md — When g changes\n- feedback_n.md — When n\n")
    changed = call(client, trial, "index", task="another task", cwd="/x", known=digest).json()
    after = call(client, trial, "index", task="another task", cwd="/x", known=changed["digest"]).json()
    odd = call(client, trial, "index", task="another task", cwd="/x", known="../x").json()
    unread = client.post(
        "/api/v1/memory/recall/index",
        json={"session": "eeee0000", "task": "another task", "cwd": "/x", "known": digest},
        headers=trial,
    ).json()

    assert first["sections"] is not None
    assert again["sections"] is None
    assert again["digest"] == digest
    assert again["unchanged_since"] == logged(settings)[0]["at"]
    assert stale["sections"] == first["sections"]
    assert elsewhere["sections"] == first["sections"]
    assert compacted["sections"] == first["sections"]
    assert changed["sections"] is None
    assert changed["digest"] != digest
    assert changed["text"].startswith(f"index {changed['digest']} (1 parts) changed since index {digest} (1 parts): ")
    assert changed["text"].endswith("\n+ feedback_n.md — When n\n~ feedback_g.md — When g changes\n")
    assert after["unchanged_since"] is not None
    assert odd["sections"] is not None
    assert unread["sections"] is not None


def test_index_needs_a_task_and_a_repo_that_is_a_store_dir(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    short = call(client, trial, "index", task="x", cwd="/x")
    personal = call(client, trial, "index", task="review the shop", cwd="/x", repo="personal")
    project = call(client, trial, "index", task="review the shop", cwd="/x", repo="acme").json()

    assert short.status_code == 422
    assert "task=" in short.json()["detail"]
    assert personal.status_code == 422
    assert "repo='personal' is no memory dir" in personal.json()["detail"]
    assert [s["label"] for s in project["sections"]] == ["global", "project", "personal"]


def test_a_recall_open_returns_no_text_and_logs_the_trigger_and_why(
    client: TestClient, settings: Settings, trial: dict[str, str], memory: Path
) -> None:
    opened = call(client, trial, "open", file="personal:core/claude_self.md", because="session start: core").json()

    assert opened == {
        "file": "personal:core/claude_self.md",
        "path": str((memory / "personal/core/claude_self.md").resolve()),
        "trigger": "- core/claude_self.md — Who I am",
        "purpose": "recall",
        "text": None,
        "version": recall.version_of((memory / "personal/core/claude_self.md").read_bytes()),
    }
    [line] = logged(settings)
    assert {k: v for k, v in line.items() if k != "at"} == {
        "session": "abcd1234",
        "op": "open",
        "file": "personal:core/claude_self.md",
        "trigger": "- core/claude_self.md — Who I am",
        "because": "session start: core",
        "purpose": "recall",
    }


def test_a_read_that_is_no_recall_returns_the_text(client: TestClient, trial: dict[str, str], memory: Path) -> None:
    opened = call(client, trial, "open", file="acme/shop/feedback_r.md", because="updating r", purpose="save").json()

    assert (opened["trigger"], opened["text"]) == ("- [feedback_r.md](feedback_r.md) — When r", "R.\n")


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"file": "personal/core/claude_self.md", "because": "who I am now"}, "is not a memory in the store"),
        ({"file": "../journal/outside.md", "because": "who I am now"}, "is not a memory in the store"),
        ({"file": "feedback_g.md", "because": "short"}, 'because="<which words'),
        ({"file": "feedback_g.md", "because": "when g holds", "purpose": ""}, "purpose must be one of"),
    ],
)
def test_open_refuses_what_memory_recall_refuses(
    client: TestClient, settings: Settings, trial: dict[str, str], memory: Path, body: dict[str, str], message: str
) -> None:
    refused = call(client, trial, "open", **body)

    assert refused.status_code == 422
    assert message in refused.json()["detail"]
    assert not (settings.state_dir / "identities" / "trial" / "state" / "memory-recall.log").exists()


def test_dump_needs_a_purpose_and_logs_every_file(
    client: TestClient, settings: Settings, trial: dict[str, str], memory: Path
) -> None:
    missing = call(client, trial, "dump", dir="personal:", because="weekly curation")
    dumped = call(client, trial, "dump", dir="personal:", because="weekly curation", purpose="curate").json()

    assert "purpose=curate|review|save is required" in missing.json()["detail"]
    files = ["personal:MEMORY.md", "personal:user_x.md"]
    assert [f["file"] for f in dumped["files"]] == files
    [line] = logged(settings)
    assert (line["op"], line["dir"], line["files"], line["purpose"]) == ("dump", "personal:.", files, "curate")


def frame(client: TestClient, auth: dict[str, str], memory: Path, rel: str, **body: Any) -> Any:
    path = str((memory / rel.replace("personal:", "personal/")).resolve())
    opened = [{"file": rel, "path": path}]
    return client.post(
        "/api/v1/memory/recall/frame", json={"session": "abcd1234", "opened": opened, **body}, headers=auth
    )


def test_frame_puts_a_memory_in_once_per_agent_unless_forced(
    client: TestClient, settings: Settings, trial: dict[str, str], memory: Path
) -> None:
    first = frame(client, trial, memory, "feedback_g.md").json()["context"]
    again = frame(client, trial, memory, "feedback_g.md").json()["context"]
    forced = frame(client, trial, memory, "feedback_g.md", force=True).json()["context"]
    subagent = frame(client, trial, memory, "feedback_g.md", agent="a1").json()["context"]

    version = recall.version_of((memory / "feedback_g.md").read_bytes())
    assert first == (
        "Memory: feedback_g.md · Truthness: unset; held 0, misled 0, irrelevant 0 · Validity: undated"
        f" · version {version}\n\nG.\n"
    )
    assert again.startswith("[memory] feedback_g.md is already in your context (put in at ")
    assert forced == subagent == first
    assert [(e["op"], e["agent"], e["file"]) for e in logged(settings)] == [
        ("inject", "", "feedback_g.md"),
        ("inject", "", "feedback_g.md"),
        ("inject", "a1", "feedback_g.md"),
    ]


def test_the_core_load_counts_for_the_main_agent_until_a_compaction(
    client: TestClient, settings: Settings, trial: dict[str, str], memory: Path
) -> None:
    log = settings.state_dir / "identities" / "trial" / "state" / "memory-recall.log"
    core = {"at": "2026-11-02T09:00:00", "session": "abcd1234", "op": "open", "file": "personal:core/claude_self.md"}
    write(log, json.dumps({**core, "because": "session start: core (hook)", "purpose": "load"}) + "\n")

    loaded = frame(client, trial, memory, "personal:core/claude_self.md").json()["context"]
    with log.open("a") as handle:
        handle.write(json.dumps({"at": "2026-11-02T10:00:00", "session": "abcd1234", "op": "compact"}) + "\n")
    after_compaction = frame(client, trial, memory, "personal:core/claude_self.md").json()["context"]

    assert "already in your context (put in at 09:00)" in loaded
    version = recall.version_of((memory / "personal/core/claude_self.md").read_bytes())
    assert after_compaction == (
        "Memory: personal:core/claude_self.md · Truthness: unset · Validity: not scored (personal)"
        f" · version {version}\n\nSelf.\n"
    )


def test_a_core_load_through_mcp_counts_as_in_context_for_the_main_agent(
    client: TestClient, settings: Settings, trial: dict[str, str], memory: Path
) -> None:
    log = settings.state_dir / "identities" / "trial" / "state" / "memory-recall.log"
    core = {"at": "2026-11-02T09:00:00", "session": "abcd1234", "op": "open", "file": "personal:core/claude_self.md"}
    write(log, json.dumps({**core, "because": "identity_load: core (MCP)", "purpose": "load"}) + "\n")

    loaded = frame(client, trial, memory, "personal:core/claude_self.md").json()["context"]

    assert "already in your context (put in at 09:00)" in loaded


def test_frame_says_nothing_about_a_file_outside_the_memory(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    outside = str(memory.parent / "journal/outside.md")
    body = {"session": "abcd1234", "opened": [{"file": "x.md", "path": outside}]}

    assert client.post("/api/v1/memory/recall/frame", json=body, headers=trial).json() == {"context": None}


def guard(client: TestClient, auth: dict[str, str], *paths: Path, must_exist: bool = True) -> Any:
    body = {"session": "abcd1234", "paths": [str(p) for p in paths], "must_exist": must_exist}
    return client.post("/api/v1/memory/recall/guard", json=body, headers=auth).json()["file"]


def test_guard_names_the_first_memory_not_opened_this_session(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    other = memory.parent / "journal/outside.md"
    personal = memory / "personal/user_x.md"
    missing = memory / "acme/shop/feedback_new.md"

    assert guard(client, trial, other, personal) == "personal:user_x.md"
    assert guard(client, trial, missing) is None
    assert guard(client, trial, missing, must_exist=False) == "acme/shop/feedback_new.md"
    call(client, trial, "open", file="personal:user_x.md", because="when x holds now")
    call(client, trial, "dump", dir=".", because="weekly curation", purpose="curate")
    assert guard(client, trial, personal, memory / "feedback_g.md", memory / "MEMORY.md") is None
    assert guard(client, trial, memory / "acme/shop/feedback_r.md") == "acme/shop/feedback_r.md"


def test_an_opened_memory_lists_the_memories_it_links_to_by_index_line_and_only_a_weak_ones_trust(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    write(memory / "feedback_g.md", "G.\nRelated: [[feedback_r]], [[user_x]], [[feedback_gone]], [[feedback_g]].\n")

    context = frame(client, trial, memory, "feedback_g.md").json()["context"]
    assert "\nRelated:\n" in context
    links = context.split("\nRelated:\n", 1)[1]

    assert "This memory" not in context
    assert "- acme/shop/feedback_r.md — When r\n" in links
    assert "- personal:user_x.md — When x\n" in links
    assert "Truthness" not in links
    assert "- [[feedback_gone]]: no memory of that name" in links
    assert "feedback_g.md —" not in links
    assert "R." not in links and "X." not in links


def test_a_long_memory_with_many_links_is_put_in_and_its_links_give_way(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    for n in range(8):
        write(memory / f"feedback_l{n}.md", f"L{n}.\n")
    links = ", ".join(f"[[feedback_l{n}]]" for n in range(8))
    write(memory / "feedback_g.md", "G" * 8_950 + f"\nRelated: {links}.\n")

    context = frame(client, trial, memory, "feedback_g.md").json()["context"]

    assert context.startswith("Memory: feedback_g.md")
    assert "not put in" not in context
    assert "related line(s) left out: over the size limit" in context
    assert len(context) <= 9_500 + 100


def test_memories_left_out_of_one_call_are_named_first_and_the_note_stays_under_the_hook_cap(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    names = [f"feedback_big{n}" for n in range(6)]
    for name in names:
        write(memory / f"{name}.md", "B" * 3_000 + "\n")
    opened = [{"file": f"{name}.md", "path": str((memory / f"{name}.md").resolve())} for name in names]

    context = client.post(
        "/api/v1/memory/recall/frame", json={"session": "abcd1234", "opened": opened}, headers=trial
    ).json()["context"]

    first = context.splitlines()[0]
    put_in = [name for name in names if f"Memory: {name}.md" in context]
    assert first.startswith("[memory] not put in: ")
    assert put_in and len(put_in) < len(names)
    assert all((f"{name}.md" in first) != (name in put_in) for name in names)
    assert len(context) <= 10_000


def test_a_note_carries_the_type_and_what_a_memory_supersedes_instead_of_its_frontmatter(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    write(
        memory / "feedback_g.md",
        "---\nname: feedback_g\ndescription: When g\ntype: feedback\nsupersedes: feedback_old\n---\nG.\n",
    )

    context = frame(client, trial, memory, "feedback_g.md").json()["context"]

    assert context.startswith("Memory: feedback_g.md (feedback) · supersedes feedback_old · Truthness: ")
    assert "name: feedback_g" not in context and "description:" not in context
    assert "\n\nG.\n" in context


def test_a_linked_memory_shows_its_trust_only_where_it_is_weak(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    write(memory / "MEMORY.md", "- feedback_g.md — When g\n- feedback_guess.md — When guessed\n")
    write(memory / "feedback_guess.md", "---\nname: feedback_guess\nsource: inference\n---\nGuess.\n")
    write(memory / "feedback_g.md", "G.\nRelated: [[feedback_guess]], [[feedback_r]].\n")

    context = frame(client, trial, memory, "feedback_g.md").json()["context"]

    assert "\nRelated:\n" in context
    links = context.split("\nRelated:\n", 1)[1]
    assert "- feedback_guess.md — When guessed\n  Truthness: inference;" in links
    assert "⚠ Weak truthness: it was inferred" in links
    assert "- acme/shop/feedback_r.md — When r\n" in links
    assert links.count("Truthness") == 1


def test_an_index_answer_is_corrected_for_an_agent_that_did_not_read_the_parts_itself(
    client: TestClient, trial: dict[str, str], memory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ownpast.memory import recall

    write(memory / "MEMORY.md", "".join(f"- feedback_g{n}.md — When g{n} happens\n" for n in range(6)))
    monkeypatch.setattr(recall, "PART_BUDGET", 80)

    def index(session: str, **body: Any) -> Any:
        payload = {"session": session, "task": "review the shop", "cwd": "/x", **body}
        return client.post("/api/v1/memory/recall/index", json=payload, headers=trial).json()

    def seen(session: str, agent: str, **body: Any) -> Any:
        payload = {"session": session, "agent": agent, **body}
        return client.post("/api/v1/memory/recall/seen", json=payload, headers=trial).json()["note"]

    first = index("abcd1234")
    digest, parts = first["digest"], first["parts"]
    for n in range(1, parts + 1):
        index("abcd1234", part=n)
        assert seen("abcd1234", "", digest=digest, part=n, parts=parts) is None
    index("abcd1234", part=1)
    assert seen("abcd1234", "sub1", digest=digest, part=1, parts=parts) is None

    told_unchanged = index("abcd1234", known=digest)
    unchanged = seen("abcd1234", "sub1", digest=digest, unchanged=True, parts=parts)
    told_complete = index("abcd1234", part=parts)
    jumped = seen("abcd1234", "sub1", digest=digest, part=parts, parts=parts)
    main = seen("abcd1234", "", digest=digest, unchanged=True, parts=parts)
    index("ffff0000", part=1)
    assert seen("ffff0000", "", digest=digest, part=1, parts=parts) is None
    alone = index("ffff0000", part=parts)
    named = seen("ffff0000", "", digest=digest, part=parts, parts=parts)
    beyond = client.post(
        "/api/v1/memory/recall/seen",
        json={"session": "abcd1234", "digest": digest, "part": 1, "parts": 1_000_000},
        headers=trial,
    )

    assert parts > 2
    assert told_unchanged["sections"] is None and told_complete["missing"] == []
    assert unchanged is not None and "has not read every part" in unchanged
    assert jumped is not None and f"has not read part {', '.join(str(n) for n in range(2, parts))} of index" in jumped
    assert jumped.endswith("each in a call of its own.")
    assert main is None
    assert alone["missing"] == list(range(2, parts)) and named is None
    assert beyond.status_code == 422


HOOKS = Path(__file__).resolve().parents[3] / "connectors" / "claude_code" / "hooks"


def memory_frame(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    monkeypatch.syspath_prepend(str(HOOKS))
    loader = importlib.machinery.SourceFileLoader("memory_frame", str(HOOKS / "memory-frame"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


@pytest.mark.parametrize(("args", "force"), [([], ""), (["force=1"], " force=1")])
def test_the_frame_hook_reads_the_file_path_and_force_from_what_memory_open_prints(
    client: TestClient,
    trial: dict[str, str],
    memory: Path,
    monkeypatch: pytest.MonkeyPatch,
    args: list[str],
    force: str,
) -> None:
    hook = memory_frame(monkeypatch)
    opened = call(client, trial, "open", file="acme/shop/feedback_r.md", because="reviewing the shop").json()
    monkeypatch.setattr(cli, "_recall", lambda op, payload: opened)

    printed = CliRunner().invoke(cli.app, ["memory", "open", "file=acme/shop/feedback_r.md", "because=r", *args]).stdout

    assert hook.OPENED.findall(printed) == [
        ("acme/shop/feedback_r.md", str((memory / "acme/shop/feedback_r.md").resolve()), force)
    ]


def test_the_frame_hook_reads_the_digest_and_parts_from_every_index_answer_header(
    client: TestClient, trial: dict[str, str], memory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ownpast.memory import recall

    hook = memory_frame(monkeypatch)
    write(memory / "MEMORY.md", "".join(f"- feedback_g{n}.md — When g{n} happens\n" for n in range(6)))
    monkeypatch.setattr(recall, "PART_BUDGET", 80)
    first = call(client, trial, "index", task="review the shop", cwd="/x").json()
    digest, parts = first["digest"], first["parts"]
    for n in range(2, parts + 1):
        call(client, trial, "index", task="review the shop", cwd="/x", part=n)
    known = call(client, trial, "index", task="review the shop", cwd="/x", known=digest).json()

    assert parts > 1
    assert hook.PART.findall(first["text"] + first["footer"]) == [(digest, "1", str(parts))]
    assert hook.UNCHANGED.findall(known["text"] + known["footer"]) == [(digest, str(parts))]


def test_a_memory_with_windows_newlines_is_framed_and_opened_with_plain_newlines(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    (memory / "feedback_c.md").write_bytes(b"---\r\nname: feedback_c\r\ntype: feedback\r\n---\r\nC.\r\n")

    note = frame(client, trial, memory, "feedback_c.md").json()["context"]
    opened = call(client, trial, "open", file="feedback_c.md", because="updating c", purpose="save").json()

    assert note.startswith("Memory: feedback_c.md (feedback) · ")
    assert f" · version {recall.version_of((memory / 'feedback_c.md').read_bytes())}\n" in note
    assert note.endswith("\n\nC.\n")
    assert opened["text"] == "---\nname: feedback_c\ntype: feedback\n---\nC.\n"
    (memory / "feedback_c.md").write_bytes(b"---\rname: feedback_c\rtype: feedback\r---\rC.\r")
    reopened = call(client, trial, "open", file="feedback_c.md", because="updating c", purpose="save").json()
    assert reopened["text"] == opened["text"]
    assert reopened["version"] == recall.version_of((memory / "feedback_c.md").read_bytes())


@pytest.mark.parametrize(
    "line",
    [
        "- feedback_d.md - When d",
        "- feedback_d.md \u2013 When d",
        "- feedback_d.md: When d",
        "- [feedback_d.md](feedback_d.md) — When d",
    ],
)
def test_an_index_line_gives_its_trigger_after_any_dash_or_colon(
    client: TestClient, trial: dict[str, str], memory: Path, line: str
) -> None:
    write(memory / "MEMORY.md", f"- feedback_g.md — When g\n{line}\n")

    text = call(client, trial, "index", task="review the shop", cwd="/x").json()["text"]

    assert "- feedback_d.md — When d\n" in text


def test_an_index_outside_a_repo_says_the_project_and_repo_layers_are_left_out(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    outside = call(client, trial, "index", task="review the shop", cwd="/x").json()["text"]
    inside = call(client, trial, "index", task="review the shop", cwd="/x", repo="acme/shop").json()["text"]
    project = call(client, trial, "index", task="review the shop", cwd="/x", repo="acme").json()["text"]

    assert "## project and repo: left out\n" in outside
    assert "left out" not in inside and "left out" not in project


def test_an_opened_memory_names_the_trigger_of_a_linked_memory_whatever_its_separator(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    write(memory / "MEMORY.md", "- feedback_g.md — When g\n- feedback_d.md: When d\n")
    write(memory / "feedback_g.md", "G. See [[feedback_d]].\n")
    write(memory / "feedback_d.md", "D.\n")

    note = frame(client, trial, memory, "feedback_g.md").json()["context"]

    assert "- feedback_d.md — When d" in note


def test_a_changed_index_counts_as_read_only_for_an_agent_that_read_the_old_one(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    def seen(agent: str, **body: Any) -> Any:
        payload = {"session": "abcd1234", "agent": agent, **body}
        return client.post("/api/v1/memory/recall/seen", json=payload, headers=trial).json()["note"]

    assert seen("", digest="a" * 12, part=1, parts=1) is None
    main = seen("", digest="b" * 12, parts=1, since="a" * 12, since_parts=1)
    sub = seen("sub1", digest="b" * 12, parts=1, since="a" * 12, since_parts=1)
    again = seen("", digest="b" * 12, parts=1, unchanged=True)

    assert main is None and again is None
    assert sub is not None and "has not read every part of index aaaaaaaaaaaa itself" in sub


def test_the_changed_lines_name_what_came_what_changed_and_what_went() -> None:
    def index(*entries: tuple[str, str]) -> list[dict[str, Any]]:
        return [{"label": "global", "prefix": "", "entries": [{"file": f, "trigger": t} for f, t in entries]}]

    old = index(("a.md", "When a"), ("b.md", "When b"), ("c.md", "When c"))
    new = index(("a.md", "When a"), ("b.md", "When b now"), ("d.md", "When d"))

    assert recall.changes(old, new) == "+ d.md — When d\n~ b.md — When b now\n- c.md (no longer in the index)\n"
    assert recall.changes(old, old) == "(no index line differs)\n"


def test_a_changed_index_comes_whole_when_its_layers_differ(
    client: TestClient, trial: dict[str, str], memory: Path
) -> None:
    first = call(client, trial, "index", task="review the shop", cwd="/x").json()
    other = call(
        client, trial, "index", task="review the shop", cwd="/x", repo="acme/shop", known=first["digest"]
    ).json()

    assert other["sections"] is not None


def test_a_changed_index_comes_whole_when_it_moved_to_another_repo_or_the_change_outgrows_a_part(
    client: TestClient, trial: dict[str, str], memory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(memory / "acme/web/MEMORY.md", "- feedback_w.md — When w\n")
    shop = call(client, trial, "index", task="review the shop", cwd="/x", repo="acme/shop").json()
    web = call(client, trial, "index", task="review the web", cwd="/x", repo="acme/web", known=shop["digest"]).json()
    first = call(client, trial, "index", task="review the shop", cwd="/x").json()
    write(memory / "MEMORY.md", "".join(f"- feedback_{n}.md — When {n} " + "x" * 80 + "\n" for n in range(120)))
    grown = call(client, trial, "index", task="review the shop", cwd="/x", known=first["digest"]).json()

    assert web["sections"] is not None
    assert grown["sections"] is not None


def test_a_snapshot_that_cannot_be_kept_leaves_the_index_answer_as_it_is(
    client: TestClient, settings: Settings, trial: dict[str, str], memory: Path
) -> None:
    write(settings.state_dir / "identities" / "trial" / "state" / "index-snapshots", "not a folder")

    answer = call(client, trial, "index", task="review the shop", cwd="/x")

    assert answer.status_code == 200 and answer.json()["sections"] is not None
