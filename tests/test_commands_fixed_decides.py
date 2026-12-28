"""When `recheck --fixed` says a finding breaks the agent, and how often it runs each case to be able to say it.

- More runs failed with the fault, and by enough: an agent that fails less with it stays fixed, and `[confirm]` in
  `break.toml` has no part in it. The bar is the finding's own `q`, from its file.
- With several findings the p-values are corrected over those that are held: a finding that is excepted, and one that
  could not be checked, count for nothing there, whether that is known before a run or only after them.
- A case is run as often as `confirm` ran it, and never less often than it takes for one case failing every time to turn
  the build red: 4 times with one finding, 5 up to six, 6 up to twenty-three, 7 from there. `--repeats` sets it by hand.
- Each finding is compared with no fault over its own cases.
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, json_document
from tests.fixed_support import (
    ALWAYS, BREAKS, BROKEN, HOLDS, ORDERS, SMALL, UNCHECKED, agent, at, checkout, counts, everywhere, finding, gate, hunted,
    numbered, plan_block, put, screen, swap, tool_file, verdicts)

EIGHT = tuple(f"t{n}" for n in range(1, 9))
ONE_ORDER = {"4821": ALWAYS}


@pytest.fixture(scope="module")
def one(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """One finding, confirmed on three cases, 3 runs of each."""
    return hunted(tmp_path_factory.mktemp("one"))


@pytest.fixture(scope="module")
def eight(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """Eight tools, and a finding on each; the agent has every fix in."""
    files = {"desk.py": agent(everywhere(*EIGHT), tools=EIGHT), "tools.py": tool_file(*EIGHT)}
    made = hunted(tmp_path_factory.mktemp("eight"), files, findings=8, tools=at(*EIGHT), search={"runs": 200})
    put(made, "desk.py", agent(tools=EIGHT))
    return made


@pytest.fixture
def clone(one: Project, tmp_path: Path) -> Project:
    return checkout(one, tmp_path / "clone")


# ---------------------------------------------------------------------------
# more failures with the fault, by enough
# ---------------------------------------------------------------------------


def test_a_fix_out_for_one_order_of_three_is_red_whatever_confirm_s_table_says(clone: Project) -> None:
    put(clone, "desk.py", agent({"lookup_order": ONE_ORDER}))
    for line in ('"q" = 0.05', '"repeats" = 3', '"max_difference" = 0.2'):
        swap(clone, "break.toml", line, {"q": '"q" = 0.000001', "r": '"repeats" = 1', "m": '"max_difference" = 0.99'}[line[1]])
    doc = gate(clone, exit="check")
    assert doc["sentence"] == "1 of 1 finding breaks the agent" and counts(doc) == [(4, 12, 0, 12)], doc
    one = finding(doc, 1)
    assert one["p"] == one["adjusted_p"] == pytest.approx(2 / 70), doc
    # Trace is asked with the largest difference the hunt was made under, and its command is there to run
    words = shlex.split(one["trace"])
    assert words[:2] == ["poisson-trace", "fix-check"] and words[words.index("--max-mde") + 1] == "0.2", doc
    asked = subprocess.run([sys.executable, "-m", "poisson_trace", *words[1:], "--json"], cwd=clone.folder,
                           capture_output=True, text=True, timeout=60)
    assert json.loads(asked.stdout)["test"]["p"] == pytest.approx(one["p"]), asked


def test_an_agent_that_fails_less_with_the_fault_stays_fixed(clone: Project) -> None:
    """Three runs in four of every order end badly with no fault, and none with it: a large difference, the other way."""
    put(clone, "desk.py", agent(fails_anyway=dict.fromkeys(ORDERS, 3)))
    doc = gate(clone, exit="done")
    assert verdicts(doc) == [HOLDS] and counts(doc) == [(0, 12, 9, 12)], doc
    assert finding(doc, 1)["p"] < 0.05, "the difference is one Trace is sure of"


def test_the_bar_is_the_q_the_finding_was_confirmed_under(clone: Project) -> None:
    """The same runs, p 0.029, against a finding confirmed at 0.05 and at 0.01."""
    put(clone, "desk.py", agent({"lookup_order": ONE_ORDER}))
    assert verdicts(gate(clone, "--repeats", "4", exit="check")) == [BREAKS]
    swap(clone, "break-runs/desk-1/findings/1.toml", "\nq = 0.05\n", "\nq = 0.01\n")
    assert verdicts(gate(clone, "--repeats", "4", exit="done")) == [SMALL]
    assert verdicts(gate(clone, exit="check")) == [BREAKS], "and left to itself it makes the runs that bar needs"


def test_each_finding_has_its_own_bar(tmp_path: Path) -> None:
    """The same runs again for both, p 0.029 before the correction and after it, and one was confirmed at 0.01."""
    clone = checkout(hunted(tmp_path / "made", findings=2, vary={"tools": ["error", "timeout"]}), tmp_path / "clone")
    put(clone, "desk.py", agent({"lookup_order": ONE_ORDER}))
    for strict, wanted in (("1", [SMALL, BREAKS]), ("2", [BREAKS, SMALL])):
        for number in ("1", "2"):
            file = f"break-runs/desk-1/findings/{number}.toml"
            text = (clone.folder / file).read_text(encoding="utf-8")
            put(clone, file, re.sub(r"(?m)^q = .*$", f"q = {0.01 if number == strict else 0.05}", text))
        assert verdicts(gate(clone, "--repeats", "4", exit="check")) == wanted


def test_a_finding_is_compared_over_its_own_cases(tmp_path: Path) -> None:
    """Finding 2 is of two orders. The third, which fails now and then by itself, is no part of what it is held to."""
    made = hunted(tmp_path / "made", findings=2, vary={"tools": ["error", "timeout"]})
    clone = checkout(made, tmp_path / "clone")
    swap(clone, "break-runs/desk-1/findings/2.toml", 'cases = ["c4821", "c4822", "c4823"]', 'cases = ["c4821", "c4822"]')
    put(clone, "desk.py", agent(everywhere("lookup_order"), {"4823": 2}))
    ran = screen(clone, exit="check")
    assert "  runs      40: 15 with no fault, and 10 or 15 with each finding's fault" in plan_block(ran), ran
    doc = gate(clone, exit="check")
    assert counts(doc) == [(15, 15, 2, 15), (10, 10, 0, 10)], doc
    assert doc["clean"] == {"failed": 2, "counted": 15}, doc


def test_shares_are_compared_and_not_counts(tmp_path: Path) -> None:
    """The first finding asks for nine runs of a case, so the runs with no fault are 27, and the second is run 15 times:
    one failure in each is a larger share with the fault."""
    clone = checkout(hunted(tmp_path / "made", findings=2, vary={"tools": ["error", "timeout"]}), tmp_path / "clone")
    swap(clone, "break-runs/desk-1/findings/1.toml", "\nrepeats = 3\n", "\nrepeats = 9\n")
    put(clone, "desk.py", agent({"lookup_order": {"4821": 1}}, {"4822": 1}))
    doc = gate(clone, exit="done")
    assert counts(doc) == [(1, 27, 1, 27), (1, 15, 1, 27)] and verdicts(doc) == [HOLDS, SMALL], doc


# ---------------------------------------------------------------------------
# several findings
# ---------------------------------------------------------------------------


def test_one_order_out_among_eight_findings_is_red(eight: Project, tmp_path: Path) -> None:
    clone = checkout(eight, tmp_path / "clone")
    out = numbered(clone)["tool:t4#1=error"]
    put(clone, "desk.py", agent({"t4": ONE_ORDER}, tools=EIGHT))
    doc = gate(clone, exit="check")
    assert doc["sentence"] == "1 of 8 findings breaks the agent", doc
    assert [one["number"] for one in doc["findings"] if one["verdict"] == BREAKS] == [out], doc
    assert {one["counted"] for one in doc["findings"]} == {18}, doc
    assert doc["next"] == [f"poisson-break replay {out} --hunt desk-1"], doc


def test_the_correction_is_over_the_findings_held(eight: Project, tmp_path: Path) -> None:
    """At 5 runs a case one order gives p 0.0079: too much among eight findings, and enough alone."""
    clone = checkout(eight, tmp_path / "clone")
    out = numbered(clone)["tool:t4#1=error"]
    others = ",".join(str(n) for n in range(1, 9) if n != out)
    put(clone, "desk.py", agent({"t4": ONE_ORDER}, tools=EIGHT))
    doc = gate(clone, "--repeats", "5", exit="done")
    small = finding(doc, out)
    assert small["verdict"] == SMALL and small["p"] == pytest.approx(2 / 252), doc
    assert small["adjusted_p"] == pytest.approx(8 * 2 / 252), doc
    assert sorted(verdicts(doc)) == [HOLDS] * 7 + [SMALL], doc

    alone = gate(clone, "--repeats", "5", "--except", others, exit="check")
    assert alone["sentence"] == "1 of 1 finding breaks the agent", alone
    assert finding(alone, out)["adjusted_p"] == pytest.approx(2 / 252), alone


def test_the_correction_is_prove_s_and_not_one_that_multiplies(eight: Project, tmp_path: Path) -> None:
    """The same small p-value on every one of the eight: corrected by the false discovery rate, each stands."""
    clone = checkout(eight, tmp_path / "clone")
    put(clone, "desk.py", agent({tool: ONE_ORDER for tool in EIGHT}, tools=EIGHT))
    doc = gate(clone, "--repeats", "5", exit="check")
    assert doc["sentence"] == "8 of 8 findings break the agent", doc


@pytest.mark.parametrize("known", ["before a run", "after the runs"])
def test_what_could_not_be_checked_is_left_out_of_the_correction(eight: Project, tmp_path: Path, known: str) -> None:
    """Two of the eight cannot be checked, so 6 are held, and one order's p of 0.0079 is enough at 5 runs a case."""
    clone = checkout(eight, tmp_path / "clone")
    number = numbered(clone)
    out, gone = number["tool:t4#1=error"], [number["tool:t7#1=error"], number["tool:t8#1=error"]]
    put(clone, "desk.py", agent({"t4": ONE_ORDER}, tools=EIGHT))
    if known == "before a run":
        for one in gone:
            (clone.hunt("desk-1") / "findings" / f"{one}.toml").unlink()
    else:
        for tool in ("t7", "t8"):
            swap(clone, "break.toml", f'"{tool}" = {{ "class" = "read", "at" = "tools:{tool}" }}', f'"{tool}" = "read"')
    doc = gate(clone, "--repeats", "5", exit="check")
    assert finding(doc, out)["verdict"] == BREAKS, doc
    assert finding(doc, out)["adjusted_p"] == pytest.approx(6 * 2 / 252), doc
    assert [one["number"] for one in doc["findings"] if one["verdict"] == UNCHECKED] == sorted(gone), doc
    # two reasons, so the first line gives neither
    assert doc["sentence"] == "1 of 8 findings breaks the agent; 2 of 8 findings could not be checked", doc


# ---------------------------------------------------------------------------
# how often each case is run
# ---------------------------------------------------------------------------


def of_many(clone: Project, count: int, **changes: tuple[str, str]) -> Project:
    """The hunt with `count` findings: its one finding's file, once for each call number of the tool."""
    folder = clone.hunt("desk-1") / "findings"
    text = (folder / "1.toml").read_text(encoding="utf-8")
    assert text.count("\nnumber = 1\n") == 1 and text.count("#1=error") == 1, text
    for number in range(1, count + 1):
        (folder / f"{number}.toml").write_text(
            text.replace("\nnumber = 1\n", f"\nnumber = {number}\n").replace("#1=error", f"#{number}=error"), encoding="utf-8")
    return clone


def planned(clone: Project, *words: str) -> int:
    """How many runs the plan is for, on the three cases, and that nothing is run for it."""
    ran = cli(clone, "recheck", "--fixed", "--dry-run", "--json", *words)
    assert ran.exit == CODES["done"] and clone.runs() == [], ran
    doc = json_document(ran)
    assert doc["schema"] == "poisson_break.fixed-plan/1" and doc["estimate"] == f"{doc['runs']} runs", ran
    return int(doc["runs"])


@pytest.mark.parametrize("held, times", [(1, 4), (2, 5), (6, 5), (7, 6), (23, 6), (24, 7)])
def test_how_often_a_case_is_run_by_the_findings_held(clone: Project, held: int, times: int) -> None:
    assert planned(of_many(clone, held)) == 3 * times * (held + 1)


def test_the_excepted_and_the_unchecked_are_not_in_that_count(clone: Project) -> None:
    of_many(clone, 7)
    assert planned(clone, "--except", "3") == 3 * 5 * 8, "an excepted finding is run, and six are held"
    swap(clone, "break-runs/desk-1/findings/3.toml", '"c4823"]', '"c4829"]')
    assert planned(clone) == 3 * 5 * 7, "one that cannot be checked is not run, and six are held"


def test_a_case_is_run_as_often_as_confirm_ran_it_where_that_is_more(clone: Project) -> None:
    file = "break-runs/desk-1/findings/1.toml"
    swap(clone, file, "\nrepeats = 3\n", "\nrepeats = 9\n")
    assert planned(clone) == 3 * 9 * 2
    swap(clone, file, "\nrepeats = 9\n", "\nrepeats = 3\n")
    swap(clone, file, "\nq = 0.05\n", "\nq = 0.01\n")
    assert planned(clone) == 3 * 5 * 2, "a finding confirmed under a stricter q needs more"
    swap(clone, file, "\nq = 0.01\n", "\nq = 0.2\n")
    assert planned(clone) == 3 * 4 * 2, "and one under a looser q no less: Trace itself is sure at 0.05 and not before"


@pytest.mark.parametrize("times", [2, 11])
def test_repeats_sets_it_by_hand_up_or_down(clone: Project, times: int) -> None:
    assert planned(clone, "--repeats", str(times)) == 3 * times * 2
    put(clone, "desk.py", BROKEN)
    doc = gate(clone, "--repeats", str(times), exit="check")
    assert counts(doc) == [(3 * times, 3 * times, 0, 3 * times)] and len(clone.runs()) == 3 * times * 2, doc
