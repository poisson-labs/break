"""How a command ended is one of three words, from the command line.

`done` did all it had to do, whatever came of it: a hunt that used the runs its settings give it, one that found nothing,
a recheck whose check failed, a rate too poor to give one. `stopped` has work left: a limit in dollars, hours or runs, too
many runs not counted, no token count under a price, a tool the settings do not class, Ctrl-C. `failed` ended on an
error: Trace gave no answer, the store refused a row, Break itself went wrong. And a command that the system ended said
nothing: killed, its terminal closed, told to stop, left by its agent, or out of disk. Each is run as a user runs it, and
its exit code is held beside its word.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, cases, child_env, json_document
from tests.confirm_support import RECORDED, STAND_IN
from tests.ended_support import (
    BETWEEN, COMMAND, HUNT, MIXED, MIXED_SETTINGS, ONE_STORED, RATE, Desk, Starts, answer, at, desk, held, said, start)
from tests.rate_support import project as rate_project
from tests.rate_support import script

__all__ = ["start"]

INTERRUPTED = CODES["interrupted"]
#: A run costs $0.001.
PRICES = {"input_per_million": 1.0, "output_per_million": 1.0}


def ended(made: Desk, entry: str, how: str) -> None:
    """The command reads as ended, by this word, and every row of the store is accounted for."""
    word, words = answer(made.folder)
    assert (word, words[entry] if word == "ended" else words) == ("ended", how)
    assert said(made.folder)[entry]["rows"].items() <= held(made.folder).items()


# ---------------------------------------------------------------------------
# done
# ---------------------------------------------------------------------------


def test_a_hunt_that_used_the_runs_it_was_given_is_done(start: Starts, tmp_path: Path) -> None:
    whole = start.untouched("hunt --yes", "new")[0]
    made = desk(tmp_path, search={"runs": 10})
    made.run("hunt", "--yes")
    assert made.runs == 10 < whole.runs, "conditions were left untried"
    ended(made, "hunt", "done")


def test_a_hunt_that_found_nothing_is_done(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3))
    assert "\nnothing found  " in made.run("hunt", "--yes").out
    assert not (made.folder / "candidates.json").exists()
    ended(made, "hunt", "done")


def test_a_recheck_whose_check_failed_is_done(start: Starts, tmp_path: Path) -> None:
    made = start("confirmed", tmp_path / "desk")
    made.run("recheck", "--check", "--strict", "--yes", exit=CODES["check"])
    ended(made, "recheck", "done")


def test_a_rate_that_gives_no_rate_is_done(tmp_path: Path) -> None:
    made = Desk(rate_project(tmp_path), RATE)
    script(made.project, lost=list(range(1, 11)))
    assert "\nno rate  " in made.run("rate", "--yes", exit=CODES["stopped"]).out
    ended(made, "rate", "done")


# ---------------------------------------------------------------------------
# stopped
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("command", COMMAND)
def test_ctrl_c_stops_a_command(command: str, start: Starts, tmp_path: Path) -> None:
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    made.run(*one.words.split(), exit=INTERRUPTED,
             do=[{"what": "interrupt", "at": at(start.writes(command), BETWEEN)}])
    ended(made, one.entry, "stopped")
    made.run(*one.again.split())
    ended(made, one.entry, "done")


def test_a_limit_in_dollars_stops_a_confirm_and_a_recheck(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3, weak_to=["error"], tokens=[1000, 0]), limits={"dollars": 100.0, **PRICES})
    made.run("hunt", "--yes")
    for entry, limit in (("confirm", 100.0), ("recheck", None)):
        old = f'"dollars" = {limit if limit is not None else 100.0}'
        made.settings(old, f'"dollars" = {(made.runs + 5) * 0.001!r}')
        before = made.runs
        made.run(entry, "--yes", exit=CODES["stopped"])
        assert before < made.runs <= before + 5
        ended(made, entry, "stopped")
        made.settings(f'"dollars" = {(before + 5) * 0.001!r}', '"dollars" = 100.0')
        made.run(entry, "--yes")
        ended(made, entry, "done")


@pytest.mark.parametrize(("start_of", "words", "entry"), [("hunted", "confirm --yes", "confirm"),
                                                          ("new", "hunt --yes", "hunt")], ids=["confirm", "hunt"])
def test_a_limit_in_hours_stops_a_command(start_of: str, words: str, entry: str, start: Starts, tmp_path: Path) -> None:
    made = start(start_of, tmp_path / "desk")
    made.settings('"hours" = 2', '"hours" = 1e-10')
    made.run(*words.split(), exit=CODES["stopped"])
    ended(made, entry, "stopped")


def test_a_hunt_with_too_few_runs_left_to_shrink_is_stopped(start: Starts, tmp_path: Path) -> None:
    made = start("shrinks", tmp_path / "desk")
    writes = start.writes("hunt")
    made.cut("hunt", "--yes", at=[n for n in writes.rows if n > writes.arms[2]][0] + 1)
    made.settings('"runs" = 60', f'"runs" = {made.runs}')
    assert "search.runs" in made.run("hunt", "--hunt", HUNT, "--yes", exit=CODES["stopped"]).out
    ended(made, "hunt", "stopped")


#: What stops a hunt that is no limit: the desk's cases, its settings, its environment, and what the line says.
OTHER_STOPS: dict[str, tuple[list[dict[str, Any]], dict[str, Any], dict[str, str], str]] = {
    "too many runs not counted": (cases(3), {}, {"BREAK_TEST_BROKEN": "1"}, "could not be counted"),
    "no token count under a price": (cases(3), {"limits": {"dollars": 1.0, **PRICES}}, {}, "token count"),
    "a tool the settings do not class": (cases(3), {"tools": {"lookup_order": "read"}}, {}, "check_policy"),
}


@pytest.mark.parametrize("why", OTHER_STOPS)
def test_what_else_stops_a_hunt(why: str, tmp_path: Path) -> None:
    case_list, settings, env, line = OTHER_STOPS[why]
    made = desk(tmp_path, case_list, **settings)
    ran = made.run("hunt", "--yes", exit=CODES["stopped"], **env)
    assert line in ran.out, ran
    ended(made, "hunt", "stopped")


@pytest.mark.parametrize("command", ["confirm", "recheck"])
def test_runs_that_are_not_counted_stop_a_confirm_and_a_recheck(command: str, start: Starts, tmp_path: Path) -> None:
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    made.run(*one.words.split(), exit=CODES["stopped"], BREAK_TEST_BROKEN="1")
    ended(made, one.entry, "stopped")


def test_the_word_is_the_same_where_the_answer_is_a_document(start: Starts, tmp_path: Path) -> None:
    made = start("confirmed", tmp_path / "desk")
    one = COMMAND["recheck"]
    ran = made.run(*one.words.split(), "--json", exit=INTERRUPTED,
                   do=[{"what": "interrupt", "at": at(start.writes("recheck"), ONE_STORED)}])
    assert json_document(ran)["verdict"] == "stopped"
    ended(made, "recheck", "stopped")


# ---------------------------------------------------------------------------
# failed
# ---------------------------------------------------------------------------


def test_a_confirm_that_trace_gives_no_answer_failed(tmp_path: Path) -> None:
    """The stand-in for Trace has the probe's answer, and none for these counts."""
    made = desk(tmp_path, MIXED, **{**MIXED_SETTINGS, "confirm": {"candidates": 2, "repeats": 7}})
    made.run("hunt", "--yes")
    path = os.pathsep.join((str(STAND_IN), child_env(made.project)["PYTHONPATH"]))
    made.run("confirm", "--yes", exit=CODES["refused"], PYTHONPATH=path, BREAK_TEST_TRACE_RECORDED=str(RECORDED))
    ended(made, "confirm", "failed")
    runs = made.runs
    made.run("confirm", "--yes")
    ended(made, "confirm", "done")
    assert made.runs - runs == held(made.folder).get(f"{HUNT}-reference-1", 0), "only what comes after the answer is run"


@pytest.mark.parametrize("command", ["hunt", "confirm", "recheck", "rate"])
@pytest.mark.parametrize(("what", "code"), [("refuse", CODES["refused"]), ("fault", CODES["stopped"])],
                         ids=["the store refused a row", "Break went wrong"])
def test_a_command_that_ends_on_an_error_failed(command: str, what: str, code: int, start: Starts,
                                                tmp_path: Path) -> None:
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    made.run(*one.words.split(), exit=code, do=[{"what": what, "rows_from": start.writes(command).rows[4]}])
    ended(made, one.entry, "failed")
    made.run(*one.again.split())
    ended(made, one.entry, "done")


# ---------------------------------------------------------------------------
# nothing said
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("by", ["hang up", "terminate", "leave"],
                         ids=["the terminal closed", "told to stop", "the agent left the program"])
def test_a_command_the_system_ended_says_nothing(by: str, start: Starts, tmp_path: Path) -> None:
    made = start("hunted", tmp_path / "desk")
    made.cut("confirm", "--yes", at=at(start.writes("confirm"), BETWEEN), by=by)
    assert answer(made.folder) == ("cut", ["confirm"])


@pytest.mark.parametrize("command", ["confirm", "rate"])
def test_a_command_out_of_disk_reads_as_cut(command: str, start: Starts, tmp_path: Path) -> None:
    """The disk is full from one of its runs on, so that it ended cannot be written either."""
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    ran = made.did(*one.words.split(), do=[{"what": "full", "at": start.writes(command).rows[4]}])
    assert ran.exit in (CODES["refused"], CODES["stopped"]), ran
    assert answer(made.folder) == ("cut", [one.entry])
