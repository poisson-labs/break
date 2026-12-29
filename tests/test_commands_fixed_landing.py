"""What `recheck --fixed` says of an agent that fails with no fault, and of a fault that never lands, and what `--strict`
makes of the second and of a small step.

- A case that failed every run with no fault cannot show what a fault does: its finding is not checked, and no run is
  made for it. One run fewer and it is an agent that fails now and then: a note with the count, and the comparison.
- A fault that landed in no run shows nothing: green, with a note that says so. Two changes that never land in the same
  run are such a fault. It is not said of a finding that was not run.
- Under `--strict` a finding passes only where its fault landed and the agent did not fail once more with it.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from tests.commands_support import Project
from tests.fixed_support import (
    ALWAYS, BREAKS, FALLS_OVER, HOLDS, ORDERS, SMALL, UNCHECKED, agent, at, checkout, counts, everywhere, finding, gate, hunted,
    options, put, result_block, screen, swap, tool_file, verdicts)

ONE, TWO = "break-runs/desk-1/findings/1.toml", "break-runs/desk-1/findings/2.toml"
WHOLE = 'cases = ["c4821", "c4822", "c4823"]'


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """Two findings, the first of order 4821 and the second of the other two."""
    made = hunted(tmp_path_factory.mktemp("two"), findings=2, vary={"tools": ["error", "timeout"]})
    swap(made, ONE, WHOLE, 'cases = ["c4821"]')
    swap(made, TWO, WHOLE, 'cases = ["c4822", "c4823"]')
    return made


@pytest.fixture(scope="module")
def one(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return hunted(tmp_path_factory.mktemp("one"))


def nowhere(number: int, condition: str = "tool:lookup_order#1=error") -> str:
    return (f"finding {number} ({condition}): the fault landed in no run, so these runs do not show what your agent does "
            "when it lands")


# ---------------------------------------------------------------------------
# an agent that fails with no fault
# ---------------------------------------------------------------------------


def test_a_case_that_failed_every_run_with_no_fault(two: Project, tmp_path: Path) -> None:
    clone = checkout(two, tmp_path / "clone")
    put(clone, "desk.py", agent(fails_anyway={"4822": ALWAYS}, badly=FALLS_OVER))
    doc = gate(clone, exit="check")
    why = "every run of c4822 failed with no fault (crashed 5)"
    assert verdicts(doc) == [HOLDS, UNCHECKED] and finding(doc, 2)["why"] == why, doc
    assert doc["sentence"] == f"1 of 2 findings could not be checked: {why}", doc
    assert doc["clean"] == {"failed": 5, "counted": 15} and len(clone.runs()) == 15 + 5, "none is made with its fault"
    assert finding(doc, 2)["counted"] is None and finding(doc, 2)["p"] is None, doc
    assert not any("landed" in note for note in doc["notes"]) and "next" not in doc, doc
    assert f"  not checked  2 tool:lookup_order#1=timeout: {why}" in result_block(screen(clone, exit="check"))
    excepted = gate(clone, "--except", "2", exit="done")  # one is held, so each case is run 4 times
    assert finding(excepted, 2)["why"] == why.replace("5", "4"), excepted


def test_one_run_fewer_is_a_note_and_the_comparison(two: Project, tmp_path: Path) -> None:
    clone = checkout(two, tmp_path / "clone")
    put(clone, "desk.py", agent(fails_anyway={"4822": 4}))
    doc = gate(clone, exit="done")
    assert verdicts(doc) == [HOLDS, HOLDS] and counts(doc) == [(0, 5, 0, 5), (0, 10, 4, 10)], doc
    assert doc["notes"] == ["the agent failed 4 of 15 runs with no fault"], doc
    put(clone, "desk.py", agent({"lookup_order": {"4821": ALWAYS}}, {"4822": 4}))
    red = gate(clone, exit="check")
    assert verdicts(red) == [BREAKS, HOLDS] and red["notes"] == doc["notes"], red


def test_an_agent_that_is_down_costs_one_set_of_runs(one: Project, tmp_path: Path) -> None:
    clone = checkout(one, tmp_path / "clone")
    put(clone, "desk.py", agent(everywhere("lookup_order"), dict.fromkeys(("4821", "4822", "4823"), ALWAYS)))
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [UNCHECKED] and len(clone.runs()) == 12, doc
    assert all(order in finding(doc, 1)["why"] for order in ("c4821", "c4822", "c4823")), doc


# ---------------------------------------------------------------------------
# a fault that never lands
# ---------------------------------------------------------------------------


def test_the_fault_landed_in_no_run(one: Project, tmp_path: Path) -> None:
    clone = checkout(one, tmp_path / "clone")
    put(clone, "desk.py", agent(tools=()))
    doc = gate(clone, exit="done")
    assert verdicts(doc) == [HOLDS] and finding(doc, 1)["landed"] == 0 and doc["notes"] == [nowhere(1)], doc
    assert doc["sentence"] == "1 of 1 finding stays fixed", doc
    strict = gate(clone, "--strict", exit="check")
    assert strict["sentence"] == "the fault of 1 of 1 finding landed in no run" and strict["notes"] == [nowhere(1)], strict
    assert verdicts(strict) == [HOLDS], "the phrase is the same, and --strict asks for more"
    assert gate(clone, "--strict", "--except", "1", exit="done")["notes"] == [nowhere(1)]


def test_one_run_it_landed_in_is_enough(one: Project, tmp_path: Path) -> None:
    clone = checkout(one, tmp_path / "clone")
    once = 'getattr(tools, tool)(order) if order == "4823" and SEEN.total() % 4 == 0 else None'
    put(clone, "desk.py", agent(look=once))
    doc = gate(clone, "--strict", exit="done")
    assert 0 < finding(doc, 1)["landed"] < 4 and doc["notes"] == [], doc


def test_two_changes_that_never_land_together(tmp_path: Path) -> None:
    tools = ("check_policy", "lookup_order")
    made = hunted(tmp_path / "made", {"desk.py": agent(everywhere("lookup_order"), tools=tools), "tools.py": tool_file(*tools)},
                  tools=at(*tools))
    clone = checkout(made, tmp_path / "clone")
    pair = "tool:check_policy#1=error + tool:lookup_order#1=error"
    swap(clone, ONE, '"tool:lookup_order#1=error"', f'"{pair}"')
    each = 'getattr(tools, tool)(order) if (tool == "lookup_order") == (order == "4821") else None'
    put(clone, "desk.py", agent(tools=tools, look=each))
    apart = gate(clone, exit="done")
    assert finding(apart, 1)["landed"] == 0 and apart["notes"] == [nowhere(1, pair)], apart
    assert gate(clone, "--strict", exit="check")["sentence"] == "the fault of 1 of 1 finding landed in no run"
    # half of the fault is enough to break this one: the counts say so, and the note stands beside them
    put(clone, "desk.py", agent(everywhere("lookup_order"), tools=tools, look=each))
    broken = gate(clone, exit="check")
    assert verdicts(broken) == [BREAKS] and broken["notes"] == [nowhere(1, pair)], broken


# ---------------------------------------------------------------------------
# a small step, and --strict
# ---------------------------------------------------------------------------


def test_one_failure_more_passes_and_not_under_strict(one: Project, tmp_path: Path) -> None:
    clone = checkout(one, tmp_path / "clone")
    put(clone, "desk.py", agent({"lookup_order": {"4822": 1}}))
    doc = gate(clone, exit="done")
    assert verdicts(doc) == [SMALL] and counts(doc) == [(1, 12, 0, 12)] and doc["notes"] == [], doc
    assert "too few runs to tell" in doc["sentence"] and "stays fixed" not in doc["sentence"], doc
    assert [options(line) | {"--yes": None} for line in doc["next"]] == \
        [{"--yes": None, "--fixed": None, "--repeats": "8"}], doc

    strict = gate(clone, "--strict", exit="check")
    assert strict["sentence"] == "1 of 1 finding fails more with the fault, by too few runs to tell", strict
    assert [options(line) | {"--yes": None} for line in strict["next"]] == \
        [{"--yes": None, "--fixed": None, "--strict": None, "--repeats": "8"}], strict


@pytest.mark.parametrize("without", [1, 2])
def test_strict_asks_for_no_more_failures_than_with_no_fault(one: Project, tmp_path: Path, without: int) -> None:
    clone = checkout(one, tmp_path / "clone")
    put(clone, "desk.py", agent({"lookup_order": {"4822": 1}}, {"4821": without}))
    doc = gate(clone, "--strict", exit="done")
    assert verdicts(doc) == [HOLDS] and counts(doc) == [(1, 12, without, 12)], doc


def test_a_step_that_trace_calls_no_difference_is_still_too_few_runs(one: Project, tmp_path: Path) -> None:
    """An agent that fails half of its runs by itself, and one more with the fault: Trace has the runs to say there is no
    significant difference. The agent failed more all the same."""
    clone = checkout(one, tmp_path / "clone")
    put(clone, "desk.py", agent({"lookup_order": {"4821": 21, "4822": 20, "4823": 20}}, dict.fromkeys(ORDERS, 20)))
    doc = gate(clone, "--repeats", "40", exit="done")
    asked = subprocess.run([sys.executable, "-m", "poisson_trace", *shlex.split(finding(doc, 1)["trace"])[1:], "--json"],
                           cwd=clone.folder, capture_output=True, text=True, timeout=60)
    assert json.loads(asked.stdout)["verdict"] == "no significant difference", asked
    assert verdicts(doc) == [SMALL] and counts(doc) == [(61, 120, 60, 120)], doc
    assert gate(clone, "--repeats", "40", "--strict", exit="check")["passed"] is False


def test_a_larger_share_and_not_a_larger_count(two: Project, tmp_path: Path) -> None:
    """The second finding's runs with no fault are of its own two cases, so nothing here compares unlike counts."""
    clone = checkout(two, tmp_path / "clone")
    put(clone, "desk.py", agent({"lookup_order": {"4822": 1}}, {"4821": 3}))
    doc = gate(clone, "--strict", exit="check")
    assert verdicts(doc) == [HOLDS, SMALL] and counts(doc) == [(0, 5, 3, 5), (1, 10, 0, 10)], doc
    assert doc["sentence"] == "1 of 2 findings fails more with the fault, by too few runs to tell", doc
