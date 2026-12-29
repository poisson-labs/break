"""The rows a hunt's `commands.json` says are stored agree with the store, and show where they do not.

Each command says how many rows the store holds of each run of its own stages, those of runs that were not counted among
them, and the number never goes down. So a row taken away shows, whatever ends after it, until the command makes it
again; and rows that an older Break stored show too, since no entry has them. An older Break leaves the file as it finds
it: here it is this one, with the file put back as it was before the command.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from poisson_prove.store import Store

from tests.commands_support import CODES
from tests.ended_support import BETWEEN, COMMAND, FILE, HUNT, ONE_STORED, Desk, Starts, answer, at, held, said, start

__all__ = ["start"]

ENDED = ("ended", {"hunt": "done", "confirm": "done", "recheck": "done"})
HOUR = ('"hours" = 2', '"hours" = 1e-10')


def lose(made: Desk, run: str, *, whole: bool = False) -> None:
    """A row of this run taken out of the store, or the run itself."""
    folder = made.folder / "store" / run
    if whole:
        shutil.rmtree(folder)
    else:
        sorted((folder / "episodes").glob("part-*"))[0].unlink()


def older(made: Desk, *words: str) -> None:
    """The command as a Break that knows nothing of the file runs it."""
    before = made.file
    made.run(*words)
    if before is None:
        (made.folder / FILE).unlink(missing_ok=True)
    else:
        (made.folder / FILE).write_bytes(before)


# ---------------------------------------------------------------------------
# rows gone
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("whole", [False, True], ids=["a row", "a whole run"])
@pytest.mark.parametrize("run", [f"{HUNT}-search", f"{HUNT}-confirm-1"])
def test_rows_taken_away_show_and_still_do_after_another_command_ends(run: str, whole: bool, start: Starts,
                                                                     tmp_path: Path) -> None:
    made = start("confirmed", tmp_path / "desk")
    assert answer(made.folder)[0] == "ended"
    had = held(made.folder)[run]
    lose(made, run, whole=whole)
    gone = ("rows gone", {run: (had, 0 if whole else had - 1)})
    assert answer(made.folder) == gone
    made.run("recheck", "--yes")
    assert answer(made.folder) == gone


@pytest.mark.parametrize("whole", [False, True], ids=["a row", "a whole run"])
def test_rows_of_a_recheck_taken_away_still_show_after_the_next_recheck(whole: bool, start: Starts,
                                                                       tmp_path: Path) -> None:
    """The entry is the last recheck's, and it keeps what was said of the ones before it: while it runs, so that a cut
    does not forget them, and once it has ended."""
    made = start("rechecked", tmp_path / "desk")
    made.run("recheck", "--yes")
    first, second, third = (f"{HUNT}-recheck-{n}-1" for n in (1, 2, 3))
    assert answer(made.folder) == ENDED and said(made.folder)["recheck"]["rows"] == {first: 9, second: 9}
    lose(made, first, whole=whole)
    gone = ("rows gone", {first: (9, 0 if whole else 8)})
    assert answer(made.folder) == gone
    made.cut("recheck", "--yes", at=at(start.writes("recheck"), ONE_STORED))
    assert held(made.folder)[third] == 1 and answer(made.folder) == ("cut", ["recheck"])
    assert said(made.folder)["recheck"]["rows"] == {first: 9, second: 9}
    made.run("recheck", "--yes")
    assert said(made.folder)["recheck"]["rows"] == {first: 9, second: 9, third: 9}
    assert answer(made.folder) == gone


@pytest.mark.parametrize("command", ["hunt", "confirm", "rate"])
def test_a_row_taken_from_a_stopped_command_shows_until_the_command_makes_it_again(command: str, start: Starts,
                                                                                  tmp_path: Path) -> None:
    """Stopped inside its first arm: the store takes no more rows in a run that is complete."""
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    made.run(*one.words.split(), exit=CODES["interrupted"],
             do=[{"what": "interrupt", "at": start.writes(command).rows[3]}])
    ((run, had),) = said(made.folder)[one.entry]["rows"].items()
    assert had > 1
    lose(made, run)
    gone = ("rows gone", {run: (had, had - 1)})
    assert answer(made.folder) == gone
    made.settings(*HOUR)
    made.run(*one.again.split(), exit=CODES["stopped"])
    assert answer(made.folder) == gone, "stopped again, before the row was made again"
    made.settings(*reversed(HOUR))
    made.run(*one.again.split())
    word, how = answer(made.folder)
    assert (word, how[one.entry]) == ("ended", "done")


@pytest.mark.parametrize("command", ["confirm", "recheck", "rate"])
def test_the_rows_of_runs_that_were_not_counted_are_among_them(command: str, start: Starts, tmp_path: Path) -> None:
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    third = made.runs + 3
    if command == "rate":
        from tests.rate_support import script

        script(made.project, lost=[3])
        made.run(*one.words.split())
    else:
        made.run(*one.words.split(), BREAK_TEST_BROKEN_RUNS=f"{third}-{third}")
    store, rows = Store(made.folder / "store"), said(made.folder)[one.entry]["rows"]
    missed = {run: int(store.read(run)["outcome"].isna().sum()) for run in rows}
    assert sum(missed.values()) == 1, "one run was not counted"
    assert rows.items() <= held(made.folder).items() and answer(made.folder)[0] == "ended"


# ---------------------------------------------------------------------------
# rows an older Break stored
# ---------------------------------------------------------------------------


def test_a_run_an_older_break_stored_shows_and_still_does_after_a_command_of_this_one(start: Starts,
                                                                                    tmp_path: Path) -> None:
    made = start("mixed", tmp_path / "desk")
    assert answer(made.folder)[0] == "ended"
    older(made, "recheck", "--yes")
    shows = ("not recorded", [f"{HUNT}-recheck-1-1"])
    assert answer(made.folder) == shows
    made.run("confirm", "--repeats", "2", "--yes")
    assert answer(made.folder) == shows
    assert set(said(made.folder)) == {"hunt", "confirm"}


def test_more_rows_in_a_run_that_is_named_show_until_its_own_command_ends(start: Starts, tmp_path: Path) -> None:
    """A stopped confirm that an older Break finished. The rows said are the first part's, and the store has more."""
    one = COMMAND["confirm"]
    made = start(one.start, tmp_path / "desk")
    made.run(*one.words.split(), exit=CODES["interrupted"],
             do=[{"what": "interrupt", "at": start.writes("confirm").rows[3]}])
    assert answer(made.folder)[0] == "ended"
    older(made, "confirm", "--yes")
    first = f"{HUNT}-confirm-control"
    word, runs = answer(made.folder)
    assert word == "not recorded" and first in runs
    made.run("recheck", "--yes")
    assert answer(made.folder) == (word, runs)
    made.run("confirm", "--yes")
    assert answer(made.folder) == ENDED


def test_a_confirm_cut_under_an_older_break_and_finished_by_this_one_is_done(start: Starts, tmp_path: Path) -> None:
    made = start("hunted", tmp_path / "desk")
    before = made.file
    made.cut("confirm", "--yes", at=at(start.writes("confirm"), BETWEEN))
    assert before is not None
    (made.folder / FILE).write_bytes(before)
    assert answer(made.folder)[0] == "not recorded"
    made.run("confirm", "--yes")
    assert answer(made.folder) == ("ended", {"hunt": "done", "confirm": "done"})
