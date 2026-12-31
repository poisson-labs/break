"""A hunt says that it began before it changes its log of proposals, and reading the log changes nothing.

A proposal goes into `proposals.jsonl` before its runs are made, so a finished hunt opened again with more to try and cut
right there has work left that no row shows. The same holds for a half line, which a kill leaves and the next opening takes
off. A finished hunt with nothing new to try only reads its log.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.commands_support import CODES, cases
from tests.ended_support import FILE, HUNT, Desk, answer, desk, said, start

__all__ = ["start"]

LOG = "proposals.jsonl"
AGAIN = ("hunt", "--hunt", HUNT, "--yes")
#: A line as a kill leaves it.
HALF = '{"strategy": "screen", "cond'


@pytest.fixture
def finished(tmp_path: Path) -> Desk:
    """A hunt that found nothing, with one fault to try."""
    made = desk(tmp_path / "desk", cases(3), vary={"tools": ["timeout"]})
    made.run("hunt", "--yes")
    assert answer(made.folder) == ("ended", {"hunt": "done"})
    return made


def wider(made: Desk) -> None:
    made.settings('["timeout"]', '["timeout", "error"]')


def log(made: Desk) -> Path:
    return made.folder / LOG


def test_a_hunt_cut_once_its_proposal_is_written_reads_as_cut(finished: Desk, tmp_path: Path) -> None:
    wider(finished)
    writes = finished.copy(tmp_path / "whole").run(*AGAIN).writes
    before = log(finished).read_bytes()
    finished.cut(*AGAIN, at=writes.of(LOG)[-1] + 1)
    assert log(finished).read_bytes() != before, "the proposal is in the log, and none of its runs is made"
    assert answer(finished.folder) == ("cut", ["hunt"])
    finished.run(*AGAIN)
    assert answer(finished.folder) == ("ended", {"hunt": "done"})


def test_a_hunt_says_it_began_before_it_changes_its_log(finished: Desk, tmp_path: Path) -> None:
    wider(finished)
    writes = finished.copy(tmp_path / "whole").run(*AGAIN).writes
    before = log(finished).read_bytes()
    finished.cut(*AGAIN, at=writes.of(LOG)[0])
    assert log(finished).read_bytes() == before and answer(finished.folder) == ("cut", ["hunt"])


def test_a_hunt_says_it_began_before_it_takes_a_half_line_off(finished: Desk, tmp_path: Path) -> None:
    whole = log(finished).read_text(encoding="utf-8")
    log(finished).write_text(whole + HALF, encoding="utf-8")
    writes = finished.copy(tmp_path / "whole").run(*AGAIN).writes
    finished.cut(*AGAIN, at=writes.of(LOG)[0])
    assert log(finished).read_text(encoding="utf-8") == whole + HALF
    assert answer(finished.folder) == ("cut", ["hunt"])
    finished.run(*AGAIN)
    assert log(finished).read_text(encoding="utf-8") == whole
    assert answer(finished.folder) == ("ended", {"hunt": "done"})


@pytest.mark.parametrize("there", [True, False], ids=["the file there", "no file"])
def test_a_finished_hunt_that_reads_its_log_writes_nothing(there: bool, finished: Desk) -> None:
    if not there:
        (finished.folder / FILE).unlink()
    before = finished.files()
    log(finished).chmod(0o444)
    assert finished.run(*AGAIN).writes.made == ()
    assert finished.files() == before


def test_a_proposal_is_not_written_where_the_beginning_cannot_be(finished: Desk, tmp_path: Path) -> None:
    wider(finished)
    writes = finished.copy(tmp_path / "whole").run(*AGAIN).writes
    before, runs = finished.files(), finished.runs
    ran = finished.run(*AGAIN, exit=CODES["refused"], do=[{"what": "refuse", "at": writes.of(FILE)[0]}])
    assert FILE in ran.err and finished.files() == before and finished.runs == runs
    assert said(finished.folder)["hunt"]["how"] == "done"
