"""The whole rule of the cap in dollars: what the runs a hunt has stored gave, against what its next run does.

A hunt is opened with no prices, so that its first runs are stored whatever they gave, and stopped. It is then opened
again with prices and a cap, on an agent that may have been mended since, and left to run. What it does next follows
from the stored runs alone, and from whether this opening has made a run yet:

| The stored runs, at the prices now | The next run |
|---|---|
| none | made, under any cap |
| one gave its count and cost something | made while the total and the dearest run stay under the cap; each run with no count is in the total at the dearest counted run, and at least at the side it gave |
| every one gave its count, and none cost anything | made, under any cap |
| none has cost anything, some gave no count: fewer than ten, and none of those came back | made |
| none has cost anything, and one came back with no count or ten gave none, and this opening has made a run | not made: stopped for `no token count` |
| the same, and this opening has made no run yet | made, once: the hunt is then judged again with that run among the stored |

So after a stop for no token count the same command makes one run. An agent mended to give its count goes on, the
stored runs priced by the new one; an agent that still gives none is stopped again after that one run.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.hunt_support import case, condition, desk, entry, hunt, open_new, stopped
from tests.test_hunt_stops import PRICED, TOKENS, interrupting_on, reopened, root

RUN = 0.002  # TOKENS at PRICED
NO_COUNT = "no token count"

C, Z, S, X = "a count", "a count that costs nothing", "came back with none", "crashed"
GIVES: dict[str, dict[str, Any]] = {C: {"tokens": TOKENS}, Z: {"tokens": [0, 0]}, S: {},
                                    X: {"does": "crash", "tokens": TOKENS}}


def cases_of(stored: list[str], rest: list[str]) -> list[dict[str, Any]]:
    return ([case(f"s{at}", **GIVES[what]) for at, what in enumerate(stored, start=1)]
            + [case(f"r{at}", **GIVES[what]) for at, what in enumerate(rest, start=1)])


def stored_then_opened(tmp_path: Path, stored: list[str], rest: list[str], dollars: float = 9.0, *,
                       then: list[str] | None = None) -> tuple[Any, Any]:
    """A hunt whose control holds one run of each of `stored`, made with no prices, opened again with prices and a
    cap. `then`, when given, is what the cases not yet run give by now, in place of `rest`: the agent was mended, or
    broke. Handed back with the target of the second opening."""
    first = cases_of(stored, rest)
    made = open_new(root(tmp_path), name="priced", cases=first, search={"control_repeats": 1},
                    target=desk(before=interrupting_on(len(stored) + 1)))
    if rest:
        with pytest.raises(KeyboardInterrupt):
            hunt().control(made)
    else:
        hunt().control(made)
    target = desk()
    again = reopened(tmp_path, "priced", target=target, cases=cases_of(stored, rest if then is None else then),
                     search={"control_repeats": 1}, limits={**PRICED, "dollars": dollars})
    return again, target


def ending(h: Any) -> str | None:
    """The reason the control stops for, or `None` when it runs to its end."""
    try:
        hunt().control(h)
    except hunt().HuntStopped as stop:
        return str(stop.reason)
    return None


#: stored, what the rest give, the cap, then: the reason it stops for, and how many runs the opening made.
TABLE: dict[str, tuple[list[str], list[str], float, str | None, int]] = {
    "a run that cost something: on, under the cap": ([C, C], [C, C], 9.0, None, 2),
    "a run that cost something: stopped at the cap": ([C, C], [C, C], 0.005, "dollars", 0),
    "it prices the runs with no count: on": ([C, X, S], [S, X, C], 9.0, None, 3),
    "it prices the runs with no count: stopped at the cap by the estimates": ([C, X, S], [C], 0.007, "dollars", 0),
    "every run counted at nothing: on, under any cap": ([Z, Z], [Z, Z], 0.000001, None, 2),
    "crashed only, fewer than ten: on until the tenth": ([X] * 3, [X] * 9, 9.0, NO_COUNT, 7),
    "crashed only, fewer than ten, then a count: on": ([X] * 3, [C, C], 9.0, None, 2),
    "one came back with none, and it is mended: on": ([S], [C, C, C], 9.0, None, 3),
    "one came back with none, and it still gives none: one run": ([S], [S, S, S], 9.0, NO_COUNT, 1),
    "one came back with none, and now it crashes: one run, not ten": ([S], [X, X, X], 9.0, NO_COUNT, 1),
    "one came back with none, and now its count costs nothing: one run": ([S], [Z, Z, Z], 9.0, NO_COUNT, 1),
    "one came back with none, mended, the estimates past the cap: one run": ([S], [C, C, C], 0.005, "dollars", 1),
    "ten crashed, and it is mended: on": ([X] * 10, [C, C], 9.0, None, 2),
    "ten crashed, and it still crashes: one run": ([X] * 10, [X, X, X], 9.0, NO_COUNT, 1),
    "one at nothing and one back with none, and it is mended: on": ([Z, S], [C, C], 9.0, None, 2),
    "one at nothing and one back with none, and it still gives none: one run": ([Z, S], [S, S], 9.0, NO_COUNT, 1),
}


@pytest.mark.parametrize("row", TABLE)
def test_what_the_stored_runs_gave_decides_the_next_run(tmp_path: Path, row: str) -> None:
    stored, rest, dollars, reason, made = TABLE[row]
    h, target = stored_then_opened(tmp_path, stored, rest, dollars)
    assert (ending(h), target.runs) == (reason, made)


def test_a_hunt_with_no_run_makes_its_first_under_any_cap(tmp_path: Path) -> None:
    target = desk()
    h = open_new(root(tmp_path), name="priced", cases=cases_of([], [C, C]), search={"control_repeats": 1},
                 limits={**PRICED, "dollars": 0.000001}, target=target)
    assert (ending(h), target.runs) == ("dollars", 1)


def test_a_mended_agent_prices_the_runs_stored_before_it(tmp_path: Path) -> None:
    """One run came back with no count; the three after it cost $0.002 each. All four are in the total, the first as
    an estimate."""
    h, _ = stored_then_opened(tmp_path, [S], [S, S, S], then=[C, C, C])
    assert ending(h) is None
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (pytest.approx(4 * RUN), 1)


def test_a_hunt_stopped_for_no_count_and_taken_up_by_a_mended_agent_goes_on(tmp_path: Path) -> None:
    """Stopped under the cap itself, after the one run that came back with no count, and not by a test's hand."""
    silent, mended = cases_of([], [S, S, S]), cases_of([], [C, C, C])
    named = {"search": {"control_repeats": 1}, "limits": {**PRICED, "dollars": 9.0}}
    first = stopped(lambda: hunt().control(open_new(root(tmp_path), name="priced", cases=silent, **named)))
    assert (first.reason, first.kept) == (NO_COUNT, 1)
    assert "start a new hunt" not in str(first) and "go on with this one" in str(first)

    target = desk()
    again = reopened(tmp_path, "priced", target=target, cases=mended, **named)
    assert (ending(again), target.runs) == (None, 2)
    assert (again.budget().dollars_spent, again.budget().no_token_count) == (pytest.approx(3 * RUN), 1)


def test_an_agent_that_still_gives_none_gets_one_run_for_each_time_the_hunt_is_opened(tmp_path: Path) -> None:
    named = {"cases": cases_of([], [S] * 5), "search": {"control_repeats": 1},
             "limits": {**PRICED, "dollars": 9.0}}
    stopped(lambda: hunt().control(open_new(root(tmp_path), name="priced", **named)))
    for kept in (2, 3):
        target = desk()
        stop = stopped(lambda: hunt().control(reopened(tmp_path, "priced", target=target, **named)))  # noqa: B023
        assert (stop.reason, stop.kept, target.runs) == (NO_COUNT, kept, 1)


def test_the_one_run_is_for_the_opening_and_not_for_each_stage(tmp_path: Path) -> None:
    """The control's last run is the one run this opening makes, and it gives no count. The stage has no run left to
    stop before, so it ends; the next stage of the same opening stops before its first."""
    h, target = stored_then_opened(tmp_path, [S, S], [S])
    assert ending(h) is None and target.runs == 1
    stop = stopped(lambda: hunt().run_arm(h, "confirm-1", ["s1", "s2"], condition("input:typos"), repeats=1))
    assert (stop.reason, stop.kept, target.runs) == (NO_COUNT, 0, 1)


@pytest.mark.parametrize("arm", ["search", "confirm-1", "reference-1", "recheck-1-1"])
def test_every_stage_after_the_control_makes_one_run_and_judges_by_it(tmp_path: Path, arm: str) -> None:
    """The hunt's control holds only runs that came back with no count: it was made before the prices were set. The
    agent gives its count by now, so the stage that comes next runs to its end."""
    h, target = stored_then_opened(tmp_path, [S, S, S], [], then=[])
    for held in h.cases:
        held["tokens"] = TOKENS
    ids = ["s1", "s2", "s3"]
    if arm == "search":
        assert len(hunt().run_search(h, [entry("input:typos", ids)])) == 3
    else:
        assert len(hunt().run_arm(h, arm, ids, condition("input:typos"), repeats=1)) == 3
    assert target.runs == 3
    assert (h.budget().dollars_spent, h.budget().no_token_count) == (pytest.approx(6 * RUN), 3)


@pytest.mark.parametrize("arm", ["search", "confirm-1", "recheck-1-1"])
def test_every_stage_after_the_control_stops_after_one_run_that_gave_none(tmp_path: Path, arm: str) -> None:
    h, target = stored_then_opened(tmp_path, [S, S, S], [], then=[])
    ids = ["s1", "s2", "s3"]
    if arm == "search":
        stop = stopped(lambda: hunt().run_search(h, [entry("input:typos", ids)]))
    else:
        stop = stopped(lambda: hunt().run_arm(h, arm, ids, condition("input:typos"), repeats=1))
    assert (stop.reason, stop.kept, target.runs) == (NO_COUNT, 1, 1)
