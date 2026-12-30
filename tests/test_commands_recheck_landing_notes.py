"""The note `recheck` prints where a change landed in no new run, on small arms: what it says of the runs before, and
what it calls the runs of an arm that had one that was not counted. And the table of landings at a terminal, wide and
narrow: where it does not fit, each value is labelled with its column's head.
"""

from __future__ import annotations

from typing import NamedTuple

import pytest

from tests.commands_support import Project, json_document
from tests.landing_support import (
    FIRST, SECOND, THIRD, TWO, by_number, counts, line_of, play, said_notes, scripted)
from tests.look_support import Ran, Streams, strip

EITHER = "tool:create_refund#1=error + tool:get_invoice#1=timeout"
CONDITIONS = (SECOND, THIRD, TWO, FIRST, EITHER)

REFERENCES = (
    ["oox"] + ["ox"] * 8,
    ["ooox"] * 7 + ["ox"] + ["ooo?"],
    ["ioox"] * 4 + ["ix"] * 5,
    ["ox"] * 9,
    ["rx"] * 5 + ["ix"] * 4,
)
NOW = (
    ["ox"] * 9,
    ["ox"] * 8 + ["ooo?"],
    ["ix"] * 3 + ["oox"] * 6,
    ["ox"] + ["ix"] * 8,
    ["rx"] * 2 + ["ix"] * 7,
)

LINES = {
    1: ("in 1 of 9 runs", "in 0 of 9 runs"),
    2: ("in 7 of 8 counted runs · 1 run not counted", "in 0 of 8 counted runs · 1 run not counted"),
    3: ("together in 4 of 9 runs · tool:get_invoice#1=error in 9, tool:lookup_order#2=error in 4",
        "together in 0 of 9 runs · tool:get_invoice#1=error in 3, tool:lookup_order#2=error in 6"),
    4: ("in 9 of 9 runs", "in 1 of 9 runs"),
    5: ("together in 0 of 9 runs · tool:create_refund#1=error in 5, tool:get_invoice#1=timeout in 4",
        "together in 0 of 9 runs · tool:create_refund#1=error in 2, tool:get_invoice#1=timeout in 7"),
}

NOTES = [
    f"finding 1 ({SECOND}): this change landed in 1 run before and in no run now, so the new runs do not show what your "
    "agent does when it lands",
    f"finding 2 ({THIRD}): this change landed in 7 counted runs before and in no counted run now, so the new runs do "
    "not show what your agent does when it lands",
    f"finding 3 ({TWO}): these changes landed together in 4 runs before and in no run now, so the new runs do not show "
    "what your agent does when they land together",
    f"finding 5 ({EITHER}): these changes landed together in no run before and in no run now, so the new runs do not "
    "show what your agent does when they land together",
]


class Walk(NamedTuple):
    proj: Project
    machine: Ran
    wide: Ran
    narrow: Ran


@pytest.fixture(scope="module")
def walk(tmp_path_factory: pytest.TempPathFactory) -> Walk:
    proj = scripted(tmp_path_factory.mktemp("notes"), CONDITIONS, orders=3, repeats=3)
    play(proj, ("confirm", "--yes"), ["o."] * 9, *[["ox"] * 9] * 5, *REFERENCES)
    machine = play(proj, ("recheck", "--yes", "--json"), *NOW)
    wide, narrow = (play(proj, ("recheck", "--yes"), *NOW, streams=Streams(columns=columns, together=True))
                    for columns in (160, 80))
    return Walk(proj, machine, wide, narrow)


def test_the_note_says_how_often_the_change_landed_before(walk: Walk) -> None:
    """Finding 4 landed in one new run, so it has none."""
    assert said_notes(walk.machine) == NOTES and json_document(walk.machine)["notes"] == NOTES


def test_the_document_counts_each_arm(walk: Walk) -> None:
    for number, condition in enumerate(CONDITIONS, start=1):
        before, now = (counts(walk.proj, f"{arm}-{number}", condition) for arm in ("reference", "recheck-1"))
        one = by_number(json_document(walk.machine))[number]
        assert (one["landing_before"], one["landing_now"]) == (before, now), number
        assert (line_of(before), line_of(now)) == LINES[number], number


def test_the_notes_come_before_the_result(walk: Walk) -> None:
    """On one terminal, where both streams are read together."""
    lines = strip(walk.wide.out).splitlines()
    (result,) = [at for at, line in enumerate(lines) if line.startswith("rechecked  ")]
    noted = [at for at, line in enumerate(lines) if line.startswith("note: finding ")]
    assert len(noted) == len(NOTES) and max(noted) < result, walk.wide


def _drawn(ran: Ran) -> list[list[str]]:
    return [line.split() for line in strip(ran.out).splitlines()]


def test_on_a_wide_terminal_the_first_column_is_headed_when(walk: Walk) -> None:
    drawn = _drawn(walk.wide)
    at = drawn.index(["when", "landed"])
    rows = [line for line in drawn[at + 1:] if line and not set(line[0]) <= set("─-—━")]
    for number, (before, now) in LINES.items():
        assert rows[2 * number - 2] == [str(number), "before", *before.split()], walk.wide
        assert rows[2 * number - 1] == ["now", *now.split()], walk.wide


def test_on_a_narrow_terminal_each_value_is_labelled_before_and_now_too(walk: Walk) -> None:
    """At 80 columns the lines of two changes do not fit beside one another, and every row is written out."""
    drawn = [word for line in _drawn(walk.narrow) for word in line]
    for number, (before, now) in LINES.items():
        for side, line in (("before", before), ("now", now)):
            asked = ["when", side, "landed", *line.split()]
            assert any(drawn[at:at + len(asked)] == asked for at in range(len(drawn))), (number, side, str(walk.narrow))
    assert max(len(line) for line in strip(walk.narrow.out).splitlines() if "next:" not in line) <= 80
