"""The end of a command where it is awkward to say: runs that could not be counted, and Ctrl-C after the last run.

A confirm stage with all its runs stored, and none of one candidate's counted, stops each time it is asked for. Where its
end was not written the first time, the next time writes it: the command stopped, and was not cut. Ctrl-C while a command
counts its rows stops it as it would anywhere else. And Ctrl-C while a hunt writes its candidates says how many runs are
kept, all of them.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.commands_support import CODES, json_document, nexts
from tests.ended_support import (
    COMMAND, HUNT, RATE, Desk, Starts, answer, held, said, start)

__all__ = ["start"]

STOPPED = ("ended", {"hunt": "done", "confirm": "stopped"})


# ---------------------------------------------------------------------------
# a stage that ended on runs that were not counted
# ---------------------------------------------------------------------------


def not_counted(start: Starts, into: Path, by: str) -> Desk:
    """A confirm whose one candidate's nine runs were not counted, all of them stored, and its end not written."""
    whole = start("hunted", into / "whole")
    broken = {"BREAK_TEST_BROKEN_RUNS": f"{whole.runs + 10}-{whole.runs + 18}"}
    writes = whole.run("confirm", "--yes", exit=CODES["stopped"], **broken).writes
    assert answer(whole.folder) == STOPPED
    made = start("hunted", into / "desk")
    ran = made.did("confirm", "--yes", do=[{"what": by, "at": writes.end}], **broken)
    assert ran.exit == (CODES["stopped"] if by == "refuse" else -9), ran
    assert held(made.folder) == held(whole.folder) and answer(made.folder) == ("cut", ["confirm"])
    return made


@pytest.mark.parametrize("by", ["refuse", "kill"], ids=["the disk refused it", "killed"])
def test_a_stage_that_ended_on_runs_not_counted_is_closed_when_it_is_asked_again(by: str, start: Starts,
                                                                                tmp_path: Path) -> None:
    made = not_counted(start, tmp_path, by)
    runs = made.runs
    made.run("confirm", "--yes", exit=CODES["stopped"])
    assert made.runs == runs and answer(made.folder) == STOPPED
    assert said(made.folder)["confirm"]["rows"] == {f"{HUNT}-confirm-control": 9, f"{HUNT}-confirm-1": 9}
    before = made.file
    made.run("confirm", "--yes", exit=CODES["stopped"])
    assert made.file == before, "it says so once"


@pytest.mark.parametrize("words", ["confirm --dry-run", "confirm --repeats 2 --yes"])
def test_what_only_looks_at_such_a_stage_does_not_close_it(words: str, start: Starts, tmp_path: Path) -> None:
    made = not_counted(start, tmp_path, "kill")
    before = made.files()
    made.run(*words.split(), exit=CODES["stopped"])
    assert made.files() == before and answer(made.folder) == ("cut", ["confirm"])


def test_a_stage_that_ended_so_makes_no_entry_where_there_was_none(start: Starts, tmp_path: Path) -> None:
    made = not_counted(start, tmp_path, "kill")
    (made.folder / "commands.json").unlink()
    made.run("confirm", "--yes", exit=CODES["stopped"])
    assert made.file is None


# ---------------------------------------------------------------------------
# Ctrl-C after the last run
# ---------------------------------------------------------------------------

#: The command, sent Ctrl-C as it begins to count its rows, the first `{times}` times it does.
AS_IT_COUNTS = """
import os, signal, sys, time
from poisson_break import hunt as runs
from poisson_break.cli import main
count, left = runs._Command._held, [None] * {times}
def held(self):
    if left:
        left.pop()
        os.kill(os.getpid(), signal.SIGINT)
        time.sleep(5)
    return count(self)
runs._Command._held = held
sys.exit(main({words!r}, prog="poisson-break"))
"""


def counting(made: Desk, words: str, times: int) -> None:
    ran = made.did(program=AS_IT_COUNTS.format(words=words.split(), times=times))
    assert ran.exit == CODES["interrupted"] and "Traceback" not in ran.err, ran


@pytest.mark.parametrize("command", COMMAND)
def test_ctrl_c_while_the_rows_are_counted_stops_the_command(command: str, start: Starts, tmp_path: Path) -> None:
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    counting(made, one.words, 1)
    word, how = answer(made.folder)
    assert (word, how[one.entry]) == ("ended", "stopped")
    assert held(made.folder) == held(start.untouched(command)[0].folder), "every run was stored by then"
    made.run(*one.again.split())
    word, how = answer(made.folder)
    assert (word, how[one.entry]) == ("ended", "done")


def test_a_second_ctrl_c_leaves_it_cut(start: Starts, tmp_path: Path) -> None:
    """Whoever asks twice is not kept waiting, and the command reads as cut, never as done."""
    made = start("hunted", tmp_path / "desk")
    counting(made, "confirm --yes", 2)
    assert answer(made.folder) == ("cut", ["confirm"])


def test_ctrl_c_as_a_rate_is_counted_keeps_its_result(start: Starts, tmp_path: Path) -> None:
    made = start("rate", tmp_path / "desk")
    counting(made, "rate --yes", 1)
    runs = made.runs
    made.run("rate", "--yes")
    assert made.runs == runs and answer(made.folder) == ("ended", {"rate": "done"}) and made.name == RATE


@pytest.mark.parametrize("document", [False, True], ids=["the screen", "the document"])
def test_ctrl_c_as_a_hunt_writes_its_candidates_says_what_was_kept(document: bool, start: Starts,
                                                                   tmp_path: Path) -> None:
    one = COMMAND["hunt"]
    made = start(one.start, tmp_path / "desk")
    place = start.writes("hunt").of("candidates.json")[0]
    ran = made.run(*one.words.split(), *(["--json"] if document else []), exit=CODES["interrupted"],
                   do=[{"what": "interrupt", "at": place}])
    if document:
        said_so = json_document(ran)
        assert (said_so["schema"], said_so["reason"], said_so["kept"]) == (
            "poisson_break.hunt-result/1", "interrupted", made.runs)
    else:
        assert f"interrupted: kept {made.runs} runs" in ran.out
        assert nexts(ran) == [f"poisson-break hunt --hunt {HUNT}"]
    assert "nothing was kept" not in ran.out + ran.err
