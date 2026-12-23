"""What a rate that has ended says: its numbers, and the one line it prints.

Invariants held here:
- BD.22  Prove's interval is the only one. With Prove's function handing back other ends and another level, the line and
         the numbers are those, and the module works out no interval of its own.
- BD.24  With fewer than five failures there is no low end and no percentage of failures; with fewer than five passes,
         no high end and none either. At five of each there are both.
- BD.26  Every line, to the letter, for 17 sets of counts. Every one names the mix, the first 12 characters of its id and
         the count of cases; every one with a range names its level.
- BD.44  An end is printed to a tenth of a percent, the low one rounded down and the high one up. No rate of up to
         10,000 draws prints "at most 0.0%" or "at least 100.0%".
"""

from __future__ import annotations

import ast
import importlib
import inspect
import re
import sys
from types import SimpleNamespace

import pytest
from poisson_prove import stats

from tests.distribution_support import module, printed_ends, settings_allow, shop, stated

UNDER = 'Under the mix "checkout traffic, November" (a3fbe99379e6), on 12 cases, '
FAILED = UNDER + "the agent failed in "
FEW_FAILURES = "Too few failures to give a rate."
FEW_PASSES = "Too few passes to give a rate."
IN_THEM = "Break, a stand-in or your check failed in them."

LINES: dict[tuple[int, int, int, int], tuple[str, str]] = {
    (14, 200, 0, 200): ("between", FAILED + "14 of 200 runs: 7.0%, with a 95% range of 4.2% to 11.5%."),
    (2, 200, 0, 200): ("at_most", FAILED + f"2 of 200 runs: at most 3.6%, the top of the 95% range. {FEW_FAILURES}"),
    (198, 200, 0, 200): ("at_least", FAILED + "198 of 200 runs: at least 96.4%, the bottom of the 95% range. "
                         + FEW_PASSES),
    (0, 200, 0, 200): ("at_most", FAILED + f"0 of 200 runs: at most 1.9%, the top of the 95% range. {FEW_FAILURES}"),
    (200, 200, 0, 200): ("at_least", FAILED + "200 of 200 runs: at least 98.1%, the bottom of the 95% range. "
                         + FEW_PASSES),
    (5, 50, 0, 50): ("between", FAILED + "5 of 50 runs: 10.0%, with a 95% range of 4.3% to 21.4%."),
    (4, 50, 0, 50): ("at_most", FAILED + f"4 of 50 runs: at most 18.9%, the top of the 95% range. {FEW_FAILURES}"),
    (14, 197, 3, 200): ("between", FAILED + "14 of 197 counted runs, with 3 of 200 not counted: a 95% range of 4.2% to "
                        "13.2%, reading every run not counted as a pass, then as a failure."),
    (2, 197, 3, 200): ("at_most", FAILED + "2 of 197 counted runs, with 3 of 200 not counted: at most 5.8%, the top of "
                       f"the 95% range, reading every run not counted as a failure. {FEW_FAILURES}"),
    (194, 197, 3, 200): ("at_least", FAILED + "194 of 197 counted runs, with 3 of 200 not counted: at least 93.6%, the "
                         f"bottom of the 95% range, reading every run not counted as a pass. {FEW_PASSES}"),
    (0, 180, 20, 200): ("at_most", FAILED + "0 of 180 counted runs, with 20 of 200 not counted: at most 15.0%, the top "
                        f"of the 95% range, reading every run not counted as a failure. {FEW_FAILURES}"),
    (12, 179, 21, 200): ("no_rate", UNDER + "21 of the 200 runs made were not counted, more than a tenth of the 200 "
                         f"planned, so there is no rate. {IN_THEM}"),
    (9, 119, 21, 200): ("no_rate", UNDER + "21 of the 140 runs made were not counted, more than a tenth of the 200 "
                        f"planned, so there is no rate. {IN_THEM}"),
    (0, 0, 21, 200): ("no_rate", UNDER + "21 of the 21 runs made were not counted, more than a tenth of the 200 "
                      f"planned, so there is no rate. {IN_THEM}"),
    (0, 10000, 0, 10000): ("at_most", FAILED + "0 of 10000 runs: at most 0.1%, the top of the 95% range. "
                           + FEW_FAILURES),
    (10000, 10000, 0, 10000): ("at_least", FAILED + "10000 of 10000 runs: at least 99.9%, the bottom of the 95% range. "
                               + FEW_PASSES),
    (5, 10000, 0, 10000): ("between", FAILED + "5 of 10000 runs: 0.1%, with a 95% range of 0.0% to 0.2%."),
    (9995, 10000, 0, 10000): ("between", FAILED + "9995 of 10000 runs: 100.0%, with a 95% range of 99.8% to 100.0%."),
}
EVERY = pytest.mark.parametrize("counts", list(LINES), ids=lambda counts: "-".join(map(str, counts)))


@EVERY
def test_bd26_every_line_is_held_to_the_letter(counts: tuple[int, int, int, int]) -> None:
    shown, line = LINES[counts]
    assert stated(*counts, shop()) == line
    assert module().statement(*counts)["shown"] == shown


@EVERY
def test_bd26_the_line_under_breaks_own_mix_differs_in_the_mix_and_nothing_else(
        counts: tuple[int, int, int, int]) -> None:
    own = module().default(settings_allow())
    line = LINES[counts][1]
    assert stated(*counts, own) == line.replace('the mix "checkout traffic, November" (a3fbe99379e6)',
                                                "Break's stress mix of 89 changes (78602a50203b)")


def test_bd26_with_one_case_the_line_says_one_case() -> None:
    for counts, (_, line) in LINES.items():
        assert stated(*counts, shop(), cases=1) == line.replace("on 12 cases,", "on 1 case,")


@EVERY
def test_bd26_the_numbers_beside_the_line_are_the_counts_and_proves_own(counts: tuple[int, int, int, int]) -> None:
    failed, counted, not_counted, planned = counts
    held, shown = module().statement(*counts), LINES[counts][0]
    low, high = stats.wilson(failed, planned), stats.wilson(failed + not_counted, planned)
    given = shown != "no_rate"
    assert dict(held) == {
        "failed": failed, "counted": counted, "not_counted": not_counted, "draws": planned, "shown": shown,
        "rate": failed / counted if shown == "between" and not not_counted else None,
        "low": low.lo if shown in ("between", "at_least") else None,
        "high": high.hi if shown in ("between", "at_most") else None,
        "level": low.level if given else None, "method": low.method if given else None}


# --- Prove's interval, and no other ---


def test_bd22_the_line_and_the_numbers_are_whatever_proves_interval_hands_back(monkeypatch: pytest.MonkeyPatch) -> None:
    module()
    asked = []

    def other(k: int, n: int) -> SimpleNamespace:
        asked.append((k, n))
        return SimpleNamespace(lo=0.123456, hi=0.654321, level=0.5, method="another")

    monkeypatch.setattr(stats, "wilson", other)
    # a fresh copy of the module, so the way it takes the function in does not matter
    monkeypatch.delitem(sys.modules, "poisson_break.distribution")
    fresh = importlib.import_module("poisson_break.distribution")
    try:
        held = fresh.statement(14, 197, 3, 200)
        assert (held["low"], held["high"], held["level"], held["method"]) == (0.123456, 0.654321, 0.5, "another")
        assert set(asked) == {(14, 200), (17, 200)}
        assert ": a 50% range of 12.3% to 65.5%, reading" in fresh.sentence(held, shop(), cases=12)
        whole = fresh.sentence(fresh.statement(14, 200, 0, 200), shop(), cases=12)
        assert whole.endswith("14 of 200 runs: 7.0%, with a 50% range of 12.3% to 65.5%.")
        few = fresh.sentence(fresh.statement(2, 200, 0, 200), shop(), cases=12)
        assert "at most 65.5%, the top of the 50% range" in few
    finally:
        # the package's own attribute is put back with the module the other tests hold
        monkeypatch.undo()
        sys.modules["poisson_break"].distribution = sys.modules["poisson_break.distribution"]


def test_bd22_the_module_works_out_no_interval_of_its_own() -> None:
    tree = ast.parse(inspect.getsource(module()))
    roots = [node for node in ast.walk(tree) if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow)
             and isinstance(node.right, ast.Constant) and isinstance(node.right.value, float)]
    named = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    named |= {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    numbers = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)
               and isinstance(node.value, float)}
    assert not roots
    assert not named & {"sqrt", "isqrt", "NormalDist", "inv_cdf", "ppf", "norm", "erf", "erfinv"}
    assert not {number for number in numbers if 1.6 < number < 2.6}


# --- one end where there are too few ---


@pytest.mark.parametrize("not_counted", [0, 3])
@pytest.mark.parametrize("planned", [50, 200])
def test_bd24_an_end_needs_five_failures_or_five_passes_under_it(planned: int, not_counted: int) -> None:
    counted = planned - not_counted
    for few in range(5):
        line = stated(few, counted, not_counted, planned, shop())
        assert module().statement(few, counted, not_counted, planned)["low"] is None
        assert re.findall(r"[\d.]+%", line) == [f"{100 * printed_ends(line)[1]:.1f}%", "95%"] and ": at most " in line
        assert line.endswith(FEW_FAILURES)
        line = stated(counted - few, counted, not_counted, planned, shop())
        assert module().statement(counted - few, counted, not_counted, planned)["high"] is None
        assert re.findall(r"[\d.]+%", line) == [f"{100 * printed_ends(line)[0]:.1f}%", "95%"] and ": at least " in line
        assert line.endswith(FEW_PASSES)
    for failed in (5, counted - 5):
        held = module().statement(failed, counted, not_counted, planned)
        assert held["shown"] == "between" and held["low"] is not None and held["high"] is not None
        assert "range of " in stated(failed, counted, not_counted, planned, shop())


# --- rounded outward ---


@pytest.mark.parametrize("counts", [counts for counts, (shown, _) in LINES.items() if shown != "no_rate"],
                         ids=lambda counts: "-".join(map(str, counts)))
def test_bd44_an_end_is_never_rounded_inward(counts: tuple[int, int, int, int]) -> None:
    failed, _, not_counted, planned = counts
    held = module().statement(*counts)
    low, high = printed_ends(stated(*counts, shop()))
    if held["low"] is not None:
        proves = stats.wilson(failed, planned).lo
        assert proves - 0.001 < low <= proves
    if held["high"] is not None:
        proves = stats.wilson(failed + not_counted, planned).hi
        assert proves <= high < proves + 0.001


def test_bd44_no_rate_says_never_or_always() -> None:
    # The high end rises with the failures and the low end falls with the passes, so no failures and no passes are
    # the counts that come nearest to saying it.
    held = shop()
    for planned in range(50, 10_001):
        assert ": at most 0.0%" not in stated(0, planned, 0, planned, held)
        assert ": at least 100.0%" not in stated(planned, planned, 0, planned, held)
    for planned in (50, 200, 9_999, 10_000):
        for few in range(1, 5):
            assert ": at most 0.0%" not in stated(few, planned, 0, planned, held)
            assert ": at least 100.0%" not in stated(planned - few, planned, 0, planned, held)
