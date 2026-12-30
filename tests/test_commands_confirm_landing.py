"""`confirm` says for each candidate in how many of its runs the change reached the agent.

One stage of six candidates, twelve orders five times each, whose runs are written down beforehand, so that the runs an
arm has, counts, fails and lands are different numbers. What is held:

- the count is the arm's counted runs whose stored record says the change took effect, and nothing else, and it is
  over the counted runs; a run that was not counted is said apart;
- of two changes the run lands where both did, and each one's own count stands beside it;
- a change that landed in no counted run gets a note, whatever the verdict, and one that landed once gets none;
- the verdicts, their numbers and the exit code are the ones Break 0.3.11 gave on the same runs, and Trace is handed
  every run of both arms, landed or not;
- the `landed` table stands under the command's own, or under its `outcomes` row, and every other row follows;
- the document holds the same counts as the words and as the store.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, NamedTuple

import pytest

from tests.commands_spies import spied, spying
from tests.commands_support import CODES, Project, cli, json_document, stored
from tests.landing_support import (
    FIRST, HUNT, SECOND, THIRD, TWO, applied, by_number, counts, landed_table, line_of, play, result_lines, said_notes,
    scripted)
from tests.look_support import Ran

REFUND = "tool:create_refund#1=error"
EITHER = f"{REFUND} + tool:get_invoice#1=timeout"
ONCE = "tool:lookup_order#1=timeout"
CANDIDATES = (SECOND, TWO, THIRD, REFUND, EITHER, ONCE)

NOTHING = ["oi."] * 60
ARMS = (
    # 60 stored, 57 counted, 41 failed, 44 landed, 37 landed and failed; a run that fell over failed, and is counted
    ["oox"] * 30 + ["oo!"] * 7 + ["ox"] * 4 + ["oo."] * 7 + ["o."] * 9 + ["oo?"] * 3,
    # the invoice in 30, the second look-up in 20, both in 10
    ["ioo."] * 10 + ["io."] * 20 + ["oo."] * 10 + ["o."] * 20,
    # every counted run fails and none makes a third look-up; the one that makes it is not counted
    ["oox"] * 59 + ["ooo?"],
    # no refund is sent, and one run fails
    ["o."] * 59 + ["ox"],
    # the refund in 25 and the invoice in the other 35
    ["r."] * 25 + ["i."] * 35,
    # one look-up in sixty runs; 19 runs end in a word the settings do not count as a failure
    ["o."] + ["i."] * 40 + ["if"] * 19,
)
REFERENCES = (["oox"] * 60, ["oox"] * 60)

#: What Break 0.3.11 answers on these runs: the verdict, and how many of the counted runs failed.
VERDICTS = {1: ("confirmed", 41, 57), 2: ("not confirmed", 0, 60), 3: ("confirmed", 59, 59),
            4: ("too small to tell", 1, 60), 5: ("not confirmed", 0, 60), 6: ("not confirmed", 0, 60)}

LINES = {
    1: "in 44 of 57 counted runs · 3 runs not counted",
    2: "together in 10 of 60 runs · tool:get_invoice#1=error in 30, tool:lookup_order#2=error in 20",
    3: "in 0 of 59 counted runs · 1 run not counted",
    4: "in 0 of 60 runs",
    5: "together in 0 of 60 runs · tool:create_refund#1=error in 25, tool:get_invoice#1=timeout in 35",
    6: "in 1 of 60 runs",
}

NOTES = [
    f"candidate 3 ({THIRD}): this change landed in no counted run, so these runs do not show what your agent does "
    "when it lands",
    f"candidate 4 ({REFUND}): this change landed in no run, so these runs do not show what your agent does when it lands",
    f"candidate 5 ({EITHER}): these changes landed together in no run, so these runs do not show what your agent does "
    "when they land together",
]

#: Before Trace compares two runs, the store it was handed is copied, so a test reads what Trace read.
KEEPS_THE_STORE = '''
import sys as _sys
if "fix-check" in _sys.orig_argv:
    import os as _path_os
    import shutil as _shutil
    _words = _sys.orig_argv
    _at = _words.index("fix-check")
    _log(old=_words[_at + 1], new=_words[_at + 2])
    _made = sum(1 for _ in open(_os.environ["BREAK_TEST_SPY_LOG"], encoding="utf-8"))
    _shutil.copytree(_words[_words.index("--store") + 1],
                     _path_os.path.join(_path_os.path.dirname(_os.environ["BREAK_TEST_SPY_LOG"]), f"store-{_made}"))
'''


def handed_to_trace(env: dict[str, str]) -> list[tuple[list[dict[str, Any]], list[dict[str, Any]]]]:
    """Of each comparison Trace was asked for, the rows of its two runs as they were in the store it was handed."""
    from poisson_prove.store import Store

    folder, handed = Path(env["BREAK_TEST_SPY_LOG"]).parent, []
    for number, call in enumerate(spied(env), start=1):
        if call["old"].startswith("probe-"):  # a store of Break's own, made to learn how this Trace answers
            continue
        store = Store(folder / f"store-{number}")
        handed.append(tuple(list(store.read(call[side]).to_dict("records")) for side in ("old", "new")))
    return handed  # type: ignore[return-value]


def shape(rows: list[dict[str, Any]]) -> Counter[Any]:
    """An arm's runs as a bag: which run it was, how it ended, and which of its changes landed."""
    return Counter((row["config"]["case"], row["replicate_index"], row["seed"],
                    row["outcome"] if row["outcome"] in ("ok", "failed") else None, *applied(row)) for row in rows)


class Walk(NamedTuple):
    proj: Project
    text: Ran
    machine: Ran
    traced: dict[str, str]


@pytest.fixture(scope="module")
def walk(tmp_path_factory: pytest.TempPathFactory) -> Walk:
    folder = tmp_path_factory.mktemp("confirm")
    proj = scripted(folder, CANDIDATES)
    env = spying(proj, folder / "spy", KEEPS_THE_STORE)
    text = play(proj, ("confirm", "--yes"), NOTHING, *ARMS, *REFERENCES, **env)
    machine = play(proj, ("confirm", "--json"))
    return Walk(proj, text, machine, env)


def test_the_count_is_the_counted_runs_whose_record_says_the_change_took_effect(walk: Walk) -> None:
    rows = stored(walk.proj, HUNT, "confirm-1")
    counted = [row for row in rows if row["outcome"] in ("ok", "failed")]
    landed = [row for row in counted if all(applied(row))]
    five = (len(rows), len(counted), sum(row["outcome"] == "failed" for row in counted), len(landed),
            sum(row["outcome"] == "failed" for row in landed))
    assert five == (60, 57, 41, 44, 37)
    assert landed_table(walk.text)[1] == LINES[1]
    assert by_number(json_document(walk.machine))[1]["landing"] == {
        "runs": 57, "landed": 44, "not_counted": 3, "changes": [{"change": SECOND, "landed": 44}]}


def test_two_changes_landed_where_both_did_and_each_has_a_count_of_its_own(walk: Walk) -> None:
    assert landed_table(walk.text)[2] == LINES[2]
    assert by_number(json_document(walk.machine))[2]["landing"] == {
        "runs": 60, "landed": 10, "not_counted": 0, "changes": [
            {"change": "tool:get_invoice#1=error", "landed": 30}, {"change": SECOND, "landed": 20}]}


def test_every_line_is_its_arm_in_the_store_and_in_the_document(walk: Walk) -> None:
    listed = by_number(json_document(walk.machine))
    for number, condition in enumerate(CANDIDATES, start=1):
        landing = counts(walk.proj, f"confirm-{number}", condition)
        assert listed[number]["landing"] == landing, number
        assert line_of(landing) == LINES[number], number
    assert landed_table(walk.text) == LINES


def test_a_change_that_landed_in_no_counted_run_gets_a_note_under_every_verdict(walk: Walk) -> None:
    """Candidate 3 is confirmed, 4 too small to tell and 5 not confirmed. Candidate 6 landed once, and has no note."""
    assert {VERDICTS[number][0] for number in (3, 4, 5)} == {"confirmed", "too small to tell", "not confirmed"}
    for ran in (walk.text, walk.machine):
        assert said_notes(ran) == NOTES, ran
    assert json_document(walk.machine)["notes"] == NOTES


def test_the_verdicts_and_the_exit_code_are_those_of_0_3_11(walk: Walk) -> None:
    listed = by_number(json_document(walk.machine))
    table = result_lines(walk.text)[2:8]
    for number, (verdict, failed, counted) in VERDICTS.items():
        assert listed[number]["verdict"] == verdict, number
        assert listed[number]["rate"] == pytest.approx(failed / counted), number
        assert f"  {verdict}  " in table[number - 1] and f"  {failed / counted:.3f}  " in table[number - 1], number
    assert result_lines(walk.text)[0].startswith("confirmed  2 of 6 candidates fail more than the control (0.000)")
    assert (walk.text.exit, walk.machine.exit) == (0, 0)
    assert json_document(walk.machine)["findings"] == [1, 2]


def test_trace_is_handed_every_run_of_both_arms_whether_or_not_the_change_landed(walk: Walk) -> None:
    handed = handed_to_trace(walk.traced)
    assert len(handed) == len(CANDIDATES)
    control = shape(stored(walk.proj, HUNT, "confirm-control"))
    assert sum(control.values()) == 60
    for number, (old, new) in enumerate(handed, start=1):
        arm = stored(walk.proj, HUNT, f"confirm-{number}")
        assert len(arm) == 60, "the hunt's own store lost runs"
        assert shape(old) == control and shape(new) == shape(arm), number


def test_the_landed_table_stands_under_the_outcomes_row_and_the_other_rows_follow(walk: Walk) -> None:
    lines = result_lines(walk.text)
    assert [line.split()[0] for line in lines[1:]] == [
        "condition", *"123456", "outcomes", "landed", *"123456", "wrote", "reference"], walk.text
    assert '19 of 420 runs ended "failed"' in lines[8]


def test_the_landed_table_stands_under_the_commands_own_where_no_outcomes_row_is(tmp_path: Path) -> None:
    proj = scripted(tmp_path, [FIRST], orders=3, repeats=3)
    ran = play(proj, ("confirm", "--yes"), ["o."] * 9, ["ox"] * 9, ["ox"] * 9)
    assert [line.split()[0] for line in result_lines(ran)[1:]] == ["condition", "1", "landed", "1", "wrote", "reference"]
    assert landed_table(ran) == {1: "in 9 of 9 runs"} and said_notes(ran) == []
    machine = cli(proj, "confirm", "--json")
    assert machine.exit == CODES["done"] and json.loads(machine.out)["notes"] == []
