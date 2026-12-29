"""`recheck --old MODULE:NAME` counts in how many runs of the old agent each change landed, and says so where it landed
in none while it did on the agent as it is now.

One hunt of five findings, three orders three times each, rechecked twice. In the first the old agent is a copy with
tools of its own, which Break does not reach, and nothing was mended: every finding fails more, and a note says why that
says nothing of the old agent. In the second the old agent calls the tools the new one calls, and each finding is one
case of when that note is printed and of what it ends with.

An arm whose stored runs say that a change on the request did not land is written by hand: the request is the same on
both sides of a recheck, so Break itself makes no such pair.
"""

from __future__ import annotations

from typing import NamedTuple

import pytest

from tests.commands_support import Project, json_document
from tests.landing_support import (
    COPIED_DESK, FIRST, INVOICE, OLD_DESK, SECOND, THIRD, TWO, apply, by_number, counts, landed_pairs, line_of, play,
    result_lines, rewritten, said_notes, scripted)
from tests.look_support import Ran

VARIANT = "input:variant"
MIXED = f"{VARIANT} + {SECOND}"
CONDITIONS = (FIRST, TWO, THIRD, MIXED, VARIANT)
ORDERS = [{"id": f"k{n}", "input": f"Where is order {n}?", "variants": [f"Order {n}, where is it?"]} for n in (1, 2, 3)]

ONE_TOOL = (". Either it never makes this call, or Break does not reach its copy of the tool: have it import the tool "
            "your agent calls in place of its copy, and Break reaches both")
A_TOOL = (". Either it never makes such a call, or Break does not reach its copy of a tool: have it import the tools "
          "your agent calls in place of its copies, and Break reaches both")


def one(number: int, condition: str, old: str) -> str:
    return (f"finding {number} ({condition}): this change landed in no run of {old}, so its runs do not show what that "
            "agent does when it lands")


def several(number: int, condition: str, old: str) -> str:
    return (f"finding {number} ({condition}): these changes landed together in no run of {old}, so its runs do not show "
            "what that agent does when they land together")


@pytest.fixture(scope="module")
def desk(tmp_path_factory: pytest.TempPathFactory) -> Project:
    proj = scripted(tmp_path_factory.mktemp("old"), CONDITIONS, orders=ORDERS, repeats=3, vary={"inputs": ["variant"]})
    # each reference arm lands in eight of its nine runs, which no arm of a recheck here does
    play(proj, ("confirm", "--yes"), ["oi."] * 9, *[["ioooox"] * 9] * 5, *[["ioooox"] * 8 + ["x"]] * 5)
    return proj


# ---------------------------------------------------------------------------
# an old agent whose tools Break does not reach
# ---------------------------------------------------------------------------

UNREACHED = (["iooo."] * 9, ["iooox"] * 9) * 4 + (["o."] * 9, ["ox"] * 9)
UNREACHED_NOTES = [one(1, FIRST, COPIED_DESK) + ONE_TOOL, several(2, TWO, COPIED_DESK) + A_TOOL,
                   one(3, THIRD, COPIED_DESK) + ONE_TOOL, several(4, MIXED, COPIED_DESK) + A_TOOL]
UNREACHED_LINES = {
    1: ("in 0 of 9 runs", "in 9 of 9 runs"),
    2: ("together in 0 of 9 runs · tool:get_invoice#1=error in 0, tool:lookup_order#2=error in 0",
        "together in 9 of 9 runs · tool:get_invoice#1=error in 9, tool:lookup_order#2=error in 9"),
    3: ("in 0 of 9 runs", "in 9 of 9 runs"),
    4: ("together in 0 of 9 runs · input:variant in 9, tool:lookup_order#2=error in 0",
        "together in 9 of 9 runs · input:variant in 9, tool:lookup_order#2=error in 9"),
    5: ("in 9 of 9 runs", "in 9 of 9 runs"),
}


class Unreached(NamedTuple):
    proj: Project
    text: Ran
    machine: Ran


@pytest.fixture(scope="module")
def unreached(desk: Project) -> Unreached:
    words = ("recheck", "--yes", "--check", "--old", COPIED_DESK)
    return Unreached(desk, play(desk, words, *UNREACHED, exit="check"),
                     play(desk, (*words, "--json"), *UNREACHED, exit="check"))


def test_a_finding_on_an_agent_break_does_not_reach_still_fails_more(unreached: Unreached) -> None:
    """The phrase, its rates and the exit code are the ones Break 0.3.11 gave."""
    document = json_document(unreached.machine)
    assert (document["passed"], document["old"]) == (False, COPIED_DESK)
    for number, found in by_number(document).items():
        assert (found["phrase"], found["rate_before"], found["rate_now"]) == ("fails more", 0.0, 1.0), number
    lines = result_lines(unreached.text)
    assert lines[0] == "rechecked  5 of 5 findings now fail more, 0 fail less"
    assert all(line.endswith("  fails more  0.000 before · 1.000 now") for line in lines[2:7]), unreached.text
    assert lines[-1].strip() == "check  failed, exit 4: findings 1, 2, 3, 4 and 5 fail more"


def test_a_note_says_the_change_landed_in_no_run_of_the_old_agent(unreached: Unreached) -> None:
    """The old agent is named as it was typed. Finding 5 changes the request, which every run of both was given."""
    for ran in (unreached.text, unreached.machine):
        assert said_notes(ran) == UNREACHED_NOTES, ran
    assert json_document(unreached.machine)["notes"] == UNREACHED_NOTES


def test_before_counts_the_old_agents_runs_and_not_the_reference_runs(unreached: Unreached) -> None:
    listed = by_number(json_document(unreached.machine))
    assert landed_pairs(unreached.text) == UNREACHED_LINES
    for number, condition in enumerate(CONDITIONS, start=1):
        assert counts(unreached.proj, f"reference-{number}", condition)["landed"] == (9 if condition == VARIANT else 8)
        before, now = (counts(unreached.proj, f"recheck-2-{number}{side}", condition) for side in ("-old", ""))
        assert (listed[number]["landing_before"], listed[number]["landing_now"]) == (before, now), number
        assert (line_of(before), line_of(now)) == UNREACHED_LINES[number], number


# ---------------------------------------------------------------------------
# when the note is printed, and how it ends
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def reached(desk: Project, unreached: Unreached) -> tuple[Project, Ran, Ran]:
    """The second recheck, stopped before its last run so that the two old arms of the changed requests can be written
    by hand, and then finished; and the same findings with no old agent, whose reference runs are written the same."""
    words = ("recheck", "--yes", "--old", OLD_DESK, "--json")
    play(desk, words,
         ["ox"] + ["i."] * 8, ["ox"] * 9,  # one look-up on the old side
         ["io."] * 9, ["ioox"] * 9,  # the invoice in every old run and the second look-up in none
         ["o."] * 9, ["ox"] * 9,  # a third look-up on neither side
         ["oo."] * 9, ["oox"] * 9,  # written below: the look-up in every old run and the request in none
         ["o."] * 9, ["ox"] * 8 + ["^"],  # written below: the request in no old run
         exit="interrupted")
    rewritten(desk, "recheck-3-4-old", lambda _, row: apply(row, False, True))
    rewritten(desk, "recheck-3-5-old", lambda _, row: apply(row, False))
    beside = play(desk, words, ["ox"])
    for number, flags in ((1, (False,)), (2, (True, False)), (3, (False,)), (4, (False, True)), (5, (False,))):
        rewritten(desk, f"reference-{number}", lambda _, row, flags=flags: apply(row, *flags))
    alone = play(desk, ("recheck", "--yes", "--json"), ["ox"] * 9, ["ioox"] * 9, ["ooox"] * 9, ["oox"] * 9, ["ox"] * 9)
    return desk, beside, alone


def test_the_note_is_there_only_where_the_change_landed_in_none_of_the_old_and_some_of_the_new(
        reached: tuple[Project, Ran, Ran]) -> None:
    """Finding 1 landed in one old run and has none. Finding 3 landed on neither side, and has the note of a change that
    landed in no new run. The note ends after its first sentence where the only change that did not land is on the
    request: findings 4 and 5."""
    proj, beside, _ = reached
    notes = [several(2, TWO, OLD_DESK) + A_TOOL,
             f"finding 3 ({THIRD}): this change landed in no run before and in no run now, so the new runs do not show "
             "what your agent does when it lands",
             several(4, MIXED, OLD_DESK), one(5, VARIANT, OLD_DESK)]
    assert said_notes(beside) == notes and json_document(beside)["notes"] == notes
    listed = by_number(json_document(beside))
    assert [(line_of(found["landing_before"]), line_of(found["landing_now"])) for found in listed.values()] == [
        ("in 1 of 9 runs", "in 9 of 9 runs"),
        (f"together in 0 of 9 runs · {INVOICE} in 9, {SECOND} in 0", f"together in 9 of 9 runs · {INVOICE} in 9, {SECOND} in 9"),
        ("in 0 of 9 runs", "in 0 of 9 runs"),
        (f"together in 0 of 9 runs · {VARIANT} in 0, {SECOND} in 9", f"together in 9 of 9 runs · {VARIANT} in 9, {SECOND} in 9"),
        ("in 0 of 9 runs", "in 9 of 9 runs")]
    for number, condition in enumerate(CONDITIONS, start=1):
        assert listed[number]["landing_before"] == counts(proj, f"recheck-3-{number}-old", condition), number


def test_there_is_no_such_note_without_the_old_agent(reached: tuple[Project, Ran, Ran]) -> None:
    """The reference runs of every finding landed in none, and every new run landed."""
    _, _, alone = reached
    listed = by_number(json_document(alone))
    assert {(found["landing_before"]["landed"], found["landing_now"]["landed"]) for found in listed.values()} == {(0, 9)}
    assert said_notes(alone) == [] and json_document(alone)["notes"] == []
