"""The commit a hunt records, from the command: what it prints does not change, and what it writes besides
`hunt.json` holds no commit.

Each test runs `python -m poisson_break` in a child, in a project folder built by the test: in a git repository, in a
folder in no repository, with no git on `PATH` or with a `git` that talks on its error stream
(`tests/hunt_commit_support.py`).

Invariants held here (the command's half):
- BK19.4   With no git on `PATH`, `hunt --yes` exits as it does with git there, and prints, plain and under `--json`,
           what it prints with git there once the hunt's own times are masked: no line more, no note, nothing more on
           the error stream. Its `commit` says `git not found`.
- BK19.5   A git that writes to its error stream: none of its line is in what `hunt` prints, plain or under `--json`.
- BK19.14  Opened again on another commit: `confirm --dry-run` leaves `hunt.json` byte for byte.
- BK19.16  A hunt from 0.3.3, with no `commit`: `findings`, `replay 1` and `confirm --dry-run` print, plain and under
           `--json`, what they print on the same hunt with the key in place, and none writes `hunt.json`.
- BK19.18  Nothing else changes: no line `hunt`, `confirm`, `findings`, `replay` or `recheck` prints, plain or `--json`,
           holds the commit's id or a `why_not` word; every finding file holds exactly a finding's keys;
           `proposals.jsonl`, `candidates.json`, `confirm.json` and each stored row's record hold no `commit` key.
"""

from __future__ import annotations

import json
import re
import shutil
import tomllib
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cli, json_document
from tests.hunt_commit_support import (
    CONFIRMED_CASES,
    CONFIRMED_SETTINGS,
    LOUD,
    WHY_NOT,
    Shim,
    as_0_3_3,
    commit_of,
    desk_plain,
    desk_repo,
    hunt_path,
    keys_anywhere,
    no_commit,
    no_git_path,
    shut_out,
    with_a_finding,
)
from tests.look_support import Ran
from tests.test_release_compat_text import ALWAYS, MAY_LEAVE_OUT

ISO_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[+-]\d{2}:\d{2}|Z)?")


@pytest.fixture(autouse=True)
def _quiet_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    shut_out(monkeypatch, tmp_path)


def _masked(ran: Ran) -> tuple[int, str, str]:
    """What a run printed, its times masked."""
    return ran.exit, ISO_TIME.sub("<time>", ran.out), ISO_TIME.sub("<time>", ran.err)


def _printed(ran: Ran) -> str:
    return ran.out + "\n" + ran.err


# ---------------------------------------------------------------------------
# BK19.4
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("json_flag", [False, True], ids=["plain", "json"])
def test_bk19_4_with_no_git_hunt_prints_what_it_prints_with_git(tmp_path: Path, json_flag: bool) -> None:
    repo, proj = desk_repo(tmp_path)
    words = ["hunt", "--yes", *(["--json"] if json_flag else [])]
    with_git = cli(proj, *words)
    assert with_git.exit == CODES["done"], with_git
    assert commit_of(proj)["sha"] == repo.head()
    if json_flag:
        json_document(with_git)

    shutil.rmtree(proj.hunts)
    without = cli(proj, *words, PATH=no_git_path(tmp_path))
    assert commit_of(proj) == no_commit("git not found")
    assert _masked(without) == _masked(with_git), f"with git:\n{with_git}\n\nwithout:\n{without}"


# ---------------------------------------------------------------------------
# BK19.5, from the command
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("json_flag", [False, True], ids=["plain", "json"])
def test_bk19_5_a_git_that_talks_on_its_error_stream_is_not_heard(tmp_path: Path, json_flag: bool) -> None:
    repo, proj = desk_repo(tmp_path)
    shim = Shim(tmp_path / "shim", "loud")
    import os

    ran = cli(proj, "hunt", "--yes", *(["--json"] if json_flag else []),
              PATH=str(shim.folder) + os.pathsep + os.environ.get("PATH", ""))
    assert ran.exit == CODES["done"], ran
    assert shim.calls(), "the loud git was never run"
    assert commit_of(proj) == {"sha": repo.head(), "clean": True, "why_not": None}
    assert LOUD not in _printed(ran), ran


# ---------------------------------------------------------------------------
# BK19.14, from the command
# ---------------------------------------------------------------------------


def test_bk19_14_confirm_dry_run_on_another_commit_leaves_hunt_json_as_it_was(tmp_path: Path) -> None:
    repo, proj = desk_repo(tmp_path)
    made = cli(proj, "hunt", "--yes")
    assert made.exit == CODES["done"], made
    repo.edit(text="the second commit\n")
    repo.commit("second")
    before = hunt_path(proj).read_bytes()
    for words in (("confirm", "--dry-run"), ("confirm", "--dry-run", "--json")):
        ran = cli(proj, *words)
        assert ran.exit == CODES["done"], ran
        assert hunt_path(proj).read_bytes() == before, words


# ---------------------------------------------------------------------------
# BK19.16, from the command
# ---------------------------------------------------------------------------

READERS = (("findings",), ("findings", "--json"), ("replay", "1"), ("replay", "1", "--json"),
           ("confirm", "--dry-run"), ("confirm", "--dry-run", "--json"))


def test_bk19_16_a_hunt_from_0_3_3_reads_as_it_does_with_the_key(tmp_path: Path) -> None:
    _, proj = desk_repo(tmp_path, case_list=CONFIRMED_CASES, **CONFIRMED_SETTINGS)
    with_a_finding(proj)

    def read_all() -> list[tuple[int, str, str]]:
        found = []
        for words in READERS:
            before = hunt_path(proj).read_bytes()
            ran = cli(proj, *words)
            assert hunt_path(proj).read_bytes() == before, f"{words} wrote hunt.json"
            found.append(_masked(ran))
        return found

    with_the_key = read_all()
    assert all(exit_code == CODES["done"] for exit_code, _, _ in with_the_key), with_the_key
    as_0_3_3(proj)
    assert read_all() == with_the_key


# ---------------------------------------------------------------------------
# BK19.18
# ---------------------------------------------------------------------------

CHAIN = (("hunt", "--yes"), ("confirm", "--yes"), ("findings",), ("replay", "1"), ("recheck", "--yes"))


def _no_commit_in(proj: Project, sha: str | None) -> None:
    """What the hunt wrote besides `hunt.json` holds no `commit` key and not the commit's id."""
    folder = proj.hunt("desk-1")
    findings = sorted((folder / "findings").glob("*.toml"))
    assert findings, "the chain wrote no finding"
    for path in findings:
        held = tomllib.loads(path.read_text(encoding="utf-8"))
        assert ALWAYS <= set(held) <= ALWAYS | MAY_LEAVE_OUT, (path.name, sorted(held))
        assert "commit" not in keys_anywhere(held), path.name
    proposals = folder / "proposals.jsonl"
    documents: list[tuple[str, Any]] = [
        (f"proposals.jsonl:{n}", json.loads(line))
        for n, line in enumerate(proposals.read_text(encoding="utf-8").splitlines(), start=1) if line.strip()
    ] if proposals.exists() else []
    for name in ("candidates.json", "confirm.json"):
        path = folder / name
        assert path.exists(), name
        documents.append((name, json.loads(path.read_text(encoding="utf-8"))))
    for name, document in documents:
        assert "commit" not in keys_anywhere(document), name

    from poisson_prove.store import Store

    store = Store(folder / "store")
    for run in store.runs():
        for row in store.read(run).to_dict("records"):
            meta = row["meta"]
            assert "commit" not in keys_anywhere(meta), (run, meta)
            if sha is not None:
                assert sha not in json.dumps(meta, default=str), run
    if sha is not None:
        for path in folder.rglob("*"):
            if path.is_file() and path.name != "hunt.json" and path.suffix in (".json", ".jsonl", ".toml"):
                assert sha not in path.read_text(encoding="utf-8"), path


def _names_no_commit(ran: Ran, sha: str | None) -> None:
    printed = _printed(ran)
    if sha is not None:
        assert sha not in printed and sha[:7] not in printed, ran
    assert not [word for word in WHY_NOT if word in printed], ran


@pytest.mark.parametrize("json_flag", [False, True], ids=["plain", "json"])
def test_bk19_18_no_command_prints_the_commit_and_no_other_file_holds_it(tmp_path: Path, json_flag: bool) -> None:
    repo, proj = desk_repo(tmp_path, case_list=CONFIRMED_CASES, **CONFIRMED_SETTINGS)
    sha = repo.head()
    for words in CHAIN:
        ran = cli(proj, *words, *(["--json"] if json_flag else []))
        assert ran.exit in (CODES["done"], CODES["check"]), (words, ran)
        _names_no_commit(ran, sha)
    assert commit_of(proj)["sha"] == sha
    _no_commit_in(proj, sha)


@pytest.mark.parametrize("json_flag", [False, True], ids=["plain", "json"])
def test_bk19_18_a_hunt_with_no_commit_prints_no_word_of_why_not(tmp_path: Path, json_flag: bool) -> None:
    proj = desk_plain(tmp_path)
    ran = cli(proj, "hunt", "--yes", *(["--json"] if json_flag else []))
    assert ran.exit == CODES["done"], ran
    assert commit_of(proj) == no_commit("not a git repository")
    _names_no_commit(ran, None)
