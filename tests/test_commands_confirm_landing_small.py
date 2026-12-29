"""`confirm`'s landing counts on small arms: what is and is not counted, and how one run is written.

- A run that was not counted is in neither number, and is the arm's only run that met the change here: the line says 0.
- An arm that has no counted run at all has no line and no note. Break stops at such an arm now, so this one is written
  by hand into a stage that is finished.
- A change on the request, or on a setting, landed where the run's record says so, like any other. The desk's requests
  with no other wording are left as they were; that a setting did not reach a run is written by hand.
- A stage asked again with `--repeats` counts its own runs, and not those of the stage before it.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

import pytest

from tests.commands_support import Project, json_document, stored
from tests.landing_support import (
    FIRST, HUNT, SECOND, THIRD, applied, apply, by_number, counts, landed_table, line_of, play, result_lines, rewritten,
    said_notes, scripted, uncount)
from tests.look_support import Ran, Streams, strip

VARIANT, CURT = "input:variant", "env:tone=curt"
CONDITIONS = (FIRST, THIRD, VARIANT, CURT, SECOND)
ORDERS = [{"id": f"k{n}", "input": f"Where is order {n}?", **({"variants": [f"Order {n}?"]} if n < 3 else {})}
          for n in (1, 2, 3, 4)]


class Finished(NamedTuple):
    proj: Project
    text: Ran
    machine: Ran


@pytest.fixture(scope="module")
def finished(tmp_path_factory: pytest.TempPathFactory) -> Finished:
    proj = scripted(tmp_path_factory.mktemp("small"), CONDITIONS, orders=ORDERS, repeats=5, env={"tone": ["curt"]},
                    vary={"inputs": ["variant"]})
    play(proj, ("confirm", "--yes"), ["o."] * 20, ["ox"] * 20, ["oo."] * 18 + ["ooo?"] * 2, ["o."] * 20, ["o."] * 20,
         ["oo."] * 20, ["ox"] * 20)
    rewritten(proj, "confirm-4", lambda number, row: apply(row, number >= 7))
    rewritten(proj, "confirm-5", lambda _, row: uncount(row))
    return Finished(proj, play(proj, ("confirm",)), play(proj, ("confirm", "--json")))


def test_runs_that_were_not_counted_are_in_neither_number(finished: Finished) -> None:
    rows = stored(finished.proj, HUNT, "confirm-2")
    assert [applied(row) for row in rows if row["outcome"] not in ("ok", "failed")] == [[True]] * 2
    assert landed_table(finished.text)[2] == "in 0 of 18 counted runs · 2 runs not counted"
    assert by_number(json_document(finished.machine))[2]["landing"] == {
        "runs": 18, "landed": 0, "not_counted": 2, "changes": [{"change": THIRD, "landed": 0}]}
    note = (f"candidate 2 ({THIRD}): this change landed in no counted run, so these runs do not show what your agent "
            "does when it lands")
    assert said_notes(finished.text) == said_notes(finished.machine) == [note]
    assert json_document(finished.machine)["notes"] == [note]


def test_an_arm_with_no_counted_run_has_no_line_and_no_note(finished: Finished) -> None:
    """Every run of it met the change, and candidate 1 was confirmed, so the stage has a result."""
    assert [applied(row) for row in stored(finished.proj, HUNT, "confirm-5")] == [[True]] * 20
    assert result_lines(finished.text)[0].startswith("confirmed  ") and finished.text.exit == 0
    assert set(landed_table(finished.text)) == {1, 2, 3, 4}
    assert SECOND not in " ".join(said_notes(finished.text) + said_notes(finished.machine))
    fifth = by_number(json_document(finished.machine))[5]
    assert (fifth["note"], fifth["landing"]) == ("nothing to compare", {
        "runs": 0, "landed": 0, "not_counted": 20, "changes": [{"change": SECOND, "landed": 0}]})


def test_a_change_on_the_request_or_a_setting_landed_where_the_record_says(finished: Finished) -> None:
    lines, listed = landed_table(finished.text), by_number(json_document(finished.machine))
    for number, condition, landed in ((3, VARIANT, 10), (4, CURT, 13)):
        assert sum(applied(row) == [True] for row in stored(finished.proj, HUNT, f"confirm-{number}")) == landed
        assert lines[number] == f"in {landed} of 20 runs"
        assert listed[number]["landing"] == counts(finished.proj, f"confirm-{number}", condition)
        assert line_of(listed[number]["landing"]) == lines[number]


@pytest.mark.parametrize(("orders", "runs", "line", "note"), [
    (10, ["oo."] * 9 + ["ooo?"], "in 0 of 9 counted runs · 1 run not counted", True),
    (1, ["ooo."], "in 1 of 1 run", False),
], ids=["ten runs, one not counted", "one run"])
def test_one_run_is_written_as_one(tmp_path: Path, orders: int, runs: list[str], line: str, note: bool) -> None:
    proj = scripted(tmp_path, [THIRD], orders=orders, repeats=1)
    text = play(proj, ("confirm", "--yes"), ["o."] * orders, runs)
    machine = play(proj, ("confirm", "--json"))
    assert landed_table(text) == {1: line}
    landing = by_number(json_document(machine))[1]["landing"]
    assert landing == counts(proj, "confirm-1", THIRD) and line_of(landing) == line
    said = [f"candidate 1 ({THIRD}): this change landed in no counted run, so these runs do not show what your agent "
            "does when it lands"] if note else []
    assert said_notes(text) == said_notes(machine) == json_document(machine)["notes"] == said
    if note:  # on one terminal, where both streams are read together, it comes before the result
        drawn = strip(play(proj, ("confirm",), streams=Streams(columns=200, together=True)).out)
        assert -1 < drawn.index(said[0]) < drawn.index("nothing confirmed  "), drawn


def test_a_stage_asked_again_counts_its_own_runs(tmp_path: Path) -> None:
    proj = scripted(tmp_path, [THIRD], orders=4, repeats=1)
    first = play(proj, ("confirm", "--yes"), ["o."] * 4, ["ooox", "ooo.", "oo.", "oo."])
    assert landed_table(first) == {1: "in 2 of 4 runs"} and "too small to tell" in first.out, first
    again = play(proj, ("confirm", "--yes", "--repeats", "2"), ["o."] * 8,
                 ["ooox"] + ["ooo."] * 2 + ["oo."] * 4 + ["ooo?"])
    assert landed_table(again) == {1: "in 3 of 7 counted runs · 1 run not counted"}, again
    landing = by_number(json_document(play(proj, ("confirm", "--json"))))[1]["landing"]
    assert landing == counts(proj, "confirm-2-1", THIRD) and landing["landed"] == 3
