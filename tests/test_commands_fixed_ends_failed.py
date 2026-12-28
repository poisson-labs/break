"""A run the agent itself ends as "failed" is a failure under `recheck --fixed`, whether `[fails]` lists the word or not.

A finding crashed when it was hunted. Later the retry that fixed it is taken out, and in its place the agent catches the
error and ends the run as "failed", a word no list names. That is a fix taken out, and it is red.

- It holds on both sides. Where the fault alone brings it, the fault breaks the agent. Where every run of a case ends so
  with no fault, the finding is not checked.
- When the build is red, one note says how many runs ended so, of the runs with no fault and of each finding that is
  held. It is not said where a list names the word, or did when the hunt was made: that has its own note.
- Any other word is what `[fails]` makes of it, and `recheck` without `--fixed` counts what it counted.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, json_document
from tests.fixed_support import (
    ALWAYS, BREAKS, FALLS_OVER, FIXED, HOLDS, SMALL, UNCHECKED, agent, checkout, counts, everywhere, finding, gate, hunted,
    put, said_notes, screen, swap, tool_file, verdicts)

BROKEN = everywhere("lookup_order")
CRASHES = {"desk.py": agent(BROKEN, badly=FALLS_OVER), "tools.py": tool_file("lookup_order")}
#: The fix is out, and the error is caught.
CAUGHT = agent(BROKEN, word="failed")
UNRESOLVED = '"outcomes" = ["unresolved"]'

Made = Callable[..., Project]


def note(*ended: str) -> str:
    return f'{" and ".join(ended)} ended "failed", which [fails] does not list and which counts as a failure here'


def sometimes(failed: int, of: int) -> str:
    return f"the agent failed {failed} of {of} runs with no fault"


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Made:
    """The repository whose agent crashed under the fault, hunted once with each list of outcomes."""
    kept: dict[tuple[str, ...], Project] = {}

    def of(*outcomes: str) -> Project:
        if outcomes not in kept:
            kept[outcomes] = hunted(tmp_path_factory.mktemp("made"), CRASHES, fails={"outcomes": list(outcomes)})
        return kept[outcomes]

    return of


@pytest.fixture
def clone(made: Made, tmp_path: Path) -> Project:
    return checkout(made("unresolved"), tmp_path / "clone")


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return hunted(tmp_path_factory.mktemp("two"), CRASHES, findings=2, vary={"tools": ["error", "timeout"]})


@pytest.mark.parametrize("outcomes", [("unresolved",), ()], ids=["another_listed", "none_listed"])
def test_a_catch_in_place_of_the_fix(made: Made, tmp_path: Path, outcomes: tuple[str, ...]) -> None:
    clone = checkout(made(*outcomes), tmp_path / "clone")
    put(clone, "desk.py", CAUGHT)
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [BREAKS] and counts(doc) == [(12, 12, 0, 12)], doc
    assert doc["notes"] == [note("12 of 12 runs of finding 1")] == said_notes(screen(clone, exit="check")), doc

    put(clone, "desk.py", FIXED)
    fixed = gate(clone, exit="done")
    assert verdicts(fixed) == [HOLDS] and fixed["notes"] == [], fixed


def test_it_counts_with_no_fault_too(clone: Project) -> None:
    put(clone, "desk.py", agent(fails_anyway={"4821": 2}, word="failed"))
    green = gate(clone, exit="done")
    assert verdicts(green) == [HOLDS] and counts(green) == [(0, 12, 2, 12)], green
    assert green["notes"] == [sometimes(2, 12)], "the note on the word is for a build that is red"

    put(clone, "desk.py", agent(BROKEN, {"4821": 2}, word="failed"))
    red = gate(clone, exit="check")
    assert verdicts(red) == [BREAKS] and counts(red) == [(12, 12, 2, 12)], red
    assert sorted(red["notes"]) == sorted(
        [note("2 of 12 runs with no fault", "12 of 12 of finding 1"), sometimes(2, 12)]), red


def test_every_run_of_a_case_ends_so_with_no_fault(clone: Project) -> None:
    put(clone, "desk.py", agent(fails_anyway={"4822": ALWAYS}, word="failed"))
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [UNCHECKED] and finding(doc, 1)["why"] == "every run of c4822 failed with no fault (failed 4)", doc
    assert sorted(doc["notes"]) == sorted([note("4 of 12 runs with no fault"), sometimes(4, 12)]), doc
    assert len(clone.runs()) == 12, "none is made with its fault"
    assert gate(clone, "--except", "1", exit="done")["notes"] == [sometimes(4, 12)]


def test_an_agent_that_ends_every_run_so(clone: Project) -> None:
    """Not one that stays fixed because the fault changes nothing."""
    put(clone, "desk.py", agent(end="failed", word="failed"))
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [UNCHECKED] and doc["clean"] == {"failed": 12, "counted": 12} and len(clone.runs()) == 12, doc
    assert sorted(doc["notes"]) == sorted([note("12 of 12 runs with no fault"), sometimes(12, 12)]), doc


def test_a_list_that_names_the_word(clone: Project) -> None:
    """The counts are the same, and there is nothing to say of it."""
    swap(clone, "break.toml", UNRESOLVED, '"outcomes" = ["unresolved", "failed"]')
    put(clone, "desk.py", CAUGHT)
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [BREAKS] and counts(doc) == [(12, 12, 0, 12)] and doc["notes"] == [], doc


def test_a_list_that_named_the_word_when_the_hunt_was_made(made: Made, tmp_path: Path) -> None:
    """One note on the word, and not two."""
    clone = checkout(made("unresolved", "failed"), tmp_path / "clone")
    swap(clone, "break.toml", '"outcomes" = ["unresolved", "failed"]', UNRESOLVED)
    put(clone, "desk.py", CAUGHT)
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [BREAKS] and doc["notes"] == [
        'outcomes "failed" left [fails] after the hunt was made, and still counts as a failure here'], doc


def test_only_the_runs_that_ended_so_are_in_the_note(clone: Project) -> None:
    """One order ends as "failed", and the other two in the word the list names."""
    word = '"failed" if order == "4821" else "unresolved"'
    put(clone, "desk.py", agent(BROKEN, badly=f"return Episode(outcome={word}, t=0.0, horizon=1.0, meta={{}})"))
    doc = gate(clone, exit="check")
    assert counts(doc) == [(12, 12, 0, 12)] and doc["notes"] == [note("4 of 12 runs of finding 1")], doc


def test_an_excepted_finding(two: Project, tmp_path: Path) -> None:
    clone = checkout(two, tmp_path / "clone")
    put(clone, "desk.py", CAUGHT)
    both = gate(clone, exit="check")
    assert verdicts(both) == [BREAKS, BREAKS], both
    assert both["notes"] == [note("15 of 15 runs of finding 1", "15 of 15 of finding 2")], both
    one = gate(clone, "--except", "2", exit="check")
    assert verdicts(one) == [BREAKS, BREAKS] and one["notes"] == [note("12 of 12 runs of finding 1")], "what is held is named"
    none = gate(clone, "--except", "1,2", exit="done")
    assert verdicts(none) == [BREAKS, BREAKS] and none["notes"] == [], none


def test_one_run_that_ends_so_and_strict(clone: Project) -> None:
    put(clone, "desk.py", agent({"lookup_order": {"4822": 1}}, word="failed"))
    doc = gate(clone, exit="done")
    assert verdicts(doc) == [SMALL] and counts(doc) == [(1, 12, 0, 12)] and doc["notes"] == [], doc
    strict = gate(clone, "--strict", exit="check")
    assert verdicts(strict) == [SMALL] and strict["notes"] == [note("1 of 12 runs of finding 1")], strict


def test_a_check_of_the_team_s_own_does_not_pass_it(clone: Project) -> None:
    put(clone, "checks.py", "def ok(run):\n    return None\n")
    swap(clone, "break.toml", '"run_seconds" = 30', '"run_seconds" = 30\n"own" = "checks:ok"')
    put(clone, "desk.py", CAUGHT)
    assert counts(gate(clone, exit="check")) == [(12, 12, 0, 12)]


@pytest.mark.parametrize("word", ["Failed", "failure", "handed_over"])
def test_another_word_is_what_the_list_makes_of_it(clone: Project, word: str) -> None:
    put(clone, "desk.py", agent(BROKEN, word=word))
    doc = gate(clone, exit="done")
    assert verdicts(doc) == [HOLDS] and counts(doc) == [(0, 12, 0, 12)] and doc["notes"] == [], doc


def test_recheck_without_fixed_counts_what_it_counted(tmp_path: Path) -> None:
    made = hunted(tmp_path / "made", CRASHES)
    put(made, "desk.py", CAUGHT)
    ran = cli(made, "recheck", "--yes", "--json")
    (one,) = json_document(ran)["findings"]
    assert ran.exit == CODES["done"] and one["rate_now"] == 0.0 and said_notes(ran) == [], ran
