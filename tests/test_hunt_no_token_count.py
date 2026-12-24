"""A run that gave no token count is priced, and an agent that gives none stops a hunt that has a cap in dollars.

Held here, on the runs module (#98):

- a run with no count, one side of it only, or something that is not a count, is priced at the dearest run of the hunt
  that gave both, and at least at the side it gave, in the total and in the price of the next run;
- a side priced at 0 needs no count: a run that gave every side with a price above 0 is a counted run, at its known cost;
- while no run's count has cost anything the hunt stops for `no token count` and not for `dollars`: before the run
  after the first that came back without one, or once ten runs have given none;
- a counted run that cost nothing prices nothing, and a hunt whose runs all gave their count goes on;
- a run that crashed or hung is never by itself what stops it, whatever checks the settings leave on;
- every stage holds the cap by the same rule, by every run the hunt has stored;
- with no prices, and with prices and no cap, nothing stops.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import numpy
import pytest

from tests.checks_support import own, own_module
from tests.hunt_support import case, condition, desk, hunt, open_new, rows, settings_for, some_cases, stopped
from tests.test_hunt_stops import PRICED, TOKENS, interrupting_on, pairs, reopened, root

# At PRICED, TOKENS is $0.002 a run.
RUN = 0.002
NO_COUNT = "no token count"


def priced(tmp_path: Path, cases: Any, dollars: float = 9.0, *, target: Any = None, **over: Any) -> Any:
    return open_new(root(tmp_path), target=target, cases=cases, name="priced",
                    search={"control_repeats": 1, **over.pop("search", {})},
                    limits={**PRICED, "dollars": dollars}, **over)


def crashing(n: int, first: int = 1) -> list[dict[str, Any]]:
    return [case(f"x{at}", does="crash", tokens=TOKENS) for at in range(first, first + n)]


def reporting(n: int, tokens: Any = TOKENS) -> list[dict[str, Any]]:
    return [case(f"r{at}", tokens=tokens) for at in range(1, n + 1)]


# ---------------------------------------------------------------------------
# an agent that gives no count
# ---------------------------------------------------------------------------

SILENT = {"none": None, "in only": [1000, None], "out only": [None, 500], "text": ["1000", "500"],
          "text on one side": [1000, "500"], "below nought": [-1, 500], "not finite": [float("inf"), 500],
          "too large for a float": [10**400, 500], "a yes": [True, True]}


@pytest.mark.parametrize("tokens", SILENT.values(), ids=SILENT)
@pytest.mark.parametrize("dollars", [9.0, 0.000001], ids=["under the cap", "past the cap"])
def test_an_agent_that_gives_no_count_stops_after_one_run_and_not_as_a_cap_that_was_reached(
        tmp_path: Path, tokens: Any, dollars: float) -> None:
    target = desk()
    h = priced(tmp_path, some_cases(3, tokens=tokens), dollars, target=target)
    stop = stopped(lambda: hunt().control(h))
    assert (stop.reason, stop.arm, stop.kept) == (NO_COUNT, "priced-control", 1)
    assert target.runs == 1
    said = str(stop)
    assert "gives no token count" in said and "tokens_in" in said and "tokens_out" in said and "\n" not in said
    assert "could pass" not in said
    assert stop.reason in hunt().REASONS


def test_asked_again_it_makes_one_run_and_stops_again(tmp_path: Path) -> None:
    """The first run of an opening is made whatever the stored runs gave: `tests/test_hunt_cap_rule.py`."""
    cases = some_cases(3)
    stopped(lambda: hunt().control(priced(tmp_path, cases)))
    target = desk()
    again = reopened(tmp_path, "priced", target=target, cases=cases, search={"control_repeats": 1},
                     limits={**PRICED, "dollars": 9.0})
    stop = stopped(lambda: hunt().control(again))
    assert (stop.reason, stop.kept, target.runs) == (NO_COUNT, 2, 1)


@pytest.mark.parametrize("kind", [numpy.int64, numpy.int32, numpy.uint16, numpy.float32])
def test_a_count_as_a_number_of_numpys_is_a_count(tmp_path: Path, kind: Any) -> None:
    h = priced(tmp_path, some_cases(2, tokens=[kind(1000), kind(500)]))
    hunt().control(h)
    assert h.budget().dollars_spent == pytest.approx(2 * RUN) and h.budget().no_token_count == 0


# ---------------------------------------------------------------------------
# an agent that crashes or hangs
# ---------------------------------------------------------------------------


def test_an_agent_that_crashed_first_and_then_gave_a_count_goes_on_to_the_end(tmp_path: Path) -> None:
    target = desk()
    h = priced(tmp_path, [*crashing(9), *reporting(2)], target=target)
    hunt().control(h)
    assert target.runs == 11
    assert h.budget().no_token_count == 9
    assert h.budget().dollars_spent == pytest.approx(11 * RUN), "each at the dearest run that gave a count"


def test_ten_runs_that_gave_none_stop_it_and_the_line_says_how_many(tmp_path: Path) -> None:
    target = desk()
    h = priced(tmp_path, crashing(12), target=target)
    stop = stopped(lambda: hunt().control(h))
    assert (stop.reason, stop.kept, target.runs) == (NO_COUNT, 10, 10)
    assert "10 runs" in str(stop) and "could pass" not in str(stop)


def test_a_run_cut_off_at_its_limit_does_not_stop_it(tmp_path: Path) -> None:
    h = priced(tmp_path, [case("slow", nap=5, tokens=TOKENS), *reporting(2)], fails={"run_seconds": 0.2})
    summary = hunt().control(h)
    assert summary.failed == 1 and h.budget().no_token_count == 1
    assert h.budget().dollars_spent == pytest.approx(3 * RUN)


def test_a_crash_is_told_from_a_run_that_came_back_with_the_crash_check_off(tmp_path: Path) -> None:
    """With `crashed` off a run that crashed is stored as `ok`, so its kind does not say the agent never came back."""
    target = desk()
    h = priced(tmp_path, crashing(12), target=target, fails={"checks": ["hung"]})
    stop = stopped(lambda: hunt().control(h))
    assert (stop.reason, stop.kept, target.runs) == (NO_COUNT, 10, 10)
    assert {row["outcome"] for row in rows(h, "control")} == {"ok"}


def test_opened_again_after_every_run_it_stops_where_it_would_have(tmp_path: Path) -> None:
    """Ctrl-C as each opening's second run starts, so each stores one: the stored rows say what the agent did."""
    cases, over = crashing(12), {"fails": {"checks": ["hung"]}}
    h = priced(tmp_path, cases, target=desk(before=interrupting_on(2)), **over)
    for at in range(1, 11):
        if at < 10:
            with pytest.raises(KeyboardInterrupt):
                hunt().control(h)
        else:
            assert stopped(lambda: hunt().control(h)).reason == NO_COUNT  # noqa: B023 - called at once
        assert len(rows(h, "control")) == at
        h = reopened(tmp_path, "priced", target=desk(before=interrupting_on(2)), cases=cases,
                     search={"control_repeats": 1}, limits={**PRICED, "dollars": 9.0}, **over)


def test_runs_break_could_not_count_stop_it_for_that_as_before(tmp_path: Path) -> None:
    h = priced(tmp_path, [case(f"i{at}", does="instrument") for at in range(12)])
    stop = stopped(lambda: hunt().control(h))
    assert (stop.reason, stop.kept) == ("not counted", 10)


# ---------------------------------------------------------------------------
# what a run is priced at
# ---------------------------------------------------------------------------


def test_a_run_that_gave_one_side_costs_at_least_that_side(tmp_path: Path) -> None:
    """$0.002 and $0.006 counted. A thousand in and nothing said of out is priced at the dearest, $0.006; nine thousand
    in is $0.009 by itself."""
    cases = [case("a", tokens=TOKENS), case("b", tokens=[3000, 1500]), case("c", tokens=[1000, None]),
             case("d", tokens=[9000, None])]
    h = priced(tmp_path, cases)
    summary = hunt().control(h)
    assert h.budget().dollars_spent == pytest.approx(0.002 + 0.006 + 0.006 + 0.009)
    assert h.budget().no_token_count == 2
    assert summary.dollars_per_run == pytest.approx(0.004), "the mean of the runs that gave a count"


def test_a_dearer_run_later_raises_what_the_runs_before_it_are_priced_at(tmp_path: Path) -> None:
    h = priced(tmp_path, [case("a", tokens=TOKENS), *crashing(1), case("b", tokens=[3000, 1500])])
    hunt().control(h)
    assert h.budget().dollars_spent == pytest.approx(0.002 + 0.006 + 0.006)


def test_the_cap_is_held_on_the_estimates(tmp_path: Path) -> None:
    """Two runs counted and the rest crashing, at $0.002 each under a cap of $0.009: four runs, and no fifth."""
    target = desk()
    h = priced(tmp_path, [*reporting(2), *crashing(8)], 0.009, target=target)
    stop = stopped(lambda: hunt().control(h))
    assert (stop.reason, stop.kept, target.runs) == ("dollars", 4, 4)


def test_the_next_run_is_priced_at_a_side_dearer_than_any_counted_run(tmp_path: Path) -> None:
    """$0.002 counted and $0.009 known of the next: a third could cost $0.009 again, past a cap of $0.015."""
    target = desk()
    cases = [case("a", tokens=TOKENS), case("d", tokens=[9000, None]), case("e", tokens=TOKENS)]
    stop = stopped(lambda: hunt().control(priced(tmp_path, cases, 0.015, target=target)))
    assert (stop.reason, target.runs) == ("dollars", 2)


@pytest.mark.parametrize("arm", ["confirm-1", "reference-1", "recheck-1-1"])
def test_every_arm_after_the_hunt_holds_the_cap_by_the_runs_the_hunt_stored(tmp_path: Path, arm: str) -> None:
    """The arm holds no run that gave a count: it is priced by the control's. Two of $0.002 leave room for two more."""
    target = desk()
    cases = [*reporting(2), *crashing(4)]
    h = open_new(root(tmp_path), target=target, cases=cases, name="priced", limits={**PRICED, "dollars": 0.009},
                 search={"control_repeats": 1})
    hunt().run_arm(h, "control", ["r1", "r2"], condition(""), repeats=1)
    stop = stopped(lambda: hunt().run_arm(h, arm, ["x1", "x2", "x3", "x4"], condition("input:typos"), repeats=1))
    assert (stop.reason, stop.arm, stop.kept) == ("dollars", f"priced-{arm}", 2)


# ---------------------------------------------------------------------------
# a side priced at 0
# ---------------------------------------------------------------------------

IN_FREE = {"input_per_million": 0.0, "output_per_million": 2.0}
OUT_FREE = {"input_per_million": 1.0, "output_per_million": 0.0}
# Five hundred out at $2.00 a million, or a thousand in at $1.00: $0.001 a run either way.
KNOWN = 0.001
ENOUGH = {"in free, none given": (IN_FREE, [None, 500]), "in free, text given": (IN_FREE, ["1000", 500]),
          "out free, none given": (OUT_FREE, [1000, None]), "out free, text given": (OUT_FREE, [1000, "500"])}


def at_prices(tmp_path: Path, prices: dict[str, float], cases: Any, dollars: float = 9.0, *, target: Any = None,
              opening: Any = open_new) -> Any:
    named = {"target": target, "cases": cases, "search": {"control_repeats": 1},
             "limits": {**prices, "dollars": dollars}}
    if opening is reopened:
        return reopened(tmp_path, "free", **named)
    return open_new(root(tmp_path), name="free", **named)


@pytest.mark.parametrize(("prices", "tokens"), ENOUGH.values(), ids=ENOUGH)
def test_a_run_that_gave_every_side_with_a_price_is_counted_at_its_known_cost(tmp_path: Path, prices: Any,
                                                                             tokens: Any) -> None:
    target = desk()
    h = at_prices(tmp_path, prices, some_cases(12, tokens=tokens), target=target)
    summary = hunt().control(h)
    assert target.runs == 12
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (pytest.approx(12 * KNOWN), 0)
    assert summary.dollars_per_run == pytest.approx(KNOWN)


@pytest.mark.parametrize(("prices", "tokens"), ENOUGH.values(), ids=ENOUGH)
def test_such_a_run_stops_at_the_cap_and_for_the_cap(tmp_path: Path, prices: Any, tokens: Any) -> None:
    target = desk()
    stop = stopped(lambda: hunt().control(at_prices(tmp_path, prices, some_cases(6, tokens=tokens), 0.0035,
                                                    target=target)))
    assert (stop.reason, stop.kept, target.runs) == ("dollars", 3, 3)


def test_such_a_run_prices_the_runs_that_gave_no_count(tmp_path: Path) -> None:
    h = at_prices(tmp_path, IN_FREE, [case("a", tokens=[None, 500]), *crashing(2)])
    hunt().control(h)
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (pytest.approx(3 * KNOWN), 2)


@pytest.mark.parametrize(("prices", "tokens"), [(IN_FREE, [1000, None]), (OUT_FREE, [None, 500]), (IN_FREE, None),
                                                (OUT_FREE, None)],
                         ids=["in free, only in given", "out free, only out given", "in free, none", "out free, none"])
def test_a_run_that_did_not_give_the_side_with_a_price_gave_no_count(tmp_path: Path, prices: Any, tokens: Any) -> None:
    target = desk()
    h = at_prices(tmp_path, prices, some_cases(3, tokens=tokens), target=target)
    stop = stopped(lambda: hunt().control(h))
    assert (stop.reason, target.runs) == (NO_COUNT, 1)
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (None, 1), "its cost is not known to be nothing"


def test_a_hunt_taken_up_at_other_prices_counts_its_stored_runs_by_those(tmp_path: Path) -> None:
    """Stopped with a price on both sides, on with the missing side at 0, and stopped again with its price back: the
    stored rows say what each run gave, and the prices of this opening say whether that is enough."""
    cases = some_cases(4, tokens=[None, 500])
    first = desk()
    h = at_prices(tmp_path, PRICED, cases, target=first)
    assert stopped(lambda: hunt().control(h)).reason == NO_COUNT and first.runs == 1

    second = desk(before=interrupting_on(2))
    h = at_prices(tmp_path, IN_FREE, cases, target=second, opening=reopened)
    with pytest.raises(KeyboardInterrupt):
        hunt().control(h)
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (pytest.approx(2 * KNOWN), 0)

    third = desk()
    h = at_prices(tmp_path, PRICED, cases, target=third, opening=reopened)
    stop = stopped(lambda: hunt().control(h))
    assert (stop.reason, stop.kept, third.runs) == (NO_COUNT, 3, 1), "the one run of this opening, and no other"
    assert "the agent gives no token count" in str(stop), "every run came back, and their rows say so"
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (pytest.approx(3 * KNOWN), 3), "at least"


def test_a_run_that_was_not_counted_says_it_came_back_whatever_the_prices_then(tmp_path: Path,
                                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    """The user's own check broke on a run that gave the one side with a price. Nothing else in its row says that the
    agent came back, and with a price on both sides later that is what stops the hunt: the one run the next opening
    makes falls over, which by itself stops nothing."""
    monkeypatch.setattr(own_module(), "RAISES", RuntimeError("the check broke"))
    cases = [case("back", tokens=[None, 500]), *crashing(1), case("last", tokens=[None, 500])]
    over = {"fails": {"own": own("configured")}}
    h = open_new(root(tmp_path), cases=cases, name="free", search={"control_repeats": 1},
                 limits={**IN_FREE, "dollars": 9.0}, target=desk(before=interrupting_on(2)), **over)
    with pytest.raises(KeyboardInterrupt):
        hunt().control(h)
    assert [row["outcome"] for row in rows(h, "control")] == [None]

    target = desk()
    h = reopened(tmp_path, "free", target=target, cases=cases, search={"control_repeats": 1},
                 limits={**PRICED, "dollars": 9.0}, **over)
    stop = stopped(lambda: hunt().control(h))
    assert (stop.reason, stop.kept, target.runs) == (NO_COUNT, 2, 1)


# ---------------------------------------------------------------------------
# what nobody could price
# ---------------------------------------------------------------------------


def test_a_total_of_runs_nobody_could_price_is_not_nothing(tmp_path: Path) -> None:
    h = priced(tmp_path, crashing(3))
    summary = hunt().control(h)
    assert summary.dollars_per_run is None
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (None, 3)


def test_a_hunt_with_no_run_has_spent_nothing(tmp_path: Path) -> None:
    budget = priced(tmp_path, some_cases(2)).budget()
    assert (budget.dollars_spent, budget.no_token_count) == (0, 0)


def test_with_prices_and_no_cap_nothing_stops_and_the_total_is_unknown(tmp_path: Path) -> None:
    """A settings file with two prices has a cap; settings changed in Python need not."""
    settings = settings_for(root(tmp_path), limits={**PRICED, "dollars": 9.0})
    settings = dataclasses.replace(settings, limits=dataclasses.replace(settings.limits, dollars=None))
    h = open_new(root(tmp_path), settings=settings)
    hunt().control(h)
    assert len(hunt().run_search(h, pairs(3))) == 6
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (None, 12)


def test_with_no_prices_nothing_stops_and_nothing_is_said_of_counts(tmp_path: Path) -> None:
    target = desk()
    h = open_new(root(tmp_path), target=target, cases=crashing(12), search={"control_repeats": 1})
    summary = hunt().control(h)
    assert target.runs == 12 and summary.dollars_per_run is None
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (None, 0)


# ---------------------------------------------------------------------------
# what is stored, and rows an earlier version stored
# ---------------------------------------------------------------------------


def facts(h: Any) -> list[dict[str, Any]]:
    return [row["backend_meta"]["poisson_break"] for row in rows(h, "control")]


def test_a_row_says_whether_the_agent_came_back_only_when_it_gave_no_count(tmp_path: Path) -> None:
    h = priced(tmp_path, [*reporting(1), *crashing(1), case("s", tokens=[1000, None])])
    hunt().control(h)
    held = {row["config"]["case"]: fact for row, fact in zip(rows(h, "control"), facts(h), strict=True)}
    assert held == {"r1": {"tokens_in": 1000.0, "tokens_out": 500.0},
                    "x1": {"tokens_in": None, "tokens_out": None, "came_back": False},
                    "s": {"tokens_in": 1000.0, "tokens_out": None, "came_back": True}}


@pytest.mark.parametrize(("cases", "kept"), [([*some_cases(1), *crashing(2)], 1), (crashing(12), 10)],
                         ids=["silent", "crashing"])
def test_a_row_an_earlier_version_stored_is_read_by_its_kind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                             cases: Any, kept: int) -> None:
    """The one run the next opening makes falls over, so what stops the hunt again is how the earlier rows are read:
    one that came back with no count, or ten that gave none."""
    from poisson_prove.store import Store

    stopped(lambda: hunt().control(priced(tmp_path, cases)))
    read = Store.read

    def earlier(self: Any, run_id: str, *more: Any, **named: Any) -> Any:
        frame = read(self, run_id, *more, **named)
        for held in frame["backend_meta"]:
            assert held["poisson_break"].pop("came_back") in (True, False)
        return frame

    monkeypatch.setattr(Store, "read", earlier)
    target = desk()
    again = reopened(tmp_path, "priced", target=target, cases=cases, search={"control_repeats": 1},
                     limits={**PRICED, "dollars": 9.0})
    stop = stopped(lambda: hunt().control(again))
    assert (stop.reason, stop.kept, target.runs) == (NO_COUNT, kept + 1, 1)


# ---------------------------------------------------------------------------
# a counted run that cost nothing
# ---------------------------------------------------------------------------

#: A run that gave its count, and the count costs nothing: nothing to price another run by.
NOTHING = {"both nought": (PRICED, [0, 0]), "in free, out nought": (IN_FREE, [1000, 0]),
           "in free and not given, out nought": (IN_FREE, [None, 0]), "out free, in nought": (OUT_FREE, [0, 500]),
           "out free and not given, in nought": (OUT_FREE, [0, None])}


@pytest.mark.parametrize(("prices", "tokens"), NOTHING.values(), ids=NOTHING)
def test_a_counted_run_that_cost_nothing_does_not_price_a_run_that_came_back_without_a_count(
        tmp_path: Path, prices: Any, tokens: Any) -> None:
    """One run at $0, then an agent that gives no count: it is stopped after the first run that came back without
    one, as an agent that has never given one is."""
    target = desk()
    h = at_prices(tmp_path, prices, [case("free", tokens=tokens), *some_cases(4)], target=target)
    stop = stopped(lambda: hunt().control(h))
    assert (stop.reason, stop.kept, target.runs) == (NO_COUNT, 2, 2)
    assert "no token count" in str(stop) and "could pass" not in str(stop) and "\n" not in str(stop)
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (None, 1), "not $0.00: one run has no price"


def test_a_counted_run_that_cost_nothing_does_not_price_runs_that_crashed(tmp_path: Path) -> None:
    """One run at $0, then an agent that falls over every time: stopped once ten runs have given none."""
    target = desk()
    h = priced(tmp_path, [case("free", tokens=[0, 0]), *crashing(14)], target=target)
    stop = stopped(lambda: hunt().control(h))
    assert (stop.reason, stop.kept, target.runs) == (NO_COUNT, 11, 11)
    assert "10 " in str(stop) and "could pass" not in str(stop)
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (None, 10)


def test_it_does_not_matter_where_among_the_runs_the_one_that_cost_nothing_is(tmp_path: Path) -> None:
    target = desk()
    cases = [*crashing(3), case("free", tokens=[0, 0]), *crashing(3, first=4), *some_cases(3)]
    stop = stopped(lambda: hunt().control(priced(tmp_path, cases, target=target)))
    assert (stop.reason, stop.kept, target.runs) == (NO_COUNT, 8, 8), "the first that came back without one stops it"


def test_a_hunt_whose_runs_all_cost_nothing_goes_on_to_its_end(tmp_path: Path) -> None:
    """Every run gave its count and none of them cost anything: there is nothing to stop for, under any cap."""
    target = desk()
    h = priced(tmp_path, some_cases(12, tokens=[0, 0]), 0.000001, target=target)
    summary = hunt().control(h)
    assert target.runs == 12 and summary.dollars_per_run == 0
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (0, 0)


def test_once_a_run_has_cost_something_the_runs_with_no_count_are_priced_by_it(tmp_path: Path) -> None:
    """$0, then $0.002, then four runs with no count, two of which came back: each of the four is priced at $0.002."""
    target = desk()
    cases = [case("free", tokens=[0, 0]), *reporting(1), *crashing(2), *some_cases(2)]
    h = priced(tmp_path, cases, target=target)
    hunt().control(h)
    assert target.runs == 6
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (pytest.approx(5 * RUN), 4)


def test_the_cost_of_a_run_is_not_known_from_runs_that_cost_nothing_beside_runs_with_no_count(tmp_path: Path) -> None:
    """The control's cost of a run is what the plan of every later stage is priced by. One run at $0 and three that
    fell over do not make a run cost $0.00."""
    h = priced(tmp_path, [case("free", tokens=[0, 0]), *crashing(3)])
    assert hunt().control(h).dollars_per_run is None
