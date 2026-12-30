"""A recheck that has not ended is not left for a new one, though it was cut before a finding's first side.

A confirm that is cut after it wrote its findings and before their reference arms leaves them to be made later. So where a
`recheck --old` was begun meanwhile, and cut between two findings, the second has a reference that is younger than the
recheck and no side of its own to show for it. It is the recheck's own all the same: the finding was there when it began.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.commands_support import CODES, cases, refused_once
from tests.ended_support import HUNT, OLD, Desk, after, answer, desk, held, said

RECHECK_OLD = ("recheck", "--old", OLD, "--yes")
ALL_DONE = ("ended", {"hunt": "done", "confirm": "done", "recheck": "done"})
SIZE = 9  # the runs of an arm: three cases, three times each
FIRST = {f"{HUNT}-recheck-1-1-old", f"{HUNT}-recheck-1-1"}
BOTH = FIRST | {f"{HUNT}-recheck-1-2-old", f"{HUNT}-recheck-1-2"}


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> Desk:
    """A hunt with two candidates, both to be confirmed."""
    return after(desk(tmp_path_factory.mktemp("two") / "desk", cases(3, weak_to=["error", "timeout"])), "hunt")


def confirm_cut(two: Desk, into: Path, at: str) -> Desk:
    """The confirm of the two cut before the first write of this file or folder."""
    writes = two.copy(into / "whole").run("confirm", "--yes").writes
    made = two.copy(into / "desk")
    made.cut("confirm", "--yes", at=writes.of(at)[0])
    return made


def recheck_arms(made: Desk) -> set[str]:
    return {run for run in held(made.folder) if "-recheck-" in run}


@pytest.mark.parametrize(("how", "word"), [("kill", "cut"), ("interrupt", "ended")], ids=["killed", "Ctrl-C"])
def test_a_recheck_cut_between_two_findings_is_finished_though_the_second_has_a_late_reference(
        how: str, word: str, two: Desk, tmp_path: Path) -> None:
    made = confirm_cut(two, tmp_path, f"{HUNT}-reference-1")
    between = made.copy(tmp_path / "sides").run(*RECHECK_OLD).writes.arms[2]
    assert made.did(*RECHECK_OLD, do=[{"what": how, "at": between}]).exit != 0
    assert {run: held(made.folder)[run] for run in recheck_arms(made) if held(made.folder)[run]} == dict.fromkeys(FIRST, SIZE)
    made.run("confirm", "--yes")
    assert answer(made.folder)[0] == word and said(made.folder)["recheck"]["how"] != "done"

    left = made.files()
    line = refused_once(made.did("recheck", "--yes"), CODES["refused"])
    assert "recheck 1" in line and "old agent" in line and made.files() == left

    runs = made.runs
    made.run(*RECHECK_OLD)
    assert made.runs == runs + 2 * SIZE, "what it had is kept"
    assert answer(made.folder) == ALL_DONE and said(made.folder)["recheck"]["rows"] == dict.fromkeys(BOTH, SIZE)


def test_a_finished_recheck_stays_finished_when_a_confirm_adds_a_finding(two: Desk, tmp_path: Path) -> None:
    """The finding's own confirm arm is older than the recheck, and the finding was not there when it began."""
    made = confirm_cut(two, tmp_path, "2.toml")
    made.run(*RECHECK_OLD)
    assert recheck_arms(made) == FIRST
    made.run("confirm", "--yes")
    made.run("recheck", "--yes")
    assert recheck_arms(made) == FIRST | {f"{HUNT}-recheck-2-1", f"{HUNT}-recheck-2-2"}
    assert answer(made.folder) == ALL_DONE


def test_a_recheck_no_file_speaks_of_is_left_as_it_was(two: Desk, tmp_path: Path) -> None:
    """Made by an older Break: nothing says that it did not end, so the next is a new one, as it always was."""
    made = confirm_cut(two, tmp_path, "2.toml")
    made.run(*RECHECK_OLD)
    path = made.folder / "commands.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["commands"]["recheck"]
    path.write_text(json.dumps(data), encoding="utf-8")
    made.run("confirm", "--yes")
    made.run("recheck", "--yes")
    assert f"{HUNT}-recheck-2-1" in held(made.folder)
