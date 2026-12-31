"""A command that was cut reads as cut, wherever it was cut.

`hunt`, `confirm`, `recheck`, `recheck --old` and `rate` are each killed at six of their writes: before the first run,
right after it is stored, between two arms, before the last write, with all written and nothing said, and as it is said.
At each, another tool that reads the folder hears `cut`: not `ended`, and not `not recorded` either, which is what a
command that says too late that it began would leave. Left to run, each reads `ended`, and so does each that was cut and
is run again. The old agent's side of `recheck --old` is part of the recheck, and a hunt whose candidates are not
written, or a rate whose result is not, has not ended.
"""

from __future__ import annotations

import datetime
from pathlib import Path

import pytest

from tests.commands_support import CODES, cases, refused_once
from tests.ended_support import (
    BETWEEN, COMMAND, CUTS, FILE, FIRST_RUN, HUNT, OLD, ONE_STORED, Starts, answer, at, desk, held, said, start)

__all__ = ["start"]


@pytest.mark.parametrize("cut", CUTS)
@pytest.mark.parametrize("command", COMMAND)
def test_a_command_killed_part_way_reads_as_cut(command: str, cut: str, start: Starts, tmp_path: Path) -> None:
    one = COMMAND[command]
    desk = start(one.start, tmp_path / "desk")
    before = [] if desk.file is None else [name for name in said(desk.folder) if name != one.entry]
    desk.cut(*one.words.split(), at=at(start.writes(command), cut))
    assert answer(desk.folder) == ("cut", [one.entry])
    entries = said(desk.folder)
    assert set(entries) == {*before, one.entry}
    assert all(entries[name]["how"] == "done" for name in before)


@pytest.mark.parametrize("command", COMMAND)
def test_a_command_left_to_run_reads_as_ended_with_every_row_it_stored(command: str, start: Starts) -> None:
    desk, ran = start.untouched(command)
    assert ran.exit == 0, ran
    word, how = answer(desk.folder)
    assert word == "ended" and set(how.values()) == {"done"} and COMMAND[command].entry in how
    rows = {run: count for one in said(desk.folder).values() for run, count in one["rows"].items()}
    assert rows == held(desk.folder)


@pytest.mark.parametrize("command", COMMAND)
def test_a_command_cut_and_run_again_reads_as_ended(command: str, start: Starts, tmp_path: Path) -> None:
    one = COMMAND[command]
    desk = start(one.start, tmp_path / "desk")
    whole, _ = start.untouched(command)
    desk.cut(*one.words.split(), at=at(start.writes(command), BETWEEN))
    desk.run(*one.again.split())
    assert answer(desk.folder) == answer(whole.folder)
    assert held(desk.folder) == held(whole.folder)
    assert said(desk.folder)[one.entry]["rows"] == said(whole.folder)[one.entry]["rows"]


@pytest.mark.parametrize(("command", "last"), [("hunt", "candidates.json"), ("rate", "rate.json")])
def test_the_last_run_is_not_the_end(command: str, last: str, start: Starts, tmp_path: Path) -> None:
    """Killed with every run stored, and what they came to not yet in its file."""
    one, writes = COMMAND[command], start.writes(command)
    places = [write for write in writes.of(last) if write > writes.rows[-1]]
    assert places
    for n, place in enumerate(places):
        desk = start(one.start, tmp_path / str(n))
        desk.cut(*one.words.split(), at=place)
        assert held(desk.folder) == held(start.untouched(command)[0].folder)
        assert answer(desk.folder) == ("cut", [one.entry])


def test_a_recheck_cut_on_the_old_agent_s_side_is_cut_until_the_old_agent_is_given_again(
        start: Starts, tmp_path: Path) -> None:
    one, writes = COMMAND["recheck --old"], start.writes("recheck --old")
    desk = start(one.start, tmp_path / "desk")
    before = held(desk.folder)
    desk.cut(*one.words.split(), at=writes.rows[2] + 1)
    (side,) = set(held(desk.folder)) - set(before)
    assert side.endswith("-old") and held(desk.folder)[side] == 3, "the old side runs first"
    assert answer(desk.folder) == ("cut", ["recheck"])

    left = desk.file
    refused_once(desk.did("recheck", "--yes"), 1)
    assert desk.file == left and answer(desk.folder) == ("cut", ["recheck"])

    desk.run("recheck", "--old", OLD, "--yes")
    assert answer(desk.folder) == ("ended", {"hunt": "done", "confirm": "done", "recheck": "done"})


# ---------------------------------------------------------------------------
# a command that has an end behind it
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("where", ["between two arms", "in its last arm"])
@pytest.mark.parametrize("command", COMMAND)
def test_a_stopped_command_taken_up_again_and_killed_reads_as_cut(command: str, where: str, start: Starts,
                                                                  tmp_path: Path) -> None:
    """How it ended before is not how it stands now, whichever of its stages it goes on with."""
    one, writes = COMMAND[command], start.writes(command)
    place = at(writes, BETWEEN) if where == "between two arms" else writes.rows[-3]
    made = start(one.start, tmp_path / "desk")
    made.run(*one.words.split(), exit=CODES["interrupted"],
             do=[{"what": "interrupt", "at": place}])
    assert said(made.folder)[one.entry]["how"] == "stopped"
    made.cut(*one.again.split(), stored=1)
    assert answer(made.folder) == ("cut", [one.entry])


@pytest.mark.parametrize(("start_of", "words", "entry"), [
    ("hunted", "confirm --yes", "confirm"), ("mixed", "confirm --repeats 2 --yes", "confirm"),
    ("confirmed", "recheck --yes", "recheck"), ("confirmed", f"recheck --old {OLD} --yes", "recheck")],
                         ids=["confirm", "confirm --repeats", "recheck", "recheck --old"])
def test_a_command_says_it_began_before_it_writes_anything_else(start_of: str, words: str, entry: str, start: Starts,
                                                                tmp_path: Path) -> None:
    made = start(start_of, tmp_path / "desk")
    before = made.files()
    made.cut(*words.split(), at=start.writes(words, start_of).rest[0])
    assert answer(made.folder) == ("cut", [entry])
    own = f"{HUNT}/{FILE}"
    after = made.files()
    assert {name for name in {*before, *after} if before.get(name) != after.get(name)} == {own}, "and nothing else is"


@pytest.mark.parametrize("cut", [FIRST_RUN, ONE_STORED])
def test_a_confirm_that_asks_again_and_is_killed_reads_as_cut(cut: str, start: Starts, tmp_path: Path) -> None:
    """The stage before it is done, and the new one is in `confirm.json` before its first run."""
    words = "confirm --repeats 2 --yes"
    made = start("mixed", tmp_path / "desk")
    assert answer(made.folder)[0] == "ended"
    before = (made.folder / "confirm.json").read_bytes()
    made.cut(*words.split(), at=at(start.writes(words, "mixed"), cut))
    assert (made.folder / "confirm.json").read_bytes() != before
    assert answer(made.folder) == ("cut", ["confirm"])


def test_a_finished_hunt_given_more_runs_and_killed_reads_as_cut(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3), search={"runs": 10})
    made.run("hunt", "--yes")
    assert answer(made.folder) == ("ended", {"hunt": "done"})
    made.settings('"runs" = 10', '"runs" = 60')
    made.cut("hunt", "--hunt", HUNT, "--yes", stored=1)
    assert answer(made.folder) == ("cut", ["hunt"])


def test_the_times_are_those_of_the_last_command_of_its_kind(start: Starts, tmp_path: Path) -> None:
    """Each command is after the one before it, and one taken up again began when it was taken up."""
    made = start("confirmed", tmp_path / "desk")

    def times(name: str) -> list[datetime.datetime]:
        one = said(made.folder)[name]
        return [datetime.datetime.fromisoformat(one[key]) for key in ("began", "ended") if one[key] is not None]

    now = datetime.datetime.now(datetime.UTC)
    order = [*times("hunt"), *times("confirm"), now]
    assert len(order) == 5 and order == sorted(order)
    made.cut("recheck", "--yes", at=at(start.writes("recheck"), ONE_STORED))
    (first,) = times("recheck")
    made.run("recheck", "--yes")
    order = [now, first, *times("recheck"), datetime.datetime.now(datetime.UTC)]
    assert len(order) == 5 and order == sorted(order) and order[1] != order[2]
