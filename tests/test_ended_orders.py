"""One command that was cut stays cut whatever ends after it, and two that run at once are open until both have ended.

A hunt's file has an entry for each command, so a `recheck` that ends well does not hide a `confirm` that was cut before
it, nor the other way round. Two commands of one kind share an entry: the one that began first and ends first leaves it
to the one that still runs. The processes here are held at a write and let go by the test, so nothing rests on how fast
either is.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.ended_support import (
    BETWEEN, COMMAND, HUNT, ONE_STORED, UNSAID, Desk, Running, Starts, answer, at, held, said, start)

__all__ = ["start"]

AGAIN = "confirm --repeats 2 --yes"
RECHECK = "recheck --yes"
ENDED = ("ended", {"hunt": "done", "confirm": "done", "recheck": "done"})


@pytest.mark.parametrize(("cut", "whole", "entry"), [(AGAIN, RECHECK, "confirm"), (RECHECK, AGAIN, "recheck")],
                         ids=["a confirm cut, then a recheck", "a recheck cut, then a confirm"])
def test_a_command_that_ends_well_does_not_hide_one_cut_before_it(cut: str, whole: str, entry: str, start: Starts,
                                                                  tmp_path: Path) -> None:
    desk = start("mixed", tmp_path / "desk")
    desk.cut(*cut.split(), at=at(start.writes(cut, "mixed"), BETWEEN if cut == AGAIN else ONE_STORED))
    assert answer(desk.folder) == ("cut", [entry])
    desk.run(*whole.split())
    assert answer(desk.folder) == ("cut", [entry])
    assert {name: one["how"] for name, one in said(desk.folder).items()} == {**ENDED[1], entry: None}
    desk.run(*cut.replace(" --repeats 2", "").split())
    assert answer(desk.folder) == ENDED


def test_a_hunt_cut_as_it_ended_stays_cut_after_two_commands_that_end(start: Starts, tmp_path: Path) -> None:
    """Its candidates are written, so `confirm` goes on from them; only the hunt itself says that it ended."""
    desk = start("new", tmp_path / "desk")
    desk.cut("hunt", "--yes", at=start.writes("hunt --yes", "new").end)
    for words in ("confirm", "recheck"):
        desk.run(words, "--yes")
        assert answer(desk.folder) == ("cut", ["hunt"])
    desk.run("hunt", "--hunt", HUNT, "--yes")
    assert answer(desk.folder) == ENDED


def test_both_cut_are_both_named_and_each_ends_by_itself(start: Starts, tmp_path: Path) -> None:
    desk = start("mixed", tmp_path / "desk")
    desk.cut(*AGAIN.split(), at=at(start.writes(AGAIN, "mixed"), BETWEEN))
    desk.cut(*RECHECK.split(), at=at(start.writes(RECHECK, "mixed"), ONE_STORED))
    word, cut = answer(desk.folder)
    assert word == "cut" and sorted(cut) == ["confirm", "recheck"]
    desk.run("recheck", "--yes")
    assert answer(desk.folder) == ("cut", ["confirm"])
    desk.run("confirm", "--yes")
    assert answer(desk.folder) == ENDED


def test_a_cut_hunt_finished_under_narrower_settings_is_done(start: Starts, tmp_path: Path) -> None:
    """It did all that its settings then allowed; what the wider ones would have tried is not owed."""
    desk = start("new", tmp_path / "desk")
    desk.cut("hunt", "--yes", at=start.writes("hunt --yes", "new").rows[8] + 1)
    desk.settings('["error", "timeout"]', '["error"]')
    desk.run("hunt", "--hunt", HUNT, "--yes")
    assert answer(desk.folder) == ("ended", {"hunt": "done"})


# ---------------------------------------------------------------------------
# two at once
# ---------------------------------------------------------------------------


def _held(desk: Desk, words: str, **where: int) -> Running:
    running = desk.start(*words.split(), do=[{"what": "hold", **where}])
    running.until_held()
    return running


@pytest.mark.parametrize(("first", "second", "on"), [
    (RECHECK, RECHECK, "confirmed"), ("confirm --yes", AGAIN, "mixed, hunted")], ids=["recheck", "confirm"])
def test_the_first_of_two_to_end_leaves_the_entry_to_the_one_still_running(first: str, second: str, on: str,
                                                                          start: Starts, tmp_path: Path) -> None:
    """The first has stored its last run and is about to call its arm complete when the second begins, and it ends while
    the second runs."""
    desk = start(on, tmp_path / "desk")
    entry = first.split()[0]
    one = _held(desk, first, at=start.writes(first, on).rest[-2])
    two = _held(desk, second, stored=1)
    assert answer(desk.folder) == ("cut", [entry])
    assert one.let_go().exit == 0
    assert answer(desk.folder) == ("cut", [entry])
    assert two.let_go().exit == 0
    word, how = answer(desk.folder)
    assert (word, how[entry]) == ("ended", "done")
    assert set(said(desk.folder)[entry]["rows"]) == {
        run for run in held(desk.folder) if run.split("-")[2] in (entry, "reference" if entry == "confirm" else entry)}


@pytest.mark.parametrize(("runs", "ends", "entry"), [(AGAIN, RECHECK, "confirm"), (RECHECK, AGAIN, "recheck")],
                         ids=["a recheck inside a confirm", "a confirm inside a recheck"])
def test_one_of_two_different_commands_ends_while_the_other_runs(runs: str, ends: str, entry: str, start: Starts,
                                                                 tmp_path: Path) -> None:
    desk = start("mixed", tmp_path / "desk")
    running = _held(desk, runs, stored=1)
    desk.run(*ends.split())
    assert answer(desk.folder) == ("cut", [entry])
    assert running.let_go().exit == 0
    assert answer(desk.folder) == ENDED


def test_a_command_that_is_over_reads_as_one_that_runs_until_it_says_so(start: Starts, tmp_path: Path) -> None:
    """The file cannot tell a command that still runs from one that was cut."""
    one = COMMAND["confirm"]
    desk = start(one.start, tmp_path / "desk")
    running = _held(desk, one.words, at=at(start.writes("confirm"), UNSAID))
    assert answer(desk.folder) == ("cut", ["confirm"])
    assert running.let_go().exit == 0
    assert answer(desk.folder) == ("ended", {"hunt": "done", "confirm": "done"})
