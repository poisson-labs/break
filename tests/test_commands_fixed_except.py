"""`recheck --fixed --except`: the findings nobody has fixed yet, by number.

An excepted finding is run and shown like any other and turns no build red, whatever is wrong with it. When it no longer
breaks the agent a note says it can come off the line: not where a few runs more failed with the fault, and not where
the fault never landed, for neither shows that it is fixed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.commands_support import Project
from tests.fixed_support import (
    ALWAYS, BREAKS, FIXED, HOLDS, SMALL, agent, checkout, counts, everywhere, finding, gate, hunted, numbered, options, put,
    result_block, screen, table, verdicts)

SKIPS = agent(tools=())


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """Two findings on one tool: an error and a timeout."""
    return hunted(tmp_path_factory.mktemp("two"), findings=2, vary={"tools": ["error", "timeout"]})


@pytest.fixture
def clone(two: Project, tmp_path: Path) -> Project:
    clone = checkout(two, tmp_path / "clone")
    assert numbered(clone) == {"tool:lookup_order#1=error": 1, "tool:lookup_order#1=timeout": 2}
    return clone


def off(number: int, fault: str) -> str:
    return f"finding {number} (tool:lookup_order#1={fault}) no longer breaks the agent: take {number} off --except"


def test_one_not_fixed_yet_is_run_and_shown_and_passes(clone: Project) -> None:
    put(clone, "desk.py", agent(everywhere("lookup_order"), only="timeout"))
    red = gate(clone, exit="check")
    assert verdicts(red) == [HOLDS, BREAKS] and red["sentence"] == "1 of 2 findings breaks the agent", red
    made = len(clone.runs())
    doc = gate(clone, "--except", "2", exit="done")
    assert verdicts(doc) == [HOLDS, BREAKS] and doc["excepted"] == [2] and doc["notes"] == [], doc
    assert doc["sentence"] == "1 of 1 finding stays fixed" and "next" not in doc, doc
    assert finding(doc, 2)["failed"] == finding(doc, 2)["counted"] == len(clone.runs()) - made - 2 * 12 == 12, "it is run"
    ran = screen(clone, "--except", "2", exit="done")
    assert [row[2] for row in table(ran)] == [HOLDS, f"{BREAKS}, excepted"], ran
    assert not any("never fixed?" in line for line in result_block(ran)), ran


def test_the_line_offered_is_the_whole_one(clone: Project) -> None:
    """What is excepted already stays on it, so that the line can be pasted as it is."""
    ran = screen(clone, "--except", "2", exit="check")
    assert "  never fixed?  --except 1,2 passes it until it is" in result_block(ran), ran
    assert gate(clone, "--except", "1", exit="check")["next"] == ["poisson-break replay 2 --hunt desk-1"], "the first one held"
    assert gate(clone, "--except", "1,2", exit="done")["sentence"] == "every finding is excepted, so none was held"
    assert gate(clone, "--except", "2,1", "--strict", exit="done")["excepted"] == [1, 2], "in any order, and under --strict"


def test_one_left_on_by_mistake_is_said(clone: Project) -> None:
    put(clone, "desk.py", FIXED)
    doc = gate(clone, "--except", "1,2", exit="done")
    assert doc["notes"] == [off(1, "error"), off(2, "timeout")], doc
    assert doc["sentence"] == "every finding is excepted, so none was held", doc


def test_it_is_not_said_of_one_that_may_not_be_fixed(clone: Project) -> None:
    put(clone, "desk.py", agent({"lookup_order": {"4821": 1}}))
    small = gate(clone, "--except", "1", "--strict", exit="check")
    assert verdicts(small) == [SMALL, SMALL] and small["notes"] == [], small
    assert small["sentence"] == "1 of 1 finding fails more with the fault, by too few runs to tell", small
    assert verdicts(gate(clone, "--except", "1,2", "--strict", exit="done")) == [SMALL, SMALL]
    (line,) = gate(clone, "--except", "1", exit="done")["next"]
    assert options(line) | {"--yes": None} == {"--yes": None, "--fixed": None, "--except": "1", "--repeats": "8"}, line

    put(clone, "desk.py", SKIPS)
    never = gate(clone, "--except", "1,2", "--strict", exit="done")
    assert verdicts(never) == [HOLDS, HOLDS] and len(never["notes"]) == 2, never
    assert all("landed in no run" in note and "--except" not in note for note in never["notes"]), never


def test_the_fix_out_for_the_one_held_is_red_beside_an_excepted_one(clone: Project) -> None:
    put(clone, "desk.py", agent({"lookup_order": {"4821": ALWAYS}}))
    doc = gate(clone, "--except", "2", exit="check")
    assert verdicts(doc) == [BREAKS, BREAKS] and doc["sentence"] == "1 of 1 finding breaks the agent", doc
    assert counts(doc) == [(4, 12, 0, 12)] * 2, "one is held, so 4 runs of a case are enough"
    assert finding(doc, 2)["adjusted_p"] is None, "and the other is in no correction"
