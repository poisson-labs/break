"""`commands.json` as a file: what is done where it cannot be written, or read, and the files beside it as they were.

A command that cannot say that it began makes no run. One that cannot say how it ended still prints its answer and gives
the exit code it would have given, and reads as cut. What is in the file and is not understood is taken for no file, but
an entry of a later Break is kept. And the other files of a hunt have the keys they had before there was this one.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import Store

from tests.commands_support import CODES, errors, nexts
from tests.ended_support import (
    BETWEEN, COMMAND, FILE, HUNT, RATE, SCHEMA, Did, Starts, Writes, answer, at, held, said, start)

__all__ = ["start"]


def beginning(writes: Writes) -> list[int]:
    """The writes by which a command says that it began."""
    return [n for n in writes.of(FILE) if n < writes.rows[0]]


def told(ran: Did) -> str:
    """What was printed, but for how long it took and how long that makes the next one."""
    return re.sub(r"[\d.]+ (s|min|hours?)\b", "<time>", ran.out)


# ---------------------------------------------------------------------------
# where it cannot be written
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("command", COMMAND)
def test_a_command_that_cannot_say_it_began_makes_no_run(command: str, start: Starts, tmp_path: Path) -> None:
    """Its plan is on the screen by then, and one line follows it; under `--json` there is that line alone. What the
    line says to do next then works."""
    one, places = COMMAND[command], beginning(start.writes(command))
    assert places, "nothing is said of the command before its first run"
    for n, place in enumerate(places):
        made = start(one.start, tmp_path / str(n))
        before, runs, document = made.file, made.runs, ["--json"] if n else []
        ran = made.run(*one.words.split(), *document, exit=CODES["refused"], do=[{"what": "refuse", "at": place}])
        (line,), (then,) = errors(ran), nexts(ran)
        assert FILE in line and "Traceback" not in ran.err
        assert [text[:6] for text in ran.out.splitlines() if text[:1].strip()] == ([] if document else ["plan  "])
        assert made.file == before and made.runs == runs
        made.run(*then.split()[1:], "--yes")
        word, how = answer(made.folder)
        assert (word, how[one.entry]) == ("ended", "done")


@pytest.mark.parametrize("command", COMMAND)
def test_a_command_that_cannot_say_it_ended_still_answers(command: str, start: Starts, tmp_path: Path) -> None:
    one, (_, whole) = COMMAND[command], start.untouched(command)
    for n, place in enumerate([whole.writes.end, *(m for m in whole.writes.of(FILE) if m > whole.writes.end)]):
        made = start(one.start, tmp_path / str(n))
        ran = made.run(*one.words.split(), do=[{"what": "refuse", "at": place}])
        assert told(ran) == told(whole) and "Traceback" not in ran.err
        assert answer(made.folder) == ("cut", [one.entry])


def test_the_exit_code_of_a_failed_check_stands_where_its_end_cannot_be_said(start: Starts, tmp_path: Path) -> None:
    words = "recheck --check --strict --yes"
    _, whole = start.untouched(words, "confirmed")
    made = start("confirmed", tmp_path / "desk")
    ran = made.run(*words.split(), exit=CODES["check"], do=[{"what": "refuse", "at": whole.writes.end}])
    assert told(ran) == told(whole)
    assert answer(made.folder) == ("cut", ["recheck"])


@pytest.mark.parametrize("command", ["confirm", "rate"])
def test_ctrl_c_stands_where_its_end_cannot_be_said(command: str, start: Starts, tmp_path: Path) -> None:
    one = COMMAND[command]
    stop = {"what": "interrupt", "at": at(start.writes(command), BETWEEN)}
    whole = start(one.start, tmp_path / "whole").run(*one.words.split(), exit=CODES["interrupted"], do=[stop])
    made = start(one.start, tmp_path / "desk")
    ran = made.run(*one.words.split(), exit=CODES["interrupted"],
                   do=[stop, {"what": "refuse", "at": whole.writes.end}])
    assert told(ran) == told(whole) and "Traceback" not in ran.err
    assert answer(made.folder) == ("cut", [one.entry])


# ---------------------------------------------------------------------------
# where it cannot be read
# ---------------------------------------------------------------------------

#: An entry as it should be, in a file that is not.
WHOLE = {"hunt": {"began": "2026-12-29T09:00:00+00:00", "ended": "2026-12-29T09:05:00+00:00", "how": "done", "rows": {}}}
#: What is no file of this kind.
NONE: dict[str, str] = {
    "empty": "",
    "half there": '{"schema": "poisson_break.commands/1", "commands": {"hunt": {"began": "2026-12-',
    "of another schema": json.dumps({"schema": "poisson_break.commands/2", "commands": WHOLE}),
    "with no schema": json.dumps({"commands": WHOLE}),
    "a list": "[]",
    "with no commands": json.dumps({"schema": SCHEMA}),
}


@pytest.mark.parametrize("what", NONE)
def test_a_file_that_is_none_of_its_kind_is_taken_for_no_file(what: str, start: Starts, tmp_path: Path) -> None:
    """The next command that makes a run writes a new one, of its own entry; one that makes none leaves it."""
    made = start("hunted", tmp_path / "desk")
    assert answer(made.folder)[0] == "ended"
    (made.folder / FILE).write_text(NONE[what], encoding="utf-8")
    made.run("hunt", "--hunt", HUNT, "--yes")
    assert (made.folder / FILE).read_text(encoding="utf-8") == NONE[what]
    made.run("confirm", "--yes")
    assert set(said(made.folder)) == {"confirm"} and said(made.folder)["confirm"]["how"] == "done"
    assert answer(made.folder) == ("not recorded", [f"{HUNT}-control", f"{HUNT}-search"])


@pytest.mark.parametrize("entry", [
    {"began": "2027-03-01T09:00:00+00:00", "ended": "2027-03-01T09:05:00+00:00", "how": "done",
     "rows": {f"{HUNT}-polish": 4}, "by": "later"},
    {"note": "of another shape"}], ids=["with more in it", "of another shape"])
def test_an_entry_of_a_later_break_is_kept(entry: dict[str, Any], start: Starts, tmp_path: Path) -> None:
    made = start("hunted", tmp_path / "desk")
    path = made.folder / FILE
    assert path.exists()
    data = json.loads(path.read_text(encoding="utf-8"))
    was = data["commands"]["hunt"]
    data["commands"]["polish"] = entry
    path.write_text(json.dumps(data), encoding="utf-8")
    made.run("confirm", "--yes")
    now = json.loads(path.read_text(encoding="utf-8"))["commands"]
    assert now["polish"] == entry and now["hunt"] == was and now["confirm"]["how"] == "done"


# ---------------------------------------------------------------------------
# the files beside it
# ---------------------------------------------------------------------------

HUNT_KEYS = {"arms", "cases", "commit", "created", "distribution", "kind", "name", "reached", "schema", "settings",
             "stages"}
ARM = {"cases", "condition", "probability_kind", "repeats", "stage"}
FINDING = {"adjusted_p", "arm", "cases", "condition", "control_arm", "control_rate", "difference", "flagged", "hunt",
           "judged_by", "kinds", "left_out", "number", "p", "q", "rate", "reference", "repeats", "replay", "schema",
           "signals", "stage", "trace"}
RECORD = {"agent_version", "arm", "calls", "case", "condition", "failure", "hunt", "judged_by", "schema", "selection",
          "stage", "target", "target_outcome"}


def test_the_other_files_of_a_hunt_have_the_keys_they_had(start: Starts) -> None:
    """Holds before there is a `commands.json` and after: what ran is said there and nowhere else."""
    folder = start.untouched("recheck")[0].folder

    def read(name: str) -> dict[str, Any]:
        text = (folder / name).read_text(encoding="utf-8")
        return tomllib.loads(text) if name.endswith(".toml") else json.loads(text)

    made = read("hunt.json")
    assert set(made) == HUNT_KEYS and {frozenset(arm) for arm in made["arms"].values()} == {frozenset(ARM)}
    assert set(read("candidates.json")) == {"schema", "candidates"}
    confirm = read("confirm.json")
    assert set(confirm) == {"schema", "stages"}
    assert {frozenset(one) for one in confirm["stages"]} == {
        frozenset({"arms", "cases", "max_difference", "number", "q", "repeats"})}
    assert set(read("findings/1.toml")) == FINDING
    store = Store(folder / "store")
    records = [meta for run in store.runs() for meta in store.read(run)["meta"]]
    assert records and {frozenset(one) for one in records} == {frozenset({"case_id", "poisson_break"})}
    assert {frozenset(one["poisson_break"]) for one in records} == {frozenset(RECORD)}


def test_the_other_files_of_a_rate_have_the_keys_they_had(start: Starts) -> None:
    folder = start.untouched("rate")[0].folder
    assert folder.name == RATE and sum(held(folder).values()) == 50
    made = json.loads((folder / "hunt.json").read_text(encoding="utf-8"))
    assert set(made) == HUNT_KEYS
    assert {frozenset(arm) for arm in made["arms"].values()} == {frozenset({*ARM, "draws"})}
    assert set(json.loads((folder / "rate.json").read_text(encoding="utf-8"))) == {
        "cases", "design", "distribution", "draws", "number", "result", "schema", "seed", "state"}
