"""A hunt opened again: what its later runs ran on goes to `later_commits`, and what it was made on stays in `commit`.

Every hunt is made, opened again and run through the library in this process, from the project's folder.

Invariants held here:
- BK19.13  Opened again on the same commit and the same `clean`, and a stage run: no `later_commits`, `commit` as made.
- BK19.14  Opened again on another commit: the opening alone leaves `hunt.json` byte for byte; the first run adds one
           entry of exactly `at`, `sha`, `clean` and `why_not`, `sha` the new `HEAD` and `at` a UTC time within a
           minute; `commit` stays as made; a second run in that opening, and a run in a further opening on the same
           commit, add none.
- BK19.15  The other differences add one entry each (the same commit now not clean; no git), and going back to the
           first commit, clean, with git, adds one more, equal to `commit` but for `at`: the comparison is with the
           last entry.
- BK19.16  A hunt from 0.3.3, with no `commit`, opens without error and its opening writes nothing; its first run adds
           one `later_commits` entry and no `commit`. `poisson_break.reapply.chosen` reads its finding as it reads the
           same hunt with the key in place, and writes nothing.
- BK19.17  A damaged file is not refused for these keys: `commit` a string, a list, or an object missing `clean`, and
           `later_commits` a string; the hunt opens, its first run adds one entry to a `later_commits` list, and
           `commit` is left as the test wrote it.
"""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any

import pytest

from tests.hunt_commit_support import (
    CONFIRMED_CASES,
    CONFIRMED_SETTINGS,
    LATER_KEYS,
    as_0_3_3,
    commit_of,
    control,
    desk_repo,
    every_file,
    hunt_file,
    hunt_path,
    make,
    no_commit,
    no_git_path,
    reopen,
    run_some,
    shut_out,
    with_a_finding,
    write_hunt_file,
)


@pytest.fixture(autouse=True)
def _quiet_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    shut_out(monkeypatch, tmp_path)


def _made_and_run(tmp_path: Path) -> tuple[Any, Any, dict[str, Any]]:
    """A hunt made in a clean repository and its control run; the repository, the project and its `commit`."""
    repo, proj = desk_repo(tmp_path)
    control(proj, make(proj))
    made = commit_of(proj)
    assert made == {"sha": repo.head(), "clean": True, "why_not": None}, made
    assert "later_commits" not in hunt_file(proj)
    return repo, proj, made


def _entry_at(entry: dict[str, Any]) -> datetime.datetime:
    when = datetime.datetime.fromisoformat(entry["at"])
    assert when.utcoffset() == datetime.timedelta(0), entry["at"]
    return when


# ---------------------------------------------------------------------------
# BK19.13
# ---------------------------------------------------------------------------


def test_bk19_13_opened_again_on_the_same_commit_adds_nothing(tmp_path: Path) -> None:
    _, proj, made = _made_and_run(tmp_path)
    opened = reopen(proj)
    run_some(proj, opened, "confirm-1")
    data = hunt_file(proj)
    assert "later_commits" not in data, data.get("later_commits")
    assert data["commit"] == made
    assert "confirm" in data["stages"]


# ---------------------------------------------------------------------------
# BK19.14
# ---------------------------------------------------------------------------


def test_bk19_14_opened_again_on_another_commit_adds_one_entry_at_its_first_run(tmp_path: Path) -> None:
    repo, proj, made = _made_and_run(tmp_path)
    repo.edit(text="the second commit\n")
    second = repo.commit("second")
    before = hunt_path(proj).read_bytes()
    opened = reopen(proj)
    assert hunt_path(proj).read_bytes() == before, "opening the hunt again wrote hunt.json"

    started = datetime.datetime.now(datetime.UTC)
    run_some(proj, opened, "confirm-1")
    data = hunt_file(proj)
    assert data["commit"] == made
    (entry,) = data["later_commits"]
    assert set(entry) == LATER_KEYS, entry
    assert {key: entry[key] for key in ("sha", "clean", "why_not")} == {"sha": second, "clean": True,
                                                                         "why_not": None}
    when = _entry_at(entry)
    assert abs((when - started).total_seconds()) < 60, (when, started)

    run_some(proj, opened, "confirm-2")
    assert hunt_file(proj)["later_commits"] == [entry]

    again = reopen(proj)
    run_some(proj, again, "confirm-3")
    data = hunt_file(proj)
    assert data["later_commits"] == [entry]
    assert data["commit"] == made


# ---------------------------------------------------------------------------
# BK19.15
# ---------------------------------------------------------------------------


def test_bk19_15_each_difference_adds_one_entry_and_the_last_entry_is_what_is_compared(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, proj, made = _made_and_run(tmp_path)

    repo.edit()
    run_some(proj, reopen(proj), "confirm-1")
    entries = hunt_file(proj)["later_commits"]
    assert [{k: e[k] for k in ("sha", "clean", "why_not")} for e in entries] == [
        {"sha": made["sha"], "clean": False, "why_not": None}]

    with monkeypatch.context() as no_git:
        no_git.setenv("PATH", no_git_path(tmp_path))
        run_some(proj, reopen(proj), "confirm-2")
    entries = hunt_file(proj)["later_commits"]
    assert len(entries) == 2, entries
    assert {k: entries[1][k] for k in ("sha", "clean", "why_not")} == no_commit("git not found")

    repo.edit(text="notes\n")
    assert repo.status() == ["?? break-runs/"], repo.status()
    run_some(proj, reopen(proj), "confirm-3")
    data = hunt_file(proj)
    entries = data["later_commits"]
    assert len(entries) == 3, entries
    assert {k: entries[2][k] for k in ("sha", "clean", "why_not")} == made
    assert all(set(entry) == LATER_KEYS for entry in entries)
    assert data["commit"] == made


# ---------------------------------------------------------------------------
# BK19.16
# ---------------------------------------------------------------------------


def test_bk19_16_a_hunt_from_0_3_3_opens_and_its_first_run_adds_later_commits_and_no_commit(tmp_path: Path) -> None:
    repo, proj, _ = _made_and_run(tmp_path)
    as_0_3_3(proj)
    before = hunt_path(proj).read_bytes()
    opened = reopen(proj)
    assert hunt_path(proj).read_bytes() == before, "opening a hunt from 0.3.3 wrote hunt.json"
    run_some(proj, opened, "confirm-1")
    data = hunt_file(proj)
    assert "commit" not in data, data["commit"]
    (entry,) = data["later_commits"]
    assert set(entry) == LATER_KEYS
    assert {k: entry[k] for k in ("sha", "clean", "why_not")} == {"sha": repo.head(), "clean": True,
                                                                   "why_not": None}
    run_some(proj, reopen(proj), "confirm-2")
    data = hunt_file(proj)
    assert "commit" not in data and data["later_commits"] == [entry]


def test_bk19_16_chosen_reads_a_finding_of_a_hunt_from_0_3_3_as_it_reads_it_with_the_key(tmp_path: Path) -> None:
    from poisson_break.reapply import chosen

    _, proj = desk_repo(tmp_path, case_list=CONFIRMED_CASES, **CONFIRMED_SETTINGS)
    with_a_finding(proj)
    finding = proj.hunt("desk-1") / "findings" / "1.toml"
    folder = proj.hunt("desk-1")

    files = every_file(folder)
    with_the_key = chosen(finding)
    assert every_file(folder) == files, "chosen wrote into the hunt"

    as_0_3_3(proj)
    files = every_file(folder)
    without = chosen(finding)
    assert every_file(folder) == files, "chosen wrote into a hunt from 0.3.3"
    assert without == with_the_key
    assert without.seed is not None


# ---------------------------------------------------------------------------
# BK19.17
# ---------------------------------------------------------------------------


DAMAGED: dict[str, tuple[str, Any]] = {
    "commit a string": ("commit", "abc123"),
    "commit a list": ("commit", ["abc123", True, None]),
    "commit missing clean": ("commit", None),
    "later_commits a string": ("later_commits", "not a list"),
}


@pytest.mark.parametrize("case", list(DAMAGED))
def test_bk19_17_a_damaged_commit_or_later_commits_is_not_refused(tmp_path: Path, case: str) -> None:
    repo, proj, made = _made_and_run(tmp_path)
    key, value = DAMAGED[case]
    data = hunt_file(proj)
    if case == "commit missing clean":
        value = {"sha": made["sha"], "why_not": None}
    data[key] = value
    write_hunt_file(proj, data)

    opened = reopen(proj)
    run_some(proj, opened, "confirm-1")
    after = hunt_file(proj)
    entries = after["later_commits"]
    assert isinstance(entries, list) and len(entries) == 1, entries
    assert set(entries[0]) == LATER_KEYS
    assert {k: entries[0][k] for k in ("sha", "clean", "why_not")} == {"sha": repo.head(), "clean": True,
                                                                        "why_not": None}
    assert after["commit"] == (value if key == "commit" else made)
