"""`recheck` says for each finding in how many runs its change reached the agent, before and now.

One hunt of five findings, twelve orders five times each, and one recheck of it, whose runs are written down beforehand.
What is held:

- `before` counts the finding's reference runs and `now` the new ones, and a finding of two changes has each change's
  own count in both;
- a change that landed in no new run gets a note that says how often it landed before; one that landed in no reference
  run and in some of the new gets none;
- no count changes the phrase, its numbers or the exit code, which are the ones Break 0.3.11 gave on the same runs, and
  Trace is handed every run of both arms;
- the table headed `when` and `landed` stands under the command's own, or under its `outcomes` row, and every other row
  follows;
- the document holds the same counts as the words and as the store.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

import pytest

from tests.commands_spies import spying
from tests.commands_support import Project, json_document, stored
from tests.landing_support import (
    HUNT, SECOND, THIRD, TWO, by_number, counts, landed_pairs, line_of, play, result_lines, said_notes, scripted)
from tests.look_support import Ran
from tests.test_commands_confirm_landing import KEEPS_THE_STORE, handed_to_trace, shape

UNSENT = "tool:create_refund#1=error"
SENT_NOW = "tool:create_refund#1=timeout"
CONDITIONS = (SECOND, TWO, THIRD, UNSENT, SENT_NOW)

REFERENCES = (
    ["oox"] * 36 + ["oo."] * 4 + ["o."] * 20,
    ["ioox"] * 10 + ["ix"] * 20 + ["oox"] * 10 + ["ox"] * 20,
    ["ooox"] * 60,
    ["ox"] * 60,
    ["ox"] * 60,
)
NOW = (
    ["o."] * 41 + ["of"] * 19,
    ["ioox"] * 24 + ["ix"] * 16 + ["oox"] * 6 + ["ox"] * 14,
    ["ooox"] * 60,
    ["ox"] * 60,
    ["rx"] * 5 + ["ox"] * 55,
)

#: What Break 0.3.11 answers on these runs: the phrase, and the rate before and now.
PHRASES = {1: ("fails less", 0.6, 0.0), 2: ("no significant difference", 1.0, 1.0),
           3: ("no significant difference", 1.0, 1.0), 4: ("no significant difference", 1.0, 1.0),
           5: ("no significant difference", 1.0, 1.0)}

LINES = {
    1: ("in 40 of 60 runs", "in 0 of 60 runs"),
    2: ("together in 10 of 60 runs · tool:get_invoice#1=error in 30, tool:lookup_order#2=error in 20",
        "together in 24 of 60 runs · tool:get_invoice#1=error in 40, tool:lookup_order#2=error in 30"),
    3: ("in 60 of 60 runs", "in 60 of 60 runs"),
    4: ("in 0 of 60 runs", "in 0 of 60 runs"),
    5: ("in 0 of 60 runs", "in 5 of 60 runs"),
}

NOTES = [
    f"finding 1 ({SECOND}): this change landed in 40 runs before and in no run now, so the new runs do not show what "
    "your agent does when it lands",
    f"finding 4 ({UNSENT}): this change landed in no run before and in no run now, so the new runs do not show what "
    "your agent does when it lands",
]


class Walk(NamedTuple):
    proj: Project
    text: Ran
    machine: Ran
    traced: dict[str, str]


@pytest.fixture(scope="module")
def walk(tmp_path_factory: pytest.TempPathFactory) -> Walk:
    folder = tmp_path_factory.mktemp("recheck")
    proj = scripted(folder, CONDITIONS)
    play(proj, ("confirm", "--yes"), ["o."] * 60, *[["ox"] * 60] * 5, *REFERENCES)
    env = spying(proj, folder / "spy", KEEPS_THE_STORE)
    text = play(proj, ("recheck", "--yes"), *NOW, **env)
    machine = play(proj, ("recheck", "--yes", "--check", "--json"), *NOW)
    return Walk(proj, text, machine, env)


def test_both_arms_are_said_for_every_finding(walk: Walk) -> None:
    assert landed_pairs(walk.text) == LINES


def test_every_line_is_its_arm_in_the_store_and_in_the_document(walk: Walk) -> None:
    listed = by_number(json_document(walk.machine))
    for number, condition in enumerate(CONDITIONS, start=1):
        before = counts(walk.proj, f"reference-{number}", condition)
        for recheck in (1, 2):
            now = counts(walk.proj, f"recheck-{recheck}-{number}", condition)
            assert (line_of(before), line_of(now)) == LINES[number], (number, recheck)
        assert (listed[number]["landing_before"], listed[number]["landing_now"]) == (before, now), number


def test_a_change_that_landed_in_no_new_run_gets_a_note(walk: Walk) -> None:
    """Finding 5's reference runs never met their change and five new runs do: its two lines say so, and no note."""
    for ran in (walk.text, walk.machine):
        assert said_notes(ran) == NOTES, ran
    assert json_document(walk.machine)["notes"] == NOTES


def test_the_phrases_and_the_exit_code_are_those_of_0_3_11(walk: Walk) -> None:
    document, table = json_document(walk.machine), result_lines(walk.text)[2:7]
    for number, (phrase, before, now) in PHRASES.items():
        one = by_number(document)[number]
        assert (one["phrase"], one["rate_before"], one["rate_now"]) == (
            phrase, pytest.approx(before), pytest.approx(now)), number
        said = phrase if number == 1 else f"still fails, {phrase}"
        assert table[number - 1].split() == [
            str(number), *CONDITIONS[number - 1].split(), *said.split(), f"{before:.3f}", "before", "·", f"{now:.3f}", "now"]
    assert result_lines(walk.text)[0].startswith("rechecked  1 of 5 findings now fails less")
    assert (walk.text.exit, walk.machine.exit, document["passed"]) == (0, 0, True)


def test_trace_is_handed_every_run_of_both_arms_whether_or_not_the_change_landed(walk: Walk) -> None:
    handed = handed_to_trace(walk.traced)
    assert len(handed) == len(CONDITIONS)
    for number, (old, new) in enumerate(handed, start=1):
        reference, made = (stored(walk.proj, HUNT, f"{arm}-{number}") for arm in ("reference", "recheck-1"))
        assert (len(reference), len(made)) == (60, 60), "the hunt's own store lost runs"
        assert (shape(old), shape(new)) == (shape(reference), shape(made)), number


def test_the_landed_table_stands_under_the_outcomes_row_and_the_other_rows_follow(walk: Walk) -> None:
    lines = result_lines(walk.text)
    assert [line.split()[0] for line in lines[1:]] == [
        "condition", *"12345", "outcomes", "when", "1", "now", "2", "now", "3", "now", "4", "now", "5", "now", "gap"]
    assert lines[7].split("ended")[0] == "  outcomes  19 of 300 new runs ", walk.text
    assert lines[8].split() == ["when", "landed"]


def test_the_landed_table_stands_under_the_commands_own_where_no_outcomes_row_is(tmp_path: Path) -> None:
    proj = scripted(tmp_path, [THIRD], orders=3, repeats=3)
    play(proj, ("confirm", "--yes"), ["o."] * 9, ["ooox"] * 9, ["ooox"] * 9)
    ran = play(proj, ("recheck", "--yes", "--check"), ["ooox"] * 9)
    assert [line.split()[0] for line in result_lines(ran)[1:]] == ["condition", "1", "when", "1", "now", "repeats", "gap"]
    assert landed_pairs(ran) == {1: ("in 9 of 9 runs", "in 9 of 9 runs")} and said_notes(ran) == []
