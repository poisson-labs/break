"""The landing counts of hunts made by Break 0.3.6 and 0.3.8 are read from the runs those versions stored.

The two archives are the ones `test_commands_hunt_made_by_0_3_6.py` and `test_commands_made_by_0_3_8.py` describe. Their
records say of each change whether it took effect, so `hunt` and `confirm` print their counts and make no run, and
`recheck` prints the reference runs' count beside that of the runs it makes. A recheck beside the old agent that 0.3.8
left with four of the nine runs of its old side is finished first, and its `before` counts the four and the five.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, json_document, on, store_runs, stored
from tests.landing_support import applied, by_number, landed_pairs, landed_table, result_lines, said_notes
from tests.look_support import Ran
from tests.test_commands_hunt_made_by_0_3_6 import unpacked as made_by_0_3_6
from tests.test_commands_made_by_0_3_8 import OLD, OLD_SIDE
from tests.test_commands_made_by_0_3_8 import unpacked as made_by_0_3_8

ERROR = on("error")


def said(proj: Project, *words: str) -> Ran:
    ran = cli(proj, *words, "--hunt", "desk-1")
    assert ran.exit == CODES["done"], ran
    return ran


def every_run(count: int) -> dict[str, object]:
    return {"runs": count, "landed": count, "not_counted": 0, "changes": [{"change": ERROR, "landed": count}]}


@pytest.fixture(params=["0.3.6", "0.3.8"])
def older(request: pytest.FixtureRequest, tmp_path: Path) -> tuple[Project, int]:
    """A project an older Break made, and how many runs its arms have."""
    if request.param == "0.3.6":
        return made_by_0_3_6(tmp_path, "finished"), 18
    proj = made_by_0_3_8(tmp_path)
    # the cap this hunt stopped at is raised, so that its recheck can end
    proj.write(re.sub(r'(?m)^"dollars" = .*$', '"dollars" = 100.0', proj.settings.read_text(encoding="utf-8")))
    return proj, 9


def test_hunt_and_confirm_count_the_stored_runs_and_make_none(older: tuple[Project, int]) -> None:
    proj, runs = older
    before = {run: len(stored(proj, "desk-1", run.removeprefix("desk-1-"))) for run in store_runs(proj, "desk-1")}
    hunted, confirmed = said(proj, "hunt", "--yes"), said(proj, "confirm", "--yes")
    (row,) = [line for line in result_lines(hunted) if f"  {ERROR}  " in line]
    assert row.split("  ")[-2:] == ["in 2 of 2", "failed"] and "  2 of 2 failed  " in row, hunted
    assert landed_table(confirmed) == {1: f"in {runs} of {runs} runs"}
    assert by_number(json_document(said(proj, "hunt", "--yes", "--json")))[1]["landing"] == every_run(2)
    document = json_document(said(proj, "confirm", "--yes", "--json"))
    assert by_number(document)[1]["landing"] == every_run(runs)
    assert document["notes"] == said_notes(confirmed) == []
    assert proj.runs() == []
    assert before == {run: len(stored(proj, "desk-1", run.removeprefix("desk-1-"))) for run in store_runs(proj, "desk-1")}


def test_recheck_counts_the_reference_runs_beside_its_own(tmp_path: Path) -> None:
    proj = made_by_0_3_6(tmp_path, "finished")
    ran = said(proj, "recheck", "--yes")
    assert landed_pairs(ran) == {1: ("in 18 of 18 runs", "in 18 of 18 runs")} and len(proj.runs()) == 18
    assert [applied(row) for row in stored(proj, "desk-1", "reference-1")] == [[True]] * 18


def test_a_recheck_0_3_8_left_short_is_finished_and_counts_its_runs_and_the_new_ones(tmp_path: Path) -> None:
    proj = made_by_0_3_8(tmp_path)
    proj.write(re.sub(r'(?m)^"dollars" = .*$', '"dollars" = 100.0', proj.settings.read_text(encoding="utf-8")))
    arm = OLD_SIDE.removeprefix("desk-1-")
    assert len(stored(proj, "desk-1", arm)) == 4
    ran = said(proj, "recheck", "--old", OLD, "--yes")
    assert landed_pairs(ran) == {1: ("in 9 of 9 runs", "in 9 of 9 runs")} and said_notes(ran) == []
    assert [run["target"] for run in proj.runs()] == ["old_desk"] * 5 + ["desk"] * 9
    assert [applied(row) for row in stored(proj, "desk-1", arm)] == [[True]] * 9
