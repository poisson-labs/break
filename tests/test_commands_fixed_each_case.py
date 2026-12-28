"""`recheck --fixed` asks of each case what it asks of a whole set: did its runs count, and did the agent work at all?

- **Runs that did not count.** More than one in ten of a whole set stops the gate. Ten cases at four runs of each hide a
  whole case under that, so the same is asked of every case, on both sides: every finding that has the case is
  `not checked`, with the case, how many of its runs and the last reason. The findings without it are checked as ever.
- **An agent that is down.** A case in which the agent handed nothing back in any run with no fault says nothing of a
  fix, whether or not `[fails]` lists a crash.
- **An excepted finding** whose runs cannot be counted is `not checked, excepted`, and stops nothing.
- **More** is one thing: a finding's runs are compared case by case, so a run that did not count in a case that often
  fails does not make a share larger or smaller.

The desk here reads a script: for each order, and for no fault and each fault, what its runs do one after another, the last
again for every run after it.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cli, files_under, json_document, project
from tests.fixed_support import (
    BREAKS, HOLDS, SMALL, UNCHECKED, at, checkout, counts, finding, gate, hunt, orders, plan_block, put, result_block,
    screen, swap, tool_file, verdicts)

TEN = tuple(str(number) for number in range(4821, 4831))
LAST = "c4830"
ERROR, TIMEOUT = "tool:lookup_order#1=error", "tool:lookup_order#1=timeout"

_DESK = '''\
"""An order desk that does in each run what its script says."""

import json
import os
from collections import Counter

import tools
from poisson_prove import Episode

SCRIPT = {}
ENDS = {".": "resolved", "F": "unresolved", "?": "unread"}
SEEN = Counter()


def desk(cfg, seed):
    order, hit = cfg["input"], "none"
    with open(os.environ["BREAK_TEST_RUNS_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps({"order": order}) + "\\n")
    try:
        tools.lookup_order(order)
    except Exception as wrong:
        hit = "timeout" if "imeout" in type(wrong).__name__ + str(getattr(wrong, "kind", "")) else "error"
    script = SCRIPT.get((order, hit), ".")
    does = script[min(SEEN[order, hit], len(script) - 1)]
    SEEN[order, hit] += 1
    if does == "!":
        raise ConnectionError("the model could not be reached")
    return Episode(outcome=ENDS[does], t=1.0, horizon=1.0, meta={})
'''

#: The team's own check, which cannot read a run that ended "unread": no such run is counted.
_CHECK = """\
def ok(run):
    if run.outcome == "unread":
        raise KeyError("amount")
"""


def desk(script: Mapping[tuple[str, str], str]) -> str:
    """`.` ends well, `F` ends as a failure, `?` cannot be counted, and `!` crashes."""
    return _DESK.replace("SCRIPT = {}", f"SCRIPT = {dict(script)!r}")


def broken(wanted: tuple[str, ...]) -> str:
    return desk({(order, fault): "F" for order in wanted for fault in ("error", "timeout")})


def made(folder: Path, wanted: tuple[str, ...], findings: int, **settings: Any) -> Project:
    faults = ["error", "timeout"][:findings]
    proj = project(folder, orders(*wanted), **{
        "entry": "desk:desk", "tools": at("lookup_order"), "vary": {"tools": faults},
        "search": {"control_repeats": 2, "runs": 90}, **settings})
    put(proj, "desk.py", broken(wanted))
    put(proj, "tools.py", tool_file("lookup_order"))
    return hunt(proj, findings)


def judged_by_a_check(clone: Project) -> None:
    put(clone, "checks.py", _CHECK)
    swap(clone, "break.toml", '"run_seconds" = 30', '"run_seconds" = 30\n"own" = "checks:ok"')


@pytest.fixture(scope="module")
def ten(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """One finding of ten orders."""
    return made(tmp_path_factory.mktemp("ten"), TEN, 1)


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """An error and a timeout, each a finding of ten orders."""
    return made(tmp_path_factory.mktemp("two"), TEN, 2)


@pytest.fixture
def one(ten: Project, tmp_path: Path) -> Project:
    clone = checkout(ten, tmp_path / "clone")
    judged_by_a_check(clone)
    return clone


@pytest.fixture
def both(two: Project, tmp_path: Path) -> Project:
    clone = checkout(two, tmp_path / "clone")
    judged_by_a_check(clone)
    return clone


def of(clone: Project, number: int, *wanted: str) -> None:
    """The finding is of these cases alone."""
    listed = ", ".join(f'"c{order}"' for order in TEN)
    swap(clone, f"break-runs/desk-1/findings/{number}.toml", f"cases = [{listed}]",
         "cases = [" + ", ".join(f'"c{order}"' for order in wanted) + "]")


# ---------------------------------------------------------------------------
# runs that did not count
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("script", "lost"), [("?", 4), (".?", 3), ("...?", 1)], ids=["all", "all_but_one", "one"])
def test_a_case_whose_runs_with_the_fault_did_not_count(one: Project, script: str, lost: int) -> None:
    """The fix is out for the last order alone, and the check cannot read what the desk hands back there: 36 runs that
    went well say nothing of it."""
    put(one, "desk.py", desk({("4830", "error"): script}))
    why = f"{lost} of the 4 runs of {LAST} with {ERROR} could not be counted (the last: your check raised KeyError: 'amount')"
    for strict in ((), ("--strict",)):
        doc = gate(one, *strict, exit="check")
        held = finding(doc, 1)
        assert verdicts(doc) == [UNCHECKED] and held["why"] == why, doc
        assert doc["sentence"] == f"1 of 1 finding could not be checked: {why}" and "next" not in doc, doc
        assert counts(doc) == [(0, 40 - lost, 0, 40)], doc
        assert (held["p"], held["adjusted_p"], held["trace"]) == (None, None, None), "it is compared with nothing"


@pytest.mark.parametrize(("script", "lost"), [("?", 4), ("?.", 1)], ids=["all", "one"])
def test_a_case_whose_runs_with_no_fault_did_not_count(one: Project, script: str, lost: int) -> None:
    put(one, "desk.py", desk({("4830", "none"): script, ("4830", "error"): "F"}))
    doc = gate(one, exit="check")
    assert finding(doc, 1)["why"] == (
        f"{lost} of the 4 runs of {LAST} with no fault could not be counted (the last: your check raised KeyError: 'amount')"), doc
    assert doc["clean"] == {"failed": 0, "counted": 40 - lost} and counts(doc) == [(None,) * 4], doc
    assert len(one.runs()) == 40, "nothing to compare its fault with, so no run is made with it"


def test_the_reason_is_kept_in_no_file(one: Project) -> None:
    """It can hold what the agent read, so it is shown and nothing more."""
    put(one, "checks.py", _CHECK.replace('KeyError("amount")', 'KeyError("zanzi".ljust(6, "b") + "ar")'))
    put(one, "desk.py", desk({("4830", "error"): "?"}))
    assert "'zanzibar'" in finding(gate(one, exit="check"), 1)["why"]
    assert [name for folder in (one.folder, one.home) for name, held in files_under(folder).items() if b"zanzibar" in held] == []


def test_two_findings_that_share_the_case(both: Project) -> None:
    """Lost with no fault, it is lost for both; lost with one fault, for that finding alone; and a finding of other cases
    is checked whichever it is."""
    put(both, "desk.py", desk({("4830", "none"): "?"}))
    doc = gate(both, exit="check")
    assert verdicts(doc) == [UNCHECKED, UNCHECKED] and len({one["why"] for one in doc["findings"]}) == 1, doc
    assert doc["sentence"].startswith(f"2 of 2 findings could not be checked: 5 of the 5 runs of {LAST} with no fault "), doc

    put(both, "desk.py", desk({("4830", "error"): "?"}))
    assert verdicts(gate(both, "--repeats", "4", exit="check")) == [UNCHECKED, HOLDS]

    of(both, 2, *TEN[:9])
    put(both, "desk.py", desk({("4830", "none"): "?", ("4821", "timeout"): "F"}))
    doc = gate(both, exit="check")
    assert verdicts(doc) == [UNCHECKED, BREAKS] and doc["next"] == ["poisson-break replay 2 --hunt desk-1"], doc


def test_each_reason_is_of_its_own_finding_s_case(both: Project) -> None:
    put(both, "checks.py", _CHECK.replace('KeyError("amount")', "KeyError(run.case.id)"))
    of(both, 1, *TEN[:9])
    of(both, 2, *TEN[1:])
    put(both, "desk.py", desk({("4821", "none"): "?.", ("4830", "none"): "?."}))
    doc = gate(both, "--repeats", "4", exit="check")
    assert [one["why"] for one in doc["findings"]] == [
        f"1 of the 4 runs of {case} with no fault could not be counted (the last: your check raised KeyError: '{case}')"
        for case in ("c4821", LAST)], doc


def test_two_cases_that_lost_runs_are_both_named(one: Project) -> None:
    put(one, "desk.py", desk({("4822", "error"): "?.", ("4830", "error"): "??."}))
    assert finding(gate(one, exit="check"), 1)["why"].startswith(
        f"1 of the 4 runs of c4822 and 2 of the 4 runs of {LAST} with {ERROR} could not be counted (the last: "), "both"


def test_an_excepted_finding_that_lost_a_case_is_green(one: Project) -> None:
    put(one, "desk.py", desk({("4830", "error"): "?"}))
    doc = gate(one, "--except", "1", exit="done")
    assert verdicts(doc) == [UNCHECKED] and doc["sentence"] == "every finding is excepted, so none was held", doc


# ---------------------------------------------------------------------------
# an agent that is down
# ---------------------------------------------------------------------------


def without_a_crash(clone: Project) -> None:
    """`[fails]` names the checks it wants, and a crash is not among them."""
    swap(clone, "break.toml", '"outcomes" = ["unresolved"]', '"outcomes" = ["unresolved"]\n"checks" = ["wrong"]')


@pytest.fixture(scope="module")
def no_crash(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """Two findings of a hunt that never counted a crash."""
    return made(tmp_path_factory.mktemp("no_crash"), TEN[:3], 2, fails={"checks": ["wrong"]})


DOWN = {(order, hit): "!" for order in TEN for hit in ("none", "error", "timeout")}


def test_an_agent_that_is_down_is_not_green(no_crash: Project, tmp_path: Path) -> None:
    """As with no key for its model."""
    clone = checkout(no_crash, tmp_path / "clone")
    put(clone, "desk.py", desk(DOWN))
    doc = gate(clone, exit="check")
    why = "every run of c4821, c4822 and c4823 failed with no fault (crashed or hung 15)"
    assert [one["why"] for one in doc["findings"]] == [why, why], doc
    assert counts(doc) == [(None,) * 4] * 2 and len(clone.runs()) == 15, "no run is made with a fault"
    assert verdicts(gate(clone, "--except", "1,2", exit="done")) == [UNCHECKED] * 2


def test_an_agent_that_is_down_on_one_case(no_crash: Project, tmp_path: Path) -> None:
    clone = checkout(no_crash, tmp_path / "clone")
    swap(clone, "break-runs/desk-1/findings/2.toml", '"c4822", "c4823"]', '"c4822"]')
    put(clone, "desk.py", desk({key: "!" for key in DOWN if key[0] == "4823"}))
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [UNCHECKED, HOLDS], doc
    assert finding(doc, 1)["why"] == "every run of c4823 failed with no fault (crashed or hung 5)", doc


def test_a_case_that_fails_and_crashes_in_turn(no_crash: Project, tmp_path: Path) -> None:
    """No run of it went well, so its fault can make nothing worse there."""
    clone = checkout(no_crash, tmp_path / "clone")
    put(clone, "desk.py", desk({("4823", "none"): "F!F!F"}))
    assert finding(gate(clone, exit="check"), 1)["why"] == (
        "every run of c4823 failed with no fault (failed 3, crashed or hung 2)")


def test_a_run_that_is_cut_off_is_as_a_crash(no_crash: Project, tmp_path: Path) -> None:
    clone = checkout(no_crash, tmp_path / "clone")
    swap(clone, "break.toml", '"run_seconds" = 30', '"run_seconds" = 0.05')
    put(clone, "desk.py", _DESK.replace('raise ConnectionError("the model could not be reached")', "time.sleep(5)")
        .replace("import os\n", "import os\nimport time\n").replace("SCRIPT = {}", "SCRIPT = {('4823', 'none'): '!'}"))
    assert finding(gate(clone, exit="check"), 1)["why"] == (
        "every run of c4823 failed with no fault (crashed or hung 5)")


def test_a_crash_that_is_not_counted_goes_by_the_settings_in_every_other_place(no_crash: Project, tmp_path: Path) -> None:
    """With the fault it is no failure, as `[fails]` says; with no fault it is enough that one run of the case went well."""
    clone = checkout(no_crash, tmp_path / "clone")
    put(clone, "desk.py", desk({("4821", "error"): "!", ("4822", "none"): "!!!!."}))
    doc = gate(clone, exit="done")
    assert verdicts(doc) == [HOLDS, HOLDS] and counts(doc) == [(0, 15, 0, 15)] * 2, doc


# ---------------------------------------------------------------------------
# an excepted finding whose runs cannot be counted
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("wanted", [TEN, TEN[:1]], ids=["stops_on_the_way", "stops_at_the_end"])
def test_an_excepted_finding_that_cannot_be_counted_stops_nothing(both: Project, wanted: tuple[str, ...]) -> None:
    if wanted != TEN:
        of(both, 1, *wanted)
    put(both, "desk.py", desk({(order, "error"): "?" for order in TEN}))
    doc = gate(both, "--except", "1", exit="done")
    first = finding(doc, 1)
    assert verdicts(doc) == [UNCHECKED, HOLDS] and doc["sentence"] == "1 of 1 finding stays fixed", doc
    assert first["why"].endswith(f"runs with {ERROR} could not be counted (the last: your check raised KeyError: 'amount')"), doc
    assert finding(doc, 2)["counted"] == finding(doc, 2)["counted_clean"] == 40, "at the four runs one finding takes"
    said = result_block(screen(both, "--except", "1", exit="done"))
    assert any(line.startswith(f"  not checked, excepted  1 {ERROR}: ") for line in said), said

    # held, it stops the gate, and so do the runs with no fault, whoever is excepted
    for script, words in (({(order, "error"): "?" for order in TEN}, ()),
                          ({(order, "none"): "?" for order in TEN}, ("--except", "1,2"))):
        put(both, "desk.py", desk(script))
        ran = cli(both, "recheck", "--yes", "--fixed", *words, "--json")
        assert ran.exit == CODES["stopped"] and "could not be counted" in json_document(ran)["sentence"], ran


def test_the_other_findings_are_still_checked_and_can_be_red(both: Project) -> None:
    put(both, "desk.py", desk({**{(order, "error"): "?" for order in TEN}, ("4830", "timeout"): "F"}))
    doc = gate(both, "--except", "1", exit="check")
    assert verdicts(doc) == [UNCHECKED, BREAKS] and doc["sentence"] == "1 of 1 finding breaks the agent", doc


@pytest.mark.parametrize(("excepted", "dollars", "made"), [("1", 0.05, 50), ("2", 0.09, 90)], ids=["first", "last"])
def test_a_cap_met_in_an_excepted_finding_s_runs_stops_it(both: Project, excepted: str, dollars: float, made: int) -> None:
    """At $0.001 a run, 40 runs with no fault and 40 of each finding. The last one has no other after it to meet the cap."""
    priced = f'"hours" = 2\n"dollars" = {dollars}\n"input_per_million" = 1.0\n"output_per_million" = 1.0'
    swap(both, "break.toml", '"hours" = 2', priced)
    put(both, "desk.py", _DESK.replace("meta={}", 'meta={"tokens_in": 500, "tokens_out": 500}'))
    ran = cli(both, "recheck", "--yes", "--fixed", "--except", excepted, "--json")
    doc = json_document(ran)
    assert ran.exit == CODES["stopped"] and doc["reason"] == "dollars" and made - 10 < len(both.runs()) <= made, ran


# ---------------------------------------------------------------------------
# what "more" is
# ---------------------------------------------------------------------------


@pytest.fixture
def three(no_crash: Project, tmp_path: Path) -> Project:
    clone = checkout(no_crash, tmp_path / "clone")
    judged_by_a_check(clone)
    return clone


def test_a_larger_share_of_every_case_is_more_where_the_sum_is_the_same(three: Project) -> None:
    """One order fails 6 of 10 runs with no fault, and 6 of the 9 that counted with it. Another lost a run with no fault,
    so both sums are 6 of 29. Case by case the fault does more."""
    put(three, "desk.py", desk({("4821", "none"): "FFFFFF.", ("4821", "error"): "FFFFFF?.", ("4822", "none"): "?."}))
    doc = gate(three, "--except", "2", "--repeats", "10", exit="done")
    assert counts(doc)[0] == (6, 29, 6, 29) and verdicts(doc)[0] == SMALL, doc


def test_a_larger_sum_is_not_more_where_no_case_fails_more(three: Project) -> None:
    """Both orders that often fail lost a run with no fault that would have gone well, and the third one a run with it."""
    put(three, "desk.py", desk({
        ("4821", "none"): "FFFFFFFF?.", ("4822", "none"): "FFFFFFFF.?", ("4821", "error"): "FFFFFFFFF.",
        ("4822", "error"): "FFFFFFFF.", ("4823", "error"): "?."}))
    doc = gate(three, "--except", "2", "--repeats", "10", "--strict", exit="done")
    assert counts(doc)[0] == (17, 29, 16, 28) and 17 * 28 > 16 * 29 and verdicts(doc)[0] == HOLDS, doc


# ---------------------------------------------------------------------------
# what a person sees
# ---------------------------------------------------------------------------


def test_the_screen(both: Project) -> None:
    put(both, "desk.py", desk({("4830", "error"): "?"}))
    ran = screen(both, "--repeats", "4", exit="check")
    assert plan_block(ran)[0].startswith("plan  check that 2 findings stay fixed"), ran
    why = f"4 of the 4 runs of {LAST} with {ERROR} could not be counted (the last: your check raised KeyError: 'amount')"
    assert result_block(ran) == [
        f"failed  1 of 2 findings could not be checked: {why}",
        "     condition                    verdict      failed with the fault  failed without",
        f"  1  {ERROR}    not checked  0 of 36                0 of 40",
        f"  2  {TIMEOUT}  stays fixed  0 of 40                0 of 40",
        f"  not checked  1 {ERROR}: {why}"], ran
