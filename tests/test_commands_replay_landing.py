"""`replay` says of each change of the finding whether it reached the agent in the run just made, and on which call.

One hunt with six findings, whose stored runs all met their changes on a call the test chose, and a replay of one of
them for each thing that can happen. What is held:

- one line for each change, word for word: a change on a tool with the call it landed on first, another with no call,
  and one that did not land; in a finding of one change and of two;
- the run just made is what is read, whatever the stored runs say, and nothing is stored; so too in a fresh clone,
  which holds none of the stored runs;
- a replay that was not counted prints no such line, and its document says what landed all the same;
- the lines stand directly under the table of calls, above `error` and `outcomes`, which are as they were in 0.3.11;
- the document holds the same.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, files_under, json_document, stored
from tests.fixed_support import checkout
from tests.landing_support import (
    HUNT, INVOICE, SECOND, TWO, applied, play, result_lines, said_notes, scripted)
from tests.look_support import Ran, strip

VARIANT = "input:variant"
CURT = "env:tone=curt"
BOTH = f"{CURT} + {VARIANT}"
MIXED = f"{VARIANT} + {SECOND}"
CONDITIONS = (SECOND, TWO, VARIANT, CURT, BOTH, MIXED)
ORDERS = [{"id": "k1", "input": "Where is order 1?", "variants": ["Order 1, where is it?"]},
          {"id": "k2", "input": "Where is order 2?", "variants": ["Order 2, where is it?"]},
          {"id": "k3", "input": "Where is order 3?"}]
CLONED = "this folder holds none of the hunt's runs, so this is the finding's first case on its first seed"


@pytest.fixture(scope="module")
def confirmed(tmp_path_factory: pytest.TempPathFactory) -> tuple[Project, dict[str, bytes]]:
    """The hunt, and its files as `confirm` left them, before any replay."""
    proj = scripted(tmp_path_factory.mktemp("replay"), CONDITIONS, orders=ORDERS, repeats=3, env={"tone": ["curt"]},
                    vary={"inputs": ["variant"]})
    ran = play(proj, ("confirm", "--yes"), ["oi."] * 9, *[["ioox"] * 9] * 12)
    assert ran.out.count("  confirmed  ") == 6, ran
    return proj, files_under(proj.hunt(HUNT))


@pytest.fixture(scope="module")
def desk(confirmed: tuple[Project, dict[str, bytes]]) -> Project:
    return confirmed[0]


def replayed(desk: Project, number: int, does: str, *words: str, exit: str = "done") -> tuple[Ran, list[dict[str, Any]]]:
    """A finding replayed on an agent whose run is `does`, as a person reads it and as a document: the first, and what
    the second says landed. The documents of a replay hold the run it made, so the two runs are the same one twice."""
    text = play(desk, ("replay", str(number), *words), [does], exit=exit)
    document = json_document(play(desk, ("replay", str(number), *words, "--json"), [does], exit=exit))
    assert document["finding"] == number and document["schema"] == "poisson_break.replay-result/1"
    return text, document["landing"]


def under_the_calls(ran: Ran) -> list[str]:
    """What stands under the table of calls."""
    lines = result_lines(ran)
    calls = [at for at, line in enumerate(lines) if re.match(r"  \d+  (lookup_order|get_invoice) ", line)]
    assert calls and calls == list(range(2, 2 + len(calls))), ran
    return lines[calls[-1] + 1:]


def test_a_change_on_a_tool_is_said_with_the_call_it_landed_on_first(desk: Project) -> None:
    ran, landing = replayed(desk, 1, "oox")
    assert under_the_calls(ran) == ["  tool:lookup_order#2=error first landed on call 2 of lookup_order"]
    assert landing == [{"change": SECOND, "landed": True, "call": 2}]
    assert ran.out.startswith("failed  finding 1 on case ")


def test_the_run_just_made_is_read_and_not_the_stored_ones(
        desk: Project, confirmed: tuple[Project, dict[str, bytes]]) -> None:
    """Every stored run of the finding, in the confirm arm and in the reference arm, met the change."""
    for arm in ("confirm-1", "reference-1"):
        assert [applied(row) for row in stored(desk, HUNT, arm)] == [[True]] * 9
    ran, landing = replayed(desk, 1, "o.")
    assert under_the_calls(ran) == ["  tool:lookup_order#2=error did not land in this run"]
    assert landing == [{"change": SECOND, "landed": False, "call": None}]
    assert ran.out.startswith("did not fail  finding 1 on case ") and said_notes(ran) == []
    assert files_under(desk.hunt(HUNT)) == confirmed[1], "a replay stores nothing"


def test_a_fresh_clone_reads_the_run_it_makes(desk: Project, tmp_path: Path) -> None:
    clone = checkout(desk, tmp_path)
    clone.env["BREAK_TEST_SCRIPT"] = str(tmp_path / "script.txt")
    for file in ("script.txt", "runs.jsonl"):
        (tmp_path / file).touch()
    before = files_under(clone.folder)
    for does, said, landing in (
            ("oox", "first landed on call 2 of lookup_order", {"change": SECOND, "landed": True, "call": 2}),
            ("o.", "did not land in this run", {"change": SECOND, "landed": False, "call": None})):
        ran, listed = replayed(clone, 1, does)
        assert under_the_calls(ran) == [f"  {SECOND} {said}"] and listed == [landing]
        assert said_notes(ran) == [CLONED]
    assert files_under(clone.folder) == before


def test_each_of_two_changes_has_a_line(desk: Project) -> None:
    ran, landing = replayed(desk, 2, "oox")
    assert under_the_calls(ran) == ["  tool:get_invoice#1=error did not land in this run",
                                    "  tool:lookup_order#2=error first landed on call 2 of lookup_order"]
    assert landing == [{"change": INVOICE, "landed": False, "call": None}, {"change": SECOND, "landed": True, "call": 2}]


@pytest.mark.parametrize(("number", "case", "lines"), [
    (3, "k1", {VARIANT: True}), (3, "k3", {VARIANT: False}),
    (4, "k3", {CURT: True}),
    (5, "k2", {CURT: True, VARIANT: True}), (5, "k3", {CURT: True, VARIANT: False}),
], ids=["the request, reworded", "a request with no other wording", "a setting", "both", "the setting alone"])
def test_a_change_on_the_request_or_on_a_setting_has_no_call(desk: Project, number: int, case: str,
                                                             lines: dict[str, bool]) -> None:
    ran, landing = replayed(desk, number, "ox", "--case", case)
    assert under_the_calls(ran) == [f"  {name} {'landed' if did else 'did not land in this run'}"
                                    for name, did in lines.items()]
    assert landing == [{"change": name, "landed": did, "call": None} for name, did in lines.items()]
    # what the agent was called with says the same
    seen = desk.runs()[-1]
    written = next(one["input"] for one in ORDERS if one["id"] == case)
    if VARIANT in lines:
        assert (seen["input"] != written) is lines[VARIANT]
    assert (seen["tone"] == "curt") is (CURT in lines)


def test_a_change_on_the_request_stands_beside_one_on_a_tool(desk: Project) -> None:
    ran, landing = replayed(desk, 6, "iooox", "--case", "k1")
    assert under_the_calls(ran) == ["  input:variant landed",
                                    "  tool:lookup_order#2=error first landed on call 2 of lookup_order"]
    assert landing == [{"change": VARIANT, "landed": True, "call": None}, {"change": SECOND, "landed": True, "call": 2}]


def test_a_replay_that_was_not_counted_has_no_line_and_its_document_says_what_landed(desk: Project) -> None:
    for does, landed in (("oo?", {"landed": True, "call": 2}), ("o?", {"landed": False, "call": None})):
        ran, landing = replayed(desk, 1, does, exit="stopped")
        assert "land" not in strip(ran.out) + strip(ran.err), ran
        assert len(result_lines(ran)) == 1 and ran.out.startswith("stopped  "), ran
        assert landing == [{"change": SECOND, **landed}]


def test_the_lines_stand_above_the_error_of_a_run_that_crashed(desk: Project) -> None:
    ran, _ = replayed(desk, 2, "ioo!")
    first, second, error = under_the_calls(ran)
    assert (first, second) == ("  tool:get_invoice#1=error first landed on call 1 of get_invoice",
                               "  tool:lookup_order#2=error first landed on call 2 of lookup_order")
    assert re.fullmatch(r"  error  RuntimeError: the desk fell over \(\S*landing_targets\.py:\d+\)", error), ran


def test_the_lines_stand_above_the_outcomes_row(desk: Project) -> None:
    ran, _ = replayed(desk, 1, "oof")
    line, outcomes = under_the_calls(ran)
    assert line == "  tool:lookup_order#2=error first landed on call 2 of lookup_order"
    assert outcomes == ('  outcomes  1 of 1 run ended "failed", which is counted as no failure; if it is one, set '
                        'outcomes = ["unresolved", "failed"] under [fails] in break.toml and replay it again'), ran
    assert ran.exit == CODES["done"]
