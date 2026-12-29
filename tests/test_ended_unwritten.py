"""A command that writes nothing leaves a hunt's `commands.json` as it is, and one that finds nothing left to do closes
its own entry.

A refusal, a dry run, a "no" at `start?`, a finished hunt, stage or rate asked for again, `recheck --fixed` and `replay`:
the file is byte for byte as it was, and where there was none there is none. So a refusal never makes a finished hunt
look cut. One thing is written with no run made: a command cut or stopped with all its runs stored, run again, says that
it is done, and one that stops at a limit before its first run says that it stopped.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.commands_dialogue import converse, scripted
from tests.commands_support import CODES, refused_once
from tests.ended_support import (
    BETWEEN, COMMAND, FILE, HUNT, LAST_WRITE, UNSAID, Desk, Starts, answer, at, held, said, start)

__all__ = ["start"]

HOUR = ('"hours" = 2', '"hours" = 1e-10')


def other_cases(made: Desk) -> None:
    path = made.project.folder / "cases.jsonl"
    path.write_text("".join(path.read_text(encoding="utf-8").splitlines(True)[1:]), encoding="utf-8")


def another_tool_list(made: Desk) -> None:
    """A control asked for with other repeats than it was made with."""
    made.settings('"control_repeats" = 2', '"control_repeats" = 3')


def as_it_is(made: Desk) -> None:
    pass


#: What writes nothing: the start, what is changed first, the command, and its exit code.
WRITES_NOTHING: dict[str, tuple[str, Callable[[Desk], None], str, int]] = {
    "confirm, a dry run": ("hunted", as_it_is, "confirm --dry-run", 0),
    "recheck, a dry run": ("confirmed", as_it_is, "recheck --dry-run", 0),
    "hunt --hunt, a dry run": ("hunted", as_it_is, f"hunt --hunt {HUNT} --dry-run", 0),
    "confirm, nobody to say yes": ("hunted", as_it_is, "confirm", 1),
    "recheck, nobody to say yes": ("confirmed", as_it_is, "recheck", 1),
    "hunt, finished": ("hunted", as_it_is, f"hunt --hunt {HUNT} --yes", 0),
    "confirm, finished": ("confirmed", as_it_is, "confirm --yes", 0),
    "rate, finished": ("rated", as_it_is, "rate --yes", 0),
    "confirm --repeats, nothing too small to tell": ("confirmed", as_it_is, "confirm --repeats 5 --yes", 1),
    "confirm --repeats, no stage yet": ("hunted", as_it_is, "confirm --repeats 5 --yes", 1),
    "recheck, no finding": ("hunted", as_it_is, "recheck --yes", 1),
    "hunt, other cases": ("hunted", other_cases, f"hunt --hunt {HUNT} --yes", 1),
    "confirm, other cases": ("hunted", other_cases, "confirm --yes", 1),
    "recheck, other cases": ("confirmed", other_cases, "recheck --yes", 1),
    "hunt, another control": ("hunted", another_tool_list, f"hunt --hunt {HUNT} --yes", 1),
}


@pytest.mark.parametrize("there", [True, False], ids=["the file there", "no file"])
@pytest.mark.parametrize("what", WRITES_NOTHING)
def test_a_command_that_writes_nothing_leaves_the_file(what: str, there: bool, start: Starts, tmp_path: Path) -> None:
    on, change, words, code = WRITES_NOTHING[what]
    made = start(on, tmp_path / "desk")
    assert answer(made.folder)[0] == "ended", "what it starts from is recorded"
    if not there:
        (made.folder / FILE).unlink()
    change(made)
    before, runs = made.files(), made.runs
    made.run(*words.split(), exit=code)
    assert made.files() == before and made.runs == runs


def test_no_at_the_question_leaves_the_file(start: Starts, tmp_path: Path) -> None:
    made = start("hunted", tmp_path / "desk")
    assert answer(made.folder) == ("ended", {"hunt": "done"})
    before = made.files()
    ran, asked = converse(made.project, ["confirm"], scripted(["n"]))
    assert ran.exit == 0 and [one.question for one in asked] == ["start?"], ran
    assert made.files() == before


def test_the_check_for_ci_and_a_replay_leave_the_file(start: Starts, tmp_path: Path) -> None:
    """`recheck --fixed`, whole and killed in its runs; its runs are in the folder `fixed/`, and no part of the hunt."""
    made = start("confirmed", tmp_path / "desk")
    assert answer(made.folder) == ("ended", {"hunt": "done", "confirm": "done"})
    before, words = made.file, ("recheck", "--fixed", "--yes")
    whole = made.run(*words, exit=CODES["check"])
    assert (made.folder / "fixed").is_dir() and len(whole.writes.rows) >= 2
    assert made.file == before
    assert list(made.folder.rglob(FILE)) == [made.folder / FILE], "the check has no file of its own"
    made.cut(*words, at=whole.writes.rows[1])
    assert made.file == before
    made.run("replay", "1")
    assert made.file == before
    assert answer(made.folder) == ("ended", {"hunt": "done", "confirm": "done"})

    (made.folder / FILE).unlink()
    made.run(*words, exit=CODES["check"])
    made.run("replay", "1")
    assert made.file is None


def test_the_check_for_ci_does_not_close_a_recheck_that_was_cut(start: Starts, tmp_path: Path) -> None:
    made = start("confirmed", tmp_path / "desk")
    made.cut("recheck", "--yes", at=at(start.writes("recheck"), BETWEEN))
    before = made.file
    made.run("recheck", "--fixed", "--yes", exit=CODES["check"])
    assert made.file == before and answer(made.folder) == ("cut", ["recheck"])


# ---------------------------------------------------------------------------
# with no run left to make
# ---------------------------------------------------------------------------

NO_RUN_LEFT = ("hunt", "confirm", "rate")  # a recheck with no run left has ended, and the next one is new


@pytest.mark.parametrize("cut", [LAST_WRITE, UNSAID])
@pytest.mark.parametrize("command", NO_RUN_LEFT)
def test_a_command_cut_after_its_last_run_is_done_once_it_is_run_again(command: str, cut: str, start: Starts,
                                                                       tmp_path: Path) -> None:
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    made.cut(*one.words.split(), at=at(start.writes(command), cut))
    assert answer(made.folder) == ("cut", [one.entry])
    runs = made.runs
    made.run(*one.again.split())
    word, how = answer(made.folder)
    assert made.runs == runs and (word, how[one.entry]) == ("ended", "done")


@pytest.mark.parametrize("command", NO_RUN_LEFT)
def test_a_command_stopped_after_its_last_run_is_done_once_it_is_run_again(command: str, start: Starts,
                                                                           tmp_path: Path) -> None:
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    made.run(*one.words.split(), exit=CODES["interrupted"],
             do=[{"what": "interrupt", "at": at(start.writes(command), LAST_WRITE)}])
    assert said(made.folder)[one.entry]["how"] == "stopped"
    runs = made.runs
    made.run(*one.again.split())
    word, how = answer(made.folder)
    assert made.runs == runs and (word, how[one.entry]) == ("ended", "done")


def test_a_recheck_cut_after_its_last_run_is_done_once_another_has_ended(start: Starts, tmp_path: Path) -> None:
    made = start("confirmed", tmp_path / "desk")
    made.cut("recheck", "--yes", at=start.writes("recheck").end)
    assert answer(made.folder) == ("cut", ["recheck"])
    made.run("recheck", "--yes")
    assert answer(made.folder) == ("ended", {"hunt": "done", "confirm": "done", "recheck": "done"})
    assert said(made.folder)["recheck"]["rows"] == {f"{HUNT}-recheck-1-1": 9, f"{HUNT}-recheck-2-1": 9}


@pytest.mark.parametrize("command", COMMAND)
def test_a_cut_command_that_stops_before_its_first_run_says_so(command: str, start: Starts, tmp_path: Path) -> None:
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    made.cut(*one.words.split(), at=at(start.writes(command), BETWEEN))
    runs = made.runs
    made.settings(*HOUR)
    made.run(*one.again.split(), exit=CODES["stopped"])
    word, how = answer(made.folder)
    assert made.runs == runs and (word, how[one.entry]) == ("ended", "stopped")


@pytest.mark.parametrize("command", ["hunt", "confirm", "recheck", "rate"])
def test_a_dry_run_on_a_cut_command_with_no_run_left_leaves_the_file(command: str, start: Starts,
                                                                     tmp_path: Path) -> None:
    """A dry run writes nothing, so it closes nothing either."""
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    made.cut(*one.words.split(), at=start.writes(command).end)
    before = made.files()
    made.run(*one.again.replace("--yes", "--dry-run").split())
    assert made.files() == before and answer(made.folder) == ("cut", [one.entry])


def test_a_cut_command_that_is_refused_stays_cut(start: Starts, tmp_path: Path) -> None:
    made = start("hunted", tmp_path / "desk")
    made.cut("confirm", "--yes", at=at(start.writes("confirm"), BETWEEN))
    before = made.file
    other_cases(made)
    refused_once(made.did("confirm", "--yes"), 1)
    assert made.file == before and answer(made.folder) == ("cut", ["confirm"])


@pytest.mark.parametrize(("on", "words", "code"), [
    ("hunted", f"hunt --hunt {HUNT} --yes", 0), ("confirmed", "confirm --yes", 0), ("rated", "rate --yes", 0),
    ("confirmed", "recheck --yes", 3)], ids=["hunt", "confirm", "rate", "recheck, at its limit"])
def test_no_entry_is_made_by_a_command_that_makes_no_run(on: str, words: str, code: int, start: Starts,
                                                         tmp_path: Path) -> None:
    """What an older Break ended is not said to have ended by a command that only looked at it."""
    made = start(on, tmp_path / "desk")
    assert answer(made.folder)[0] == "ended"
    (made.folder / FILE).unlink()
    if code:
        made.settings(*HOUR)
    made.run(*words.split(), exit=code)
    assert made.file is None and answer(made.folder) == ("not recorded", held(made.folder))


def test_a_hunt_an_older_break_ended_stays_not_recorded_beside_a_confirm_that_is(start: Starts, tmp_path: Path) -> None:
    made = start("hunted", tmp_path / "desk")
    (made.folder / FILE).unlink(missing_ok=True)
    made.run("confirm", "--yes")
    assert set(said(made.folder)) == {"confirm"}
    before = made.file
    made.run("hunt", "--hunt", HUNT, "--yes")
    assert made.file == before
    assert answer(made.folder) == ("not recorded", [f"{HUNT}-control", f"{HUNT}-search"])
