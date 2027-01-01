"""A recheck that finished stays finished, whatever is confirmed after it and however far that confirm came.

A confirm that is cut after it wrote a finding and before that finding's reference runs leaves a finding with no reference
at all. The recheck before it was not begun for that finding, so it is over: the next one is new and takes every finding,
and what it says of the first rests on runs of the agent as it is now, never on those of the recheck that is over.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import cases
from tests.ended_support import HUNT, OLD, Desk, after, desk, held, said

BESIDE_OLD = ("recheck", "--old", OLD, "--yes")
ALONE = ("recheck", "--yes")
SIZE = 9  # the runs of an arm: three cases, three times each
MENDED = {"BREAK_TEST_MENDED": "1"}
OPEN = f"h = hunt.open_hunt(s, target=t, cases=c, name={HUNT!r}, existing=True)\n"


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> Desk:
    """A hunt with two candidates, both to be confirmed."""
    return after(desk(tmp_path_factory.mktemp("two") / "desk", cases(3, weak_to=["error", "timeout"])), "hunt")


@pytest.fixture(scope="module")
def one_found(two: Desk, tmp_path_factory: pytest.TempPathFactory) -> Desk:
    """The confirm of the two, cut with the first finding written and its reference made, and the second not written."""
    made = two.copy(tmp_path_factory.mktemp("one-found") / "desk")
    made.python(OPEN + """
import os
write = confirm.write_finding
confirm.write_finding = lambda h, one: write(h, one) if one.number == 1 else os._exit(0)
confirm.confirm(h)
""")
    made.python(OPEN + "confirm.reference(h)")
    assert found(made) == ["1"] and held(made.folder)[f"{HUNT}-reference-1"] == SIZE
    return made


def found(made: Desk) -> list[str]:
    return sorted(path.stem for path in (made.folder / "findings").glob("*.toml"))


def confirm_cut(made: Desk, before: str) -> None:
    """The confirm run, or gone on with, and cut before it begins this arm, with both findings written."""
    made.python(OPEN + f"""
import os
run = confirm.run_arm
confirm.run_arm = lambda h, arm, *a, **k: os._exit(0) if arm == {before!r} else run(h, arm, *a, **k)
confirm.confirm(h)
""")
    assert found(made) == ["1", "2"] and f"{HUNT}-{before}" not in held(made.folder)


def rechecked(made: Desk) -> dict[str, int]:
    return {run.removeprefix(f"{HUNT}-recheck-"): count for run, count in held(made.folder).items() if "-recheck-" in run}


def now(ran: Any) -> list[tuple[int, str, float]]:
    """Each finding of a recheck's document: its number, the run it rests on and the share of it that failed."""
    return [(one["number"], one["now"], one["rate_now"]) for one in json.loads(ran.out)["findings"]]


BOTH_NEW = [(1, f"{HUNT}-recheck-2-1", 0.0), (2, f"{HUNT}-recheck-2-2", 0.0)]


@pytest.mark.parametrize("first", [BESIDE_OLD, ALONE], ids=["beside the old agent", "alone"])
def test_the_next_recheck_is_new_where_a_finding_since_has_no_reference(first: tuple[str, ...], one_found: Desk,
                                                                        tmp_path: Path) -> None:
    made = one_found.copy(tmp_path / "desk")
    made.run(*first)
    before = rechecked(made)
    assert said(made.folder)["recheck"]["how"] == "done"
    confirm_cut(made, "reference-2")
    assert now(made.run(*BESIDE_OLD, "--json", **MENDED)) == BOTH_NEW, "each on the agent as it is now"
    new = {f"2-{number}{side}" for number in (1, 2) for side in ("", "-old")}
    assert rechecked(made) == before | dict.fromkeys(new, SIZE)


def test_one_that_ended_before_its_first_run_does_not_open_the_one_before_it(one_found: Desk, tmp_path: Path) -> None:
    """The second recheck said that it began, and was killed before it made a run: what it said is not said of the first."""
    made = one_found.copy(tmp_path / "desk")
    made.run(*BESIDE_OLD)
    confirm_cut(made, "reference-2")
    made.python(OPEN + """
import os
confirm.run_arm = lambda h, *a, **k: (hunt.begin_command(h), os._exit(0))
confirm.recheck(h, old=t)
""")
    assert said(made.folder)["recheck"]["how"] is None and set(rechecked(made)) == {"1-1", "1-1-old"}
    assert now(made.run(*BESIDE_OLD, "--json", **MENDED)) == BOTH_NEW


def test_one_that_was_cut_is_finished_first_though_its_second_finding_has_no_reference(two: Desk, tmp_path: Path) -> None:
    made = two.copy(tmp_path / "desk")
    confirm_cut(made, "reference-1")
    made.cut(*BESIDE_OLD, stored=2 * SIZE)
    assert {run for run, count in rechecked(made).items() if count} == {"1-1", "1-1-old"}
    runs = made.runs
    made.run(*BESIDE_OLD)
    assert made.runs == runs + 2 * SIZE, "what it had is kept"
    assert rechecked(made) == dict.fromkeys(["1-1", "1-1-old", "1-2", "1-2-old"], SIZE)


def test_one_with_every_run_made_is_not_held_open_by_a_finding_it_could_not_have_had(one_found: Desk,
                                                                                    tmp_path: Path) -> None:
    """Without the old agent a recheck is begun only once every reference is whole. This one was cut with all its runs made:
    the second finding is not its own, and the way out its refusal names is open."""
    made = one_found.copy(tmp_path / "desk")
    made.cut(*ALONE, stored=SIZE)
    confirm_cut(made, "reference-2")
    assert "or recheck with the old agent side by side" in made.run(*ALONE, exit=1).err
    assert now(made.run(*BESIDE_OLD, "--json", **MENDED)) == BOTH_NEW
