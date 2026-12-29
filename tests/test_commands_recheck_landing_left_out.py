"""A finding `recheck` could not compare gets no line, no note and no key of the landing counts, whatever runs it has.

There are two ways into it: no reference run of the finding was counted, so no run is made, and no order has a counted
run on both sides, where the runs were made and the change landed in them. The reference arms that make both are written
by hand after a first recheck that compared every finding, which is the control: the same findings then have their lines.
"""

from __future__ import annotations

from typing import NamedTuple

import pytest

from tests.commands_support import Project, json_document
from tests.landing_support import (
    FIRST, SECOND, THIRD, by_number, counts, landed_pairs, play, result_lines, rewritten, said_notes, scripted, uncount)
from tests.look_support import Ran

CONDITIONS = (FIRST, SECOND, THIRD)
WHY = {1: "none of the 9 runs of desk-1-reference-1 was counted",
       2: "no case has a counted run in both desk-1-reference-2 and desk-1-recheck-{recheck}-2"}


class Walk(NamedTuple):
    proj: Project
    whole: Ran
    text: Ran
    machine: Ran


@pytest.fixture(scope="module")
def walk(tmp_path_factory: pytest.TempPathFactory) -> Walk:
    proj = scripted(tmp_path_factory.mktemp("left-out"), CONDITIONS, orders=3, repeats=3)
    play(proj, ("confirm", "--yes"), ["o."] * 9, *[["ooox"] * 9] * 6)
    whole = play(proj, ("recheck", "--yes"), *[["ooo."] * 9] * 3)

    def all_but_one_order(_: int, row: dict[str, object]) -> None:
        if row["config"] != {"case": "k1"}:
            uncount(row)

    rewritten(proj, "reference-1", lambda _, row: uncount(row))
    rewritten(proj, "reference-2", all_but_one_order)
    runs = (["oo. k1=oo?"] * 9, ["ooo."] * 9)
    text = play(proj, ("recheck", "--yes", "--check", "--strict"), *runs, exit="check")
    machine = play(proj, ("recheck", "--yes", "--check", "--strict", "--json"), *runs, exit="check")
    return Walk(proj, whole, text, machine)


def test_a_finding_that_is_compared_has_its_two_lines(walk: Walk) -> None:
    assert landed_pairs(walk.whole) == dict.fromkeys((1, 2, 3), ("in 9 of 9 runs", "in 9 of 9 runs"))
    assert walk.whole.exit == 0


def test_one_that_is_not_has_no_line_and_no_note(walk: Walk) -> None:
    assert counts(walk.proj, "recheck-2-2", SECOND) == {
        "runs": 6, "landed": 6, "not_counted": 3, "changes": [{"change": SECOND, "landed": 6}]}
    assert landed_pairs(walk.text) == {3: ("in 9 of 9 runs", "in 9 of 9 runs")}
    lines = result_lines(walk.text)
    assert [line.split()[0] for line in lines[1:]] == [
        "condition", "3", "when", "3", "now", "not", "not", "gap", "check"], walk.text
    assert [line.split(maxsplit=2)[2] for line in lines if line.split()[:2] == ["not", "rechecked"]] == [
        f"{number} {CONDITIONS[number - 1]}: {why.format(recheck=2)}" for number, why in WHY.items()]
    assert said_notes(walk.text) == said_notes(walk.machine) == []


def test_its_entry_in_the_document_holds_what_it_held(walk: Walk) -> None:
    document = json_document(walk.machine)
    assert document["not_rechecked"] == [
        {"number": number, "condition": CONDITIONS[number - 1], "why": why.format(recheck=3)}
        for number, why in WHY.items()]
    assert document["notes"] == [] and set(by_number(document)) == {3}
    assert by_number(document)[3]["landing_before"] == by_number(document)[3]["landing_now"] == {
        "runs": 9, "landed": 9, "not_counted": 0, "changes": [{"change": THIRD, "landed": 9}]}


def test_the_strict_check_fails_on_it_as_it_did(walk: Walk) -> None:
    """The phrase of the finding that was compared, the row of the others and exit 4 are those of Break 0.3.11."""
    assert (walk.text.exit, walk.machine.exit) == (4, 4)
    assert (json_document(walk.machine)["passed"], by_number(json_document(walk.machine))[3]["phrase"]) == (
        False, "fails less")
    lines = result_lines(walk.text)
    assert lines[2].split() == ["3", THIRD, "fails", "less", "1.000", "before", "·", "0.000", "now"]
    assert lines[-1].strip() == "check          failed, exit 4: findings 1 and 2 were not rechecked, which --strict does not pass"
