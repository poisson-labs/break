"""`commands.json` where a command is taken up again with little or nothing left to do, and where two write it at once.

A command says that it began before whatever it writes first, also where that is no run: the candidates, a finding or a
rate's result that a stop left unwritten. What only looks at a stage, or finds nothing to recheck, is not the end of one
that was cut. An entry that is not whole is taken for none. And a command that ends reads the file again after it has
counted its rows, so that what another wrote meanwhile stays.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES
from tests.ended_support import (
    BETWEEN, COMMAND, FILE, HUNT, SCHEMA, Starts, answer, at, held, said, start)
from tests.test_ended_from_python import OPEN, PASS

__all__ = ["start"]

#: What each command writes once its last run is stored, and what a stop there leaves to be written.
LEFT = {"hunt": "candidates.json", "confirm": "findings", "rate": "rate.json"}


@pytest.mark.parametrize("command", LEFT)
def test_a_command_with_no_run_left_says_it_began_before_it_writes(command: str, start: Starts,
                                                                   tmp_path: Path) -> None:
    """Stopped as it was about to write what its runs came to, taken up again and killed there: cut, not stopped."""
    one, writes = COMMAND[command], start.writes(command)
    left = [n for n in writes.of(LEFT[command]) if n > writes.rows[0]][0]
    made = start(one.start, tmp_path / "desk")
    made.run(*one.words.split(), exit=CODES["interrupted"], do=[{"what": "interrupt", "at": left}])
    assert said(made.folder)[one.entry]["how"] == "stopped"
    again = made.copy(tmp_path / "whole").run(*one.again.split()).writes
    assert again.rest[0] == again.of(LEFT[command])[0], "that is the first thing it writes"
    made.cut(*one.again.split(), at=again.rest[0])
    assert answer(made.folder) == ("cut", [one.entry])
    made.run(*one.again.split())
    word, how = answer(made.folder)
    assert (word, how[one.entry]) == ("ended", "done")


@pytest.mark.parametrize("command", ["hunt", "rate"])
def test_what_an_older_break_left_to_write_is_recorded_whole(command: str, start: Starts, tmp_path: Path) -> None:
    """Cut under a Break without the file once every run was stored: this one writes what they came to, and says so."""
    one, writes = COMMAND[command], start.writes(command)
    made = start(one.start, tmp_path / "desk")
    made.cut(*one.words.split(), at=[n for n in writes.of(LEFT[command]) if n > writes.rows[-1]][0])
    (made.folder / FILE).unlink()
    runs = made.runs
    made.run(*one.again.split())
    assert made.runs == runs and answer(made.folder) == ("ended", {one.entry: "done"})


@pytest.mark.parametrize(("on", "words", "code"), [
    ("mixed, hunted", "confirm --repeats 2 --dry-run", 0), ("hunted", "confirm --repeats 2 --yes", CODES["refused"])],
                         ids=["a dry run", "refused, with nothing too small to tell"])
def test_asking_again_about_a_stage_does_not_close_it(on: str, words: str, code: int, start: Starts,
                                                      tmp_path: Path) -> None:
    """The stage's answer is read first, and that is no end of the command that was cut."""
    made = start(on, tmp_path / "desk")
    made.cut("confirm", "--yes", at=start.writes("confirm --yes", on).end)
    before = made.files()
    made.run(*words.split(), exit=code)
    assert made.files() == before and answer(made.folder) == ("cut", ["confirm"])


def test_a_recheck_with_no_finding_does_not_close_one_that_was_cut(start: Starts, tmp_path: Path) -> None:
    made = start("confirmed", tmp_path / "desk")
    made.cut("recheck", "--yes", at=at(start.writes("recheck"), BETWEEN))
    shutil.rmtree(made.folder / "findings")
    before = made.file
    made.python(PASS + OPEN + "assert confirm.recheck(h) == []\n")
    assert made.file == before and answer(made.folder) == ("cut", ["recheck"])


#: An entry of a command this version has, in no shape it writes.
BROKEN: dict[str, dict[str, Any]] = {
    "keys missing": {"rows": {}},
    "rows that are no numbers": {"began": "", "ended": None, "how": None, "rows": {f"{HUNT}-confirm-1": "many"}},
    "no rows": {"began": "", "ended": None, "how": None, "rows": None},
}


@pytest.mark.parametrize("what", BROKEN)
@pytest.mark.parametrize("entry", ["confirm", "recheck"], ids=["its own", "another's"])
def test_an_entry_that_is_not_whole_is_taken_for_no_file(entry: str, what: str, start: Starts, tmp_path: Path) -> None:
    made = start("hunted", tmp_path / "desk")
    (made.folder / FILE).write_text(json.dumps({"schema": SCHEMA, "commands": {entry: BROKEN[what]}}), encoding="utf-8")
    assert "Traceback" not in made.run("confirm", "--yes").err
    assert set(said(made.folder)) == {"confirm"} and said(made.folder)["confirm"]["how"] == "done"


def test_a_recheck_a_program_runs_inside_a_confirm_has_its_own_entry(start: Starts, tmp_path: Path) -> None:
    made = start("mixed", tmp_path / "desk")
    made.python("def tell(done, total):\n    if done == 1:\n        confirm.recheck(h)\n" + OPEN
                + "confirm.confirm(h, repeats=2, on_progress=tell)\n")
    assert answer(made.folder) == ("ended", {"hunt": "done", "confirm": "done", "recheck": "done"})
    assert {run for one in said(made.folder).values() for run in one["rows"]} == set(held(made.folder))


def test_the_runs_of_another_hunt_in_the_store_are_not_counted(start: Starts, tmp_path: Path) -> None:
    """A program may keep more in a store than one hunt's runs, and a run is the hunt's by its whole name."""
    made, other = start("hunted", tmp_path / "desk"), "desk-2-confirm-1"
    assert len(other) == len(f"{HUNT}-confirm-1")
    store = made.folder / "store"
    shutil.copytree(store / f"{HUNT}-control", store / other)
    made.run("confirm", "--yes")
    assert other in held(made.folder) and other not in said(made.folder)["confirm"]["rows"]
    assert said(made.folder)["confirm"]["rows"], "its own runs are"


# ---------------------------------------------------------------------------
# another command that writes while this one counts
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("other", ["recheck", "confirm"], ids=["another command", "the same command"])
def test_what_another_command_wrote_while_the_rows_were_counted_stays(other: str, tmp_path: Path,
                                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    """A large store takes a while to count, and a command can begin in that time."""
    from poisson_break.hunt import _Command

    folder = tmp_path / HUNT
    folder.mkdir()
    ending, beginning = (_Command(folder, HUNT, name) for name in ("confirm", other))
    beginning.began = "2030-01-01T00:00:00+00:00"
    ending.begin()

    def counted() -> dict[str, int]:
        beginning.begin()
        return {f"{HUNT}-confirm-1": 3}

    monkeypatch.setattr(ending, "_held", counted)
    ending.end("done")
    entries = said(folder)
    assert entries[other]["ended"] is None and entries[other]["began"] == beginning.began
    assert other == "confirm" or entries["confirm"]["how"] == "done"
