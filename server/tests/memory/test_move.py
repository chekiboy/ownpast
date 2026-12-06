import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ownpast.config import Settings
from ownpast.memory import service as service_module
from ownpast.memory.validity import commit_times
from tests.conftest import write
from tests.memory.test_save import ADMIN, CONTENT, PATH, git, root, save
from tests.memory.test_validity import post

OLD = "2026-01-05T10:00:00+00:00"
OLD_DAY = OLD[:10]


@pytest.fixture
def trial(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    config = write(tmp_path / "gitconfig", "[user]\n\tname = Test\n\temail = test@example.com\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    response = client.post("/api/v1/identities", json={"id": "trial"}, headers=ADMIN)
    return {"Authorization": f"Bearer {response.json()['token']}"}


def days(settings: Settings, path: str) -> tuple[str, str]:
    added, last = commit_times(str(root(settings)))
    return added[path][:10], last[path][:10]


def move(client: TestClient, auth: dict[str, str], **body: Any) -> Any:
    return client.post("/api/v1/memory/memories/move", json={"paths": [PATH], "to": "acme/other", **body}, headers=auth)


def backdate(settings: Settings) -> None:
    """Rewrite the identity's only commits to an old day, as if the memory had been saved then."""
    env = {**os.environ, "FILTER_BRANCH_SQUELCH_WARNING": "1"}
    subprocess.run(
        ["git", "-C", str(root(settings).parent), "filter-branch", "-f", "--env-filter",
         f"export GIT_COMMITTER_DATE='{OLD}' GIT_AUTHOR_DATE='{OLD}'"],
        capture_output=True, check=True, env=env,
    )  # fmt: skip


def test_a_move_takes_the_file_and_its_index_line_in_one_commit_that_git_sees_as_a_rename(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    write(root(settings) / "acme/shop/MEMORY.md", "- feedback_a.md — When a\n")
    save(client, trial)
    before = git(settings, "rev-list", "--count", "HEAD")

    moved = move(client, trial, reason="it is about the other repo").json()

    assert (moved["moved"], moved["warnings"]) == (["acme/other/feedback_x.md"], [])
    assert (root(settings) / "acme/other/feedback_x.md").read_bytes() == CONTENT.encode()
    assert not (root(settings) / PATH).exists()
    assert (root(settings) / "acme/shop/MEMORY.md").read_text() == "- feedback_a.md — When a\n"
    assert (root(settings) / "acme/other/MEMORY.md").read_text() == "- feedback_x.md — When x\n"
    assert int(git(settings, "rev-list", "--count", "HEAD")) == int(before) + 1
    assert git(settings, "log", "-1", "--format=%s") == (
        f"memory: move {PATH} to acme/other — it is about the other repo\n"
    )
    assert f"R100\tmemory/{PATH}\tmemory/acme/other/feedback_x.md" in git(settings, "show", "-M", "--name-status")
    assert moved["commit"] and git(settings, "status", "--porcelain") == ""


def test_a_moved_memory_keeps_its_first_commit_and_last_change_but_an_edit_after_it_counts(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    backdate(settings)

    move(client, trial)

    assert days(settings, "acme/other/feedback_x.md") == (OLD_DAY, OLD_DAY)
    save(client, trial, path="acme/other/feedback_x.md", content=CONTENT + "Edited.\n")
    added, last = days(settings, "acme/other/feedback_x.md")
    assert added == OLD_DAY and last != OLD_DAY


def test_a_rename_that_also_edits_the_file_is_a_change(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial, content=CONTENT + "\n".join(f"Line {n} of the recipe." for n in range(20)) + "\n")
    backdate(settings)
    folder = root(settings).parent
    subprocess.run(["git", "-C", str(folder), "mv", f"memory/{PATH}", "memory/feedback_x.md"], check=True)
    with (folder / "memory/feedback_x.md").open("a") as handle:
        handle.write("One more line.\n")
    subprocess.run(["git", "-C", str(folder), "commit", "-qam", "rename and edit"], check=True)

    added, last = days(settings, "feedback_x.md")

    assert added == OLD_DAY and last != OLD_DAY


@pytest.mark.parametrize("core", ["personal/core", "personal:core"])
def test_a_personal_memory_moves_into_the_core_and_is_listed_there_by_its_core_name(
    client: TestClient, settings: Settings, trial: dict[str, str], core: str
) -> None:
    save(client, trial, path="personal:feedback_y.md", trigger="When y")

    moved = move(client, trial, paths=["personal:feedback_y.md"], to=core).json()

    assert moved["moved"] == ["personal/core/feedback_y.md"]
    assert git(settings, "log", "-1", "--format=%s") == "memory: move personal/feedback_y.md to personal/core\n"
    assert "- core/feedback_y.md — When y\n" in (root(settings) / "personal/MEMORY.md").read_text()
    assert "- feedback_y.md" not in (root(settings) / "personal/MEMORY.md").read_text()


def test_a_memory_without_an_index_line_moves_and_is_named_in_a_warning(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    write(root(settings) / "acme/shop/MEMORY.md", "")
    git(settings, "commit", "-qam", "drop the line")

    moved = move(client, trial).json()

    assert moved["warnings"] == [f"{PATH} had no index line; it has none after the move"]
    assert (root(settings) / "acme/other/feedback_x.md").exists() and git(settings, "status", "--porcelain") == ""


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"to": "acme/shop"}, 409),
        ({"paths": ["acme/third/feedback_x.md"], "to": "acme/shop"}, 409),
        ({"paths": [PATH, "acme/third/feedback_x.md"]}, 409),
        ({"paths": ["acme/shop/feedback_none.md"]}, 404),
        ({"to": "acme/project_x.md"}, 422),
        ({"to": "acme/feedback_new.md"}, 422),
        ({"to": "feedback_new.md"}, 422),
        ({"to": "acme/feedback_new.MD"}, 422),
        ({"to": "../outside"}, 422),
        ({"to": ".git"}, 422),
        ({"to": "acme/other/feedback_x.md"}, 422),
        ({"to": "personal/notes"}, 422),
        ({"to": "personal:notes"}, 422),
        ({"paths": ["acme/shop/MEMORY.md"]}, 422),
    ],
    ids=[
        "already-there",
        "target-taken",
        "same-name-twice",
        "missing",
        "a-memory-file",
        "a-group-dir-named-md",
        "a-root-dir-named-md",
        "a-dir-named-md-in-capitals",
        "outside",
        "dot-dir",
        "a-destination-path",
        "below-personal",
        "below-personal-as-recall-names-it",
        "an-index",
    ],
)
def test_a_move_that_cannot_be_done_is_refused_and_changes_nothing(
    client: TestClient, settings: Settings, trial: dict[str, str], body: dict[str, Any], code: int
) -> None:
    save(client, trial)
    save(client, trial, path="acme/third/feedback_x.md")
    save(client, trial, path="acme/project_x.md")
    before = git(settings, "rev-parse", "HEAD")
    indexes = {p: p.read_bytes() for p in root(settings).rglob("MEMORY.md")}

    assert move(client, trial, **body).status_code == code
    assert sorted(p.relative_to(root(settings)).as_posix() for p in root(settings).rglob("*.md")) == [
        "acme/MEMORY.md",
        "acme/project_x.md",
        "acme/shop/MEMORY.md",
        "acme/shop/feedback_x.md",
        "acme/third/MEMORY.md",
        "acme/third/feedback_x.md",
    ]
    assert git(settings, "rev-parse", "HEAD") == before and git(settings, "status", "--porcelain") == ""
    assert {p: p.read_bytes() for p in root(settings).rglob("MEMORY.md")} == indexes
    assert not (root(settings) / "acme/other").exists()


def test_a_move_without_git_still_moves_and_says_it_is_not_committed(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    shutil.rmtree(root(settings).parent / ".git")

    moved = move(client, trial).json()

    assert moved["commit"] is None
    assert moved["warnings"] == ["the identity's folder is not a git repository; it is not committed"]
    assert (root(settings) / "acme/other/feedback_x.md").exists() and not (root(settings) / PATH).exists()


def test_only_an_identity_token_moves(client: TestClient, trial: dict[str, str]) -> None:
    assert move(client, ADMIN).status_code == 403


def test_several_memories_move_to_the_root_in_one_commit_each_with_its_line(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    write(root(settings) / "acme/shop/MEMORY.md", "- feedback_a.md — When a\n")
    save(client, trial)
    save(client, trial, path="acme/shop/feedback_z.md", trigger="When z")
    before = git(settings, "rev-list", "--count", "HEAD")

    moved = move(client, trial, paths=[PATH, "acme/shop/feedback_z.md"], to="").json()

    assert moved["moved"] == ["feedback_x.md", "feedback_z.md"]
    assert (root(settings) / "acme/shop/MEMORY.md").read_text() == "- feedback_a.md — When a\n"
    assert (root(settings) / "MEMORY.md").read_text() == "- feedback_x.md — When x\n- feedback_z.md — When z\n"
    assert int(git(settings, "rev-list", "--count", "HEAD")) == int(before) + 1
    renames = [
        line for line in git(settings, "show", "-M", "--name-status", "--format=").splitlines() if line[0] == "R"
    ]
    assert renames == [
        f"R100\tmemory/{PATH}\tmemory/feedback_x.md",
        "R100\tmemory/acme/shop/feedback_z.md\tmemory/feedback_z.md",
    ]
    assert git(settings, "log", "-1", "--format=%s") == f"memory: move {PATH}, acme/shop/feedback_z.md to the root\n"


@pytest.mark.parametrize("refusal", ["lock", "hook"])
def test_a_move_git_refuses_puts_the_files_and_indexes_back_and_says_nothing_moved(
    client: TestClient, settings: Settings, trial: dict[str, str], refusal: str
) -> None:
    save(client, trial)
    save(client, trial, path="acme/shop/feedback_z.md", trigger="When z")
    indexes = {p: p.read_bytes() for p in root(settings).rglob("MEMORY.md")}
    dot_git = root(settings).parent / ".git"
    if refusal == "lock":  # git mv itself fails
        blocker = write(dot_git / "index.lock", "")
    else:  # git mv succeeds, the commit after it fails
        blocker = write(dot_git / "hooks/pre-commit", "#!/bin/sh\nexit 1\n")
        blocker.chmod(0o755)

    refused = move(client, trial, paths=[PATH, "acme/shop/feedback_z.md"])
    blocker.unlink()

    assert refused.status_code == 409 and refused.json()["detail"].startswith("git refused the move, nothing moved: ")
    assert {p: p.read_bytes() for p in root(settings).rglob("MEMORY.md")} == indexes
    assert (root(settings) / PATH).exists() and (root(settings) / "acme/shop/feedback_z.md").exists()
    assert not (root(settings) / "acme/other").exists() and git(settings, "status", "--porcelain") == ""


def test_a_move_into_the_layer_the_memory_is_in_says_so(client: TestClient, trial: dict[str, str]) -> None:
    save(client, trial)

    refused = move(client, trial, to="acme/shop")

    assert refused.json()["detail"] == f"{PATH} is already in acme/shop; nothing moved"


def test_a_move_that_fails_after_the_first_index_write_puts_that_write_back(
    client: TestClient, settings: Settings, trial: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    save(client, trial)
    indexes = {p: p.read_bytes() for p in root(settings).rglob("MEMORY.md")}
    real = service_module.set_index_line
    calls: list[Path] = []

    def fail_on_the_second(folder: Path, index: Path, name: str, line: str | None) -> Path:
        calls.append(index)
        if len(calls) == 2:
            raise OSError("disk full")
        return real(folder, index, name, line)

    monkeypatch.setattr(service_module, "set_index_line", fail_on_the_second)

    with pytest.raises(OSError, match="disk full"):
        move(client, trial)

    assert len(calls) == 2
    assert {p: p.read_bytes() for p in root(settings).rglob("MEMORY.md")} == indexes
    assert (root(settings) / PATH).exists() and not (root(settings) / "acme/other").exists()
    assert git(settings, "status", "--porcelain") == ""


@pytest.mark.parametrize("to", ["acme/notes", "notes/sub"])
def test_a_target_through_a_file_that_is_not_a_memory_is_refused_before_anything_is_written(
    client: TestClient, settings: Settings, trial: dict[str, str], to: str
) -> None:
    save(client, trial)
    blocker = root(settings) / ("acme/notes" if to == "acme/notes" else "notes")
    write(blocker, "plain\n")
    git(settings, "add", "-A")
    git(settings, "commit", "-qm", "a plain file")
    indexes = {p: p.read_bytes() for p in root(settings).rglob("MEMORY.md")}

    refused = move(client, trial, to=to)

    assert refused.status_code == 409
    assert (
        refused.json()["detail"]
        == f"{blocker.relative_to(root(settings)).as_posix()} is a file, not a dir; nothing moved"
    )
    assert {p: p.read_bytes() for p in root(settings).rglob("MEMORY.md")} == indexes
    assert git(settings, "status", "--porcelain") == ""


def test_a_layer_refusal_quotes_the_target_as_it_was_sent(client: TestClient, trial: dict[str, str]) -> None:
    save(client, trial)

    refused = move(client, trial, to="personal:notes")

    assert refused.json()["detail"].startswith("'personal:notes' is not a memory layer: the root as \"\", ")


def test_each_rollback_step_runs_when_an_earlier_one_fails(
    client: TestClient, settings: Settings, trial: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    save(client, trial)
    hook = write(root(settings).parent / ".git/hooks/pre-commit", "#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    old_index = root(settings) / "acme/shop/MEMORY.md"
    old_bytes = old_index.read_bytes()
    new_index = root(settings) / "acme/other/MEMORY.md"  # restored first: the indexes go back in sorted order
    real = Path.unlink

    def refuse_the_new_index(path: Path, missing_ok: bool = False) -> None:
        if path == new_index:
            raise OSError("read-only")
        real(path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", refuse_the_new_index)

    answered = move(TestClient(client.app, raise_server_exceptions=False), trial)

    assert answered.status_code == 409
    assert old_index.read_bytes() == old_bytes
    assert (root(settings) / PATH).exists() and not (root(settings) / "acme/other/feedback_x.md").exists()


def test_a_revert_of_a_move_puts_the_memories_and_their_lines_back_and_keeps_their_age(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    write(root(settings) / "acme/shop/MEMORY.md", "- feedback_a.md — When a\n")
    save(client, trial)
    save(client, trial, path="acme/shop/feedback_z.md", trigger="When z")
    backdate(settings)
    files = {p: p.read_bytes() for p in root(settings).rglob("*.md")}
    moved = move(client, trial, paths=[PATH, "acme/shop/feedback_z.md"]).json()

    reverted = client.post("/api/v1/memory/revert", json={"commits": [moved["commit"]]}, headers=trial)

    assert reverted.status_code == 200 and len(reverted.json()["commits"]) == 1
    assert {p: p.read_bytes() for p in root(settings).rglob("*.md")} == files
    assert git(settings, "status", "--porcelain") == ""
    assert days(settings, PATH) == (OLD_DAY, OLD_DAY)
    assert days(settings, "acme/shop/feedback_z.md") == (OLD_DAY, OLD_DAY)


def recall_open(client: TestClient, auth: dict[str, str], file: str) -> None:
    body = {"session": "abcd1234", "file": file, "because": "the task matches", "purpose": "recall"}
    client.post("/api/v1/memory/recall/open", json=body, headers=auth)


def outcome(client: TestClient, auth: dict[str, str], endpoint: str, **body: Any) -> str:
    return str(post(client, auth, f"outcome/{endpoint}", session="abcd1234", **body).json()["text"])


@pytest.mark.parametrize("given", [PATH, "acme/other/feedback_x.md"])
def test_a_memory_recalled_before_a_move_is_listed_and_recorded_where_it_is_now(
    client: TestClient, settings: Settings, trial: dict[str, str], given: str
) -> None:
    save(client, trial)
    recall_open(client, trial, PATH)
    move(client, trial)

    listed = outcome(client, trial, "reads")
    recorded = outcome(client, trial, "record", outcome="held", paths=[given])

    assert recorded.splitlines()[0] == "recorded held for 1 memories"
    assert listed.startswith(f"acme/other/feedback_x.md (moved from {PATH}) — recall, because: the task matches")
    log = (root(settings).parent / "state/memory-outcomes.log").read_text().split("\t")
    assert log[1:] == ["held", "acme/other/feedback_x.md", "abcd1234\n"]


def test_a_memory_not_recalled_before_its_move_still_has_no_outcome_to_judge(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    save(client, trial, path="acme/shop/feedback_y.md", content=CONTENT.replace("feedback_x", "feedback_y"))
    recall_open(client, trial, "acme/shop/feedback_y.md")
    move(client, trial)

    recorded = outcome(client, trial, "record", outcome="held", paths=["acme/other/feedback_x.md"])

    assert recorded.splitlines()[0] == (
        "skipped acme/other/feedback_x.md: session abcd1234 did not read or recall it, so it has no outcome to judge"
    )


def test_a_memory_moved_twice_after_its_recall_is_recorded_where_the_second_move_put_it(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    recall_open(client, trial, PATH)
    move(client, trial)
    move(client, trial, paths=["acme/other/feedback_x.md"], to="acme/third")

    recorded = outcome(client, trial, "record", outcome="held", paths=[PATH])

    assert recorded.splitlines()[0] == "recorded held for 1 memories"
    assert outcome(client, trial, "reads").startswith(f"acme/third/feedback_x.md (moved from {PATH})")


def logged(settings: Settings) -> list[str]:
    """The paths the outcome log names, in order."""
    lines = (root(settings).parent / "state/memory-outcomes.log").read_text().splitlines()
    return [line.split("\t")[2] for line in lines]


def test_a_new_memory_saved_where_a_moved_one_was_keeps_its_own_path_in_reads_and_record(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    move(client, trial)
    backdate(settings)
    save(client, trial, content=CONTENT.replace("Do x.", "Do x anew."))
    recall_open(client, trial, PATH)

    listed = outcome(client, trial, "reads")
    recorded = outcome(client, trial, "record", outcome="held", paths=[PATH])

    assert listed.startswith(f"{PATH} — recall, because: the task matches")
    assert recorded.splitlines()[0] == "recorded held for 1 memories"
    assert logged(settings) == [PATH]


@pytest.mark.parametrize("given", [PATH, "acme/other/feedback_x.md"])
def test_a_memory_recalled_before_its_move_follows_it_though_a_new_one_took_its_old_path(
    client: TestClient, settings: Settings, trial: dict[str, str], given: str
) -> None:
    save(client, trial)
    recall_open(client, trial, PATH)
    move(client, trial)
    save(client, trial, content=CONTENT.replace("Do x.", "Do x anew."))

    listed = outcome(client, trial, "reads")
    recorded = outcome(client, trial, "record", outcome="held", paths=[given])

    assert listed.startswith(f"acme/other/feedback_x.md (moved from {PATH}) — recall")
    assert recorded.splitlines()[0] == "recorded held for 1 memories"
    assert logged(settings) == ["acme/other/feedback_x.md"]


def test_a_move_into_a_dir_with_a_quote_and_a_non_ascii_letter_is_listed_by_its_plain_path(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    recall_open(client, trial, PATH)
    move(client, trial, to='acme/sh"öp')

    recorded = outcome(client, trial, "record", outcome="held", paths=[PATH])

    assert outcome(client, trial, "reads").startswith(f'acme/sh"öp/feedback_x.md (moved from {PATH})')
    assert recorded.splitlines()[0] == "recorded held for 1 memories"


def test_a_memory_recalled_before_its_move_stays_where_it_went_when_a_new_one_at_its_old_path_moves_too(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    recall_open(client, trial, PATH)
    move(client, trial)
    save(client, trial, content=CONTENT.replace("Do x.", "Do x anew."))
    move(client, trial, to="acme/third")

    assert outcome(client, trial, "reads").startswith(f"acme/other/feedback_x.md (moved from {PATH}) — recall")


def test_the_old_path_still_records_a_memory_recalled_at_both_its_paths(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    recall_open(client, trial, PATH)
    move(client, trial)
    recall_open(client, trial, "acme/other/feedback_x.md")

    recorded = outcome(client, trial, "record", outcome="held", paths=[PATH])

    assert recorded.splitlines()[0] == "recorded held for 1 memories"
    assert logged(settings) == ["acme/other/feedback_x.md"]


def test_the_old_path_records_the_new_memory_there_when_the_session_read_both(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    recall_open(client, trial, PATH)
    move(client, trial)
    backdate(settings)
    log = root(settings).parent / "state/memory-recall.log"
    log.write_text(re.sub(r'"at": "[^"]+"', '"at": "2026-01-04T10:00:00"', log.read_text()))
    save(client, trial, content=CONTENT.replace("Do x.", "Do x anew."))
    recall_open(client, trial, PATH)

    recorded = outcome(client, trial, "record", outcome="held", paths=[PATH])

    assert recorded.splitlines()[0] == "recorded held for 1 memories"
    assert logged(settings) == [PATH]


def test_a_read_with_the_read_tool_after_a_move_is_not_carried_along_by_it(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    move(client, trial)
    backdate(settings)
    save(client, trial, content=CONTENT.replace("Do x.", "Do x anew."))
    body = {"session": "abcd1234", "path": str(root(settings) / PATH)}
    client.post("/api/v1/memory/outcome/read", json=body, headers=trial)

    assert outcome(client, trial, "reads") == PATH


def test_an_old_path_two_moved_memories_share_records_the_one_read_later(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    recall_open(client, trial, PATH)
    move(client, trial)
    backdate(settings)
    log = root(settings).parent / "state/memory-recall.log"
    log.write_text(re.sub(r'"at": "[^"]+"', '"at": "2026-01-04T10:00:00"', log.read_text()))
    save(client, trial, content=CONTENT.replace("Do x.", "Do x anew."))
    recall_open(client, trial, PATH)
    move(client, trial, to="acme/third")

    recorded = outcome(client, trial, "record", outcome="held", paths=[PATH])

    assert recorded.splitlines()[0] == "recorded held for 1 memories"
    assert logged(settings) == ["acme/third/feedback_x.md"]


def test_an_old_path_shared_after_a_read_tool_read_records_the_one_read_later(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    body = {"session": "abcd1234", "path": str(root(settings) / PATH)}
    client.post("/api/v1/memory/outcome/read", json=body, headers=trial)
    move(client, trial)
    backdate(settings)
    reads_log = root(settings).parent / "state/memory-reads.log"
    reads_log.write_text(re.sub(r"^[^\t]+", "2026-01-04T10:00:00+00:00", reads_log.read_text(), flags=re.M))
    save(client, trial, content=CONTENT.replace("Do x.", "Do x anew."))
    recall_open(client, trial, PATH)
    move(client, trial, to="acme/third")

    recorded = outcome(client, trial, "record", outcome="held", paths=[PATH])

    assert recorded.splitlines()[0] == "recorded held for 1 memories"
    assert logged(settings) == ["acme/third/feedback_x.md"]


def test_a_memory_in_a_folder_with_a_quote_and_a_non_ascii_letter_keeps_its_commit_days(
    client: TestClient, settings: Settings, trial: dict[str, str]
) -> None:
    save(client, trial)
    backdate(settings)

    move(client, trial, to='acme/sh"öp')

    assert days(settings, 'acme/sh"öp/feedback_x.md') == (OLD_DAY, OLD_DAY)
