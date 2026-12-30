"""The end of a command where it cannot be written: the entry stays as it was, and a later run puts it right.

What a command may say of rows it did not store itself rests on `hunt.json`. Where that cannot be read as the command ends,
nothing is known of them, so nothing is said: an entry that is open stays open, and one that had stopped keeps its rows.
And Ctrl-C while the rows are counted is Ctrl-C, also where what it tries to write then is refused.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.commands_support import CODES
from tests.ended_support import COMMAND, Desk, Starts, answer, held, said, start
from tests.test_ended_last_words import AS_IT_COUNTS

__all__ = ["start"]

as_a_user = pytest.mark.skipif(os.geteuid() == 0, reason="root may read any file")
#: The command, with `hunt.json` not to be read while it asks whose the rows it counted are.
UNREAD = """
import sys
from poisson_break import hunt as runs
from poisson_break.cli import main
begun = runs._Command._begun
def unread(self, held):
    (self.folder / "hunt.json").chmod(0)
    try:
        return begun(self, held)
    finally:
        (self.folder / "hunt.json").chmod(0o644)
runs._Command._begun = unread
sys.exit(main({words!r}, prog="poisson-break"))
"""
#: The command, sent Ctrl-C as it begins to count its rows, on a disk that is full by the time it tries again.
FULL = AS_IT_COUNTS.replace("    if left:", "    if not left:\n        raise OSError(28, 'No space left on device')\n    if left:")


def unread(made: Desk, words: str) -> None:
    ran = made.did(program=UNREAD.format(words=words.split()))
    assert ran.exit == 0 and "Traceback" not in ran.err, ran


@as_a_user
@pytest.mark.parametrize("command", COMMAND)
def test_an_open_entry_stays_open_where_the_hunt_s_file_cannot_be_read(command: str, start: Starts, tmp_path: Path) -> None:
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    unread(made, one.words)
    assert answer(made.folder) == ("cut", [one.entry])
    made.run(*one.again.split())
    word, how = answer(made.folder)
    assert (word, how[one.entry]) == ("ended", "done")


@as_a_user
@pytest.mark.parametrize("command", ["hunt", "confirm", "rate"])
def test_a_stopped_entry_keeps_its_rows_where_the_hunt_s_file_cannot_be_read(command: str, start: Starts,
                                                                            tmp_path: Path) -> None:
    """Every run was stored, and the command stopped by Ctrl-C as it counted them: the next has only its end to write."""
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    assert made.did(program=AS_IT_COUNTS.format(words=one.words.split(), times=1)).exit == CODES["interrupted"]
    before = made.file
    rows = said(made.folder)[one.entry]["rows"]
    assert said(made.folder)[one.entry]["how"] == "stopped" and rows and rows.items() <= held(made.folder).items()
    unread(made, one.again)
    assert made.file == before
    made.run(*one.again.split())
    word, how = answer(made.folder)
    assert (word, how[one.entry]) == ("ended", "done")


@pytest.mark.parametrize("command", COMMAND)
def test_ctrl_c_is_not_lost_where_its_end_cannot_be_written(command: str, start: Starts, tmp_path: Path) -> None:
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    ran = made.did(program=FULL.format(words=one.words.split(), times=1))
    assert ran.exit == CODES["interrupted"] and "Traceback" not in ran.err, ran
    assert answer(made.folder) == ("cut", [one.entry])
    made.run(*one.again.split())
    assert answer(made.folder)[0] == "ended"
