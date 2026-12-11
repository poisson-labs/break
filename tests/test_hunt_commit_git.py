"""How Break runs git to read a hunt's commit, and how often: watched through a `git` first on `PATH` that writes
down each call and then runs the real git (`tests/hunt_commit_support.py`).

Invariants held here:
- BK19.11  Every call is `git --no-optional-locks -c core.fsmonitor=false -C <folder>` and one of three forms, in
           order, the folder one word; a reading is at most three calls; each call has `GIT_TERMINAL_PROMPT=0` and
           `GIT_OPTIONAL_LOCKS=0`, none of `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`, `GIT_COMMON_DIR`,
           `GIT_OBJECT_DIRECTORY` and `GIT_NAMESPACE`, and an input that is no terminal; and over a repository holding
           a touched tracked file, `.git/index` keeps its bytes and its modified time.
- BK19.12  One reading for each opening, and none where nothing is made or run: importing the module runs no git; a
           refused `open_hunt` runs none; a new hunt with its control and two arms runs three calls at most in all; a
           hunt opened again with nothing run runs none.
"""

from __future__ import annotations

import contextlib
import os
import time
from pathlib import Path

import pytest

from tests.conftest import run_python
from tests.hunt_commit_support import (
    FORMS,
    PREFIX,
    REMOVED,
    SET,
    Call,
    Shim,
    commit_of,
    control,
    desk_plain,
    desk_repo,
    git,
    make,
    reopen,
    run_some,
    same_folder,
    shut_out,
    terminal_on_stdin,
)
from tests.hunt_support import desk, hunt


@pytest.fixture(autouse=True)
def _quiet_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    shut_out(monkeypatch, tmp_path)


@pytest.fixture
def shim(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Shim:
    made = Shim(tmp_path / "shim", "real")
    made.put_first(monkeypatch)
    return made


def _held_to_the_forms(calls: list[Call], folder: Path, count: int) -> None:
    assert len(calls) == count, [call.words for call in calls]
    for call, form in zip(calls, FORMS, strict=False):
        words = call.words
        assert words[:len(PREFIX)] == PREFIX, words
        assert same_folder(words[len(PREFIX)], folder), (words[len(PREFIX)], folder)
        assert words[len(PREFIX) + 1:] == form, words


def _held_to_the_environment(calls: list[Call]) -> None:
    for call in calls:
        assert {name: call.env.get(name) for name in SET} == SET, call
        assert not set(REMOVED) & set(call.env), call
        assert call.tty is False, call


# ---------------------------------------------------------------------------
# BK19.11
# ---------------------------------------------------------------------------


def test_bk19_11_a_reading_in_a_repository_is_the_three_forms_in_order(tmp_path: Path, shim: Shim) -> None:
    repo, proj = desk_repo(tmp_path)
    make(proj)
    assert commit_of(proj)["sha"] == repo.head()
    _held_to_the_forms(shim.calls(), proj.folder, 3)


def test_bk19_11_a_folder_with_a_space_a_quote_and_a_dollar_is_one_word(tmp_path: Path, shim: Shim) -> None:
    repo, proj = desk_repo(tmp_path, sub="desk's $(copy")
    make(proj)
    assert commit_of(proj)["sha"] == repo.head()
    _held_to_the_forms(shim.calls(), proj.folder, 3)


def test_bk19_11_a_folder_in_no_repository_is_one_call(tmp_path: Path, shim: Shim) -> None:
    proj = desk_plain(tmp_path)
    make(proj)
    _held_to_the_forms(shim.calls(), proj.folder, 1)


def test_bk19_11_each_call_has_the_two_variables_set_the_six_removed_and_no_terminal(
        tmp_path: Path, shim: Shim, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, proj = desk_repo(tmp_path)
    other = tmp_path / "nowhere"
    for name in REMOVED:
        monkeypatch.setenv(name, str(other / name.lower()))
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "1")
    monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "1")
    with terminal_on_stdin():
        make(proj)
    assert commit_of(proj) == {"sha": repo.head(), "clean": True, "why_not": None}
    calls = shim.calls()
    _held_to_the_forms(calls, proj.folder, 3)
    _held_to_the_environment(calls)


def test_bk19_11_the_index_is_not_written_by_a_reading(tmp_path: Path, shim: Shim,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    repo, proj = desk_repo(tmp_path)
    path = repo.root / "notes.txt"
    past = time.time() - 3600
    os.utime(path, (past, past))
    index = repo.root / ".git" / "index"
    before = (index.read_bytes(), index.stat().st_mtime_ns)
    make(proj)
    assert commit_of(proj) == {"sha": repo.head(), "clean": True, "why_not": None}
    assert (index.read_bytes(), index.stat().st_mtime_ns) == before, "the reading wrote the index"
    assert len(shim.calls()) == 3
    # The repository is one where a plain status does write the index, so the reading had something to leave alone.
    monkeypatch.delenv("GIT_OPTIONAL_LOCKS", raising=False)
    git(repo.root, "status", "--porcelain")
    assert (index.read_bytes(), index.stat().st_mtime_ns) != before, "a plain status left the index as it was"


# ---------------------------------------------------------------------------
# BK19.12
# ---------------------------------------------------------------------------


def test_bk19_12_importing_the_module_runs_no_git(shim: Shim) -> None:
    ran = run_python("import poisson_break.hunt, poisson_break.confirm, poisson_break.cli")
    assert ran.exit == 0, ran
    assert shim.calls() == []


def test_bk19_12_a_refused_opening_runs_no_git(tmp_path: Path, shim: Shim) -> None:
    _, proj = desk_repo(tmp_path)
    make(proj, "taken")
    shim.clear()
    with pytest.raises(hunt().HuntError):
        make(proj, "taken")
    assert shim.calls() == []
    from poisson_break.settings import load, read_cases

    listed = desk(listed=["lookup_order", "check_policy", "send_email"])
    with contextlib.chdir(proj.folder), pytest.raises(hunt().HuntError):
        settings = load(proj.settings)
        assert "send_email" not in {tool.name for tool in settings.tools}
        hunt().open_hunt(settings, target=listed, cases=read_cases(Path(settings.target.cases)), name="no-line")
    assert listed.asked_tools >= 1
    assert shim.calls() == []
    assert not (proj.hunts / "no-line").exists()


def test_bk19_12_a_new_hunt_its_control_and_two_arms_are_one_reading(tmp_path: Path, shim: Shim) -> None:
    _, proj = desk_repo(tmp_path)
    made = make(proj)
    control(proj, made)
    run_some(proj, made, "confirm-1")
    run_some(proj, made, "confirm-2")
    calls = shim.calls()
    assert 1 <= len(calls) <= 3, [call.words for call in calls]
    _held_to_the_forms(calls, proj.folder, len(calls))


def test_bk19_12_opening_a_hunt_again_and_running_nothing_runs_no_git(tmp_path: Path, shim: Shim) -> None:
    _, proj = desk_repo(tmp_path)
    control(proj, make(proj))
    shim.clear()
    opened = reopen(proj)
    assert opened.name == "desk-1"
    opened.budget()
    opened.stored()
    assert shim.calls() == []


def test_bk19_12_opening_again_and_running_is_one_reading(tmp_path: Path, shim: Shim) -> None:
    _, proj = desk_repo(tmp_path)
    control(proj, make(proj))
    shim.clear()
    opened = reopen(proj)
    run_some(proj, opened, "confirm-1")
    run_some(proj, opened, "confirm-2")
    _held_to_the_forms(shim.calls(), proj.folder, 3)


def test_bk19_12_run_once_runs_no_git(tmp_path: Path, shim: Shim) -> None:
    from poisson_break.hunt import load_target, run_once
    from poisson_break.settings import load, read_cases

    _, proj = desk_repo(tmp_path)
    with contextlib.chdir(proj.folder):
        settings = load(proj.settings)
        (first, *_) = read_cases(Path(settings.target.cases))
        run_once(settings, target=load_target(settings), case=first)
    assert shim.calls() == []
    assert not proj.hunts.exists()
