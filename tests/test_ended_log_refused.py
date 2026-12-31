"""A log of proposals that cannot be written is a refusal, and leaves what the hunt's file says as it was.

`hunt` says that it began before it changes its log, and a command that began and could not go on ends as `failed`. So a
log it may not write is found out before that: a hunt that was cut still reads as cut.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.commands_support import CODES, cases, errors
from tests.ended_support import HUNT, Desk, answer, desk, said

LOG = "proposals.jsonl"
AGAIN = ("hunt", "--hunt", HUNT, "--yes")
as_a_user = pytest.mark.skipif(os.geteuid() == 0, reason="root may write any file")


def _wider(made: Desk) -> Desk:
    """A finished hunt with a proposal to add to its log."""
    made.run("hunt", "--yes")
    made.settings('["timeout"]', '["timeout", "error"]')
    return made


def _cut(made: Desk) -> Desk:
    """One cut as its proposal is in the log and none of its runs is made, and the last line half there."""
    _wider(made)
    writes = made.copy(made.project.folder.parent / "whole").run(*AGAIN).writes
    made.cut(*AGAIN, at=writes.of(LOG)[-1] + 1)
    log = made.folder / LOG
    log.write_bytes(log.read_bytes()[:-17])
    return made


HUNTS: dict[str, Callable[[Desk], Desk]] = {"finished, with more to propose": _wider, "cut, with half a line": _cut}


@as_a_user
@pytest.mark.parametrize("hunt", HUNTS)
def test_a_log_that_may_not_be_written_is_refused_and_nothing_is_said(hunt: str, tmp_path: Path) -> None:
    made = HUNTS[hunt](desk(tmp_path / "desk", cases(3), vary={"tools": ["timeout"]}))
    log = made.folder / LOG
    log.chmod(0o444)
    before, runs, said_so = made.files(), made.runs, answer(made.folder)
    for words in (AGAIN, (*AGAIN, "--json")):
        (line,) = errors(made.run(*words, exit=CODES["refused"]))
        assert line == f"error: {LOG} could not be written: Permission denied"
        assert made.files() == before and made.runs == runs and answer(made.folder) == said_so
    log.chmod(0o644)
    made.run(*AGAIN)
    assert answer(made.folder) == ("ended", {"hunt": "done"}) and made.runs > runs


def test_a_log_refused_as_it_is_opened_is_said_in_one_line(tmp_path: Path) -> None:
    """The disk has no room by then: it had said that it began, so it failed, and it is gone on with as it stands."""
    made = _wider(desk(tmp_path / "desk", cases(3), vary={"tools": ["timeout"]}))
    writes = made.copy(tmp_path / "whole").run(*AGAIN).writes
    ran = made.run(*AGAIN, exit=CODES["refused"], do=[{"what": "refuse", "at": writes.of(LOG)[0]}])
    assert errors(ran) == [f"error: {LOG} could not be written: No space left on device"]
    assert said(made.folder)["hunt"]["how"] == "failed"
    made.run(*AGAIN)
    assert answer(made.folder) == ("ended", {"hunt": "done"})
