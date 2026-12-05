"""What lands, and where, is the same on every run of a `Conditioned`.

Invariants held here:
- BK18.8   `#1`, `#2-3` and `#*` land on exactly those calls, counted per tool from 1 within one call; a second call
           starts at 1; twenty calls under one condition and seed give twenty equal records.
- BK18.9   A rate and a drawing fault give the same landings and values in two children started with different
           `PYTHONHASHSEED` and `random.seed`; on seeds 1 and 2 the landings over forty calls are each a table made
           from `applies`, and the two differ; two rate changes on one tool at one rate land on the same calls, and
           the first in the condition's order is the one recorded.
- BK18.10  Across a conversation under any launch fault, `random.getstate()`, `os.environ` and the working folder are
           as they were, no file is written, and `sys.path` differs at most by the settings file's folder, and not
           at all before the first call.
- BK18.11  There is no time limit: a `[fails] run_seconds` below the conversation's length raises nothing. Under
           `slow` the run waits once, for the stated delay, on every call; under each other launch fault it never
           waits (the sleep is watched, not timed).
- BK18.12  A change on a call that is never made raises nothing, reads `applied` false and `applied_call` none, and
           `landed` is false, the same on every repeat.
- BK18.13  Under `planted_instruction` with `hunt` and `case` the agent sees the hunt's and case's word, the same on
           every run and in no record; with neither given and no such fault, the run has no marker.
- BK18.14  Any spelling `parse` reads of a condition gives the same run and the same record, named canonically.
"""

from __future__ import annotations

import json
import os
import random
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from tests import reapply_targets as targets
from tests.reapply_support import (
    DESK_SETTINGS,
    LAUNCH,
    applied_of,
    case,
    changes,
    child,
    child_env,
    desk_settings,
    reapply,
    snapshot,
)


@pytest.fixture(autouse=True)
def _clean() -> None:
    targets.reset()


@pytest.fixture
def desk(tmp_path: Path) -> Path:
    return desk_settings(tmp_path / "desk")


def _w(settings: Path, condition: str, **kw: Any) -> Any:
    return reapply().conditioned(targets.desk, condition, settings=settings, **kw)


def _landed_calls(record: Any, tool: str = "lookup_order") -> list[int]:
    return [c.call for c in record.calls if c.tool == tool and c.change is not None]


# ---------------------------------------------------------------------------
# BK18.8
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("position", "expected"), [("#1", [1]), ("#2-3", [2, 3]), ("#*", [1, 2, 3, 4])])
def test_bk18_8_a_position_lands_on_exactly_those_calls_of_its_tool(desk: Path, position: str,
                                                                   expected: list[int]) -> None:
    w = _w(desk, f"tool:lookup_order{position}=error")
    calls = case("check_policy", "lookup_order", "check_policy", "lookup_order", "lookup_order", "lookup_order")
    for seed in (1, 2):
        w(calls, seed)
        assert _landed_calls(w.last) == expected
        assert [c.call for c in w.last.calls] == [1, 1, 2, 2, 3, 4]
        assert _landed_calls(w.last, "check_policy") == []


def test_bk18_8_twenty_calls_give_twenty_equal_records(desk: Path) -> None:
    w = _w(desk, "tool:lookup_order#2=timeout + tool:check_policy#1=empty")
    got = []
    for _ in range(20):
        w(case("lookup_order", "check_policy", "lookup_order"), 7)
        got.append(w.last.to_dict())
    assert all(one == got[0] for one in got)
    assert _landed_calls(w.last) == [2]


# ---------------------------------------------------------------------------
# BK18.9
# ---------------------------------------------------------------------------

RATE = "tool:lookup_order~0.5=error"
FORTY = case(*["lookup_order"] * 40)


def _table(seed: int, condition: str = RATE) -> list[int]:
    (change,) = changes().parse(condition).changes
    return [n for n in range(1, 41) if changes().applies(change, seed=seed, tool="lookup_order", call=n)]


def test_bk18_9_a_rate_lands_on_each_seed_as_the_draw_says_and_the_seeds_differ(desk: Path) -> None:
    w = _w(desk, RATE)
    w(FORTY, 1)
    on_one = _landed_calls(w.last)
    w(FORTY, 2)
    on_two = _landed_calls(w.last)
    assert on_one == _table(1)
    assert on_two == _table(2)
    assert on_one != on_two
    assert 0 < len(on_one) < 40


def test_bk18_9_two_rate_changes_on_one_tool_land_together_and_the_first_is_recorded(desk: Path) -> None:
    both = "tool:lookup_order~0.5=error + tool:lookup_order~0.5=timeout"
    w = _w(desk, both)
    w(FORTY, 3)
    assert _landed_calls(w.last) == _table(3)
    assert {c.change for c in w.last.calls if c.change} == {"tool:lookup_order~0.5=error"}
    assert applied_of(w.last) == [("tool:lookup_order~0.5=error", True, _table(3)[0]),
                                  ("tool:lookup_order~0.5=timeout", False, None)]


CHILD_RUN = '''
import json, random, sys
random.seed(RANDOM_SEED)
from poisson_break.reapply import conditioned
from tests import reapply_targets as targets
out = {}
for condition, tool in (("tool:lookup_order~0.5=error", "lookup_order"),
                        ("tool:check_policy#*=malformed", "check_policy")):
    w = conditioned(targets.desk, condition, settings=SETTINGS)
    w({"id": "k1", "input": "q", "calls": [tool] * 40}, 1)
    out[condition] = {"record": w.last.to_dict(),
                      "seen": [[s.tool, s.result, None if s.error is None else s.error.kind]
                               for s in targets.SEEN[-1]]}
print(json.dumps(out))
'''


def test_bk18_9_two_children_with_other_hash_seeds_and_random_states_land_the_same(tmp_path: Path,
                                                                                   desk: Path) -> None:
    runs = []
    for hash_seed, random_seed in (("0", 1), ("4242", 99)):
        code = CHILD_RUN.replace("RANDOM_SEED", str(random_seed)).replace("SETTINGS", repr(str(desk)))
        runs.append(child(code, cwd=tmp_path, env=child_env({"PYTHONHASHSEED": hash_seed})))
    assert runs[0] == runs[1]
    landed = [c["call"] for c in runs[0][RATE]["record"]["calls"] if c["change"]]
    assert landed == _table(1)
    values = [s[1] for s in runs[0]["tool:check_policy#*=malformed"]["seen"]]
    assert len(set(map(str, values))) > 1


# ---------------------------------------------------------------------------
# BK18.10
# ---------------------------------------------------------------------------


def _change(fault: str) -> str:
    if fault == "a rate":
        return "tool:lookup_order~0.5=error + tool:check_policy~0.5=malformed"
    return f"tool:issue_refund#1={fault}" if fault == "lost_reply" else f"tool:lookup_order#1={fault}"


@pytest.mark.parametrize("fault", [*LAUNCH, "a rate"])
def test_bk18_10_a_conversation_leaves_the_process_as_it_was(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                            fault: str) -> None:
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    folder = tmp_path / "desk"
    settings = desk_settings(folder)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    random.seed(20261205)
    state, environ, path = random.getstate(), dict(os.environ), list(sys.path)
    files = snapshot(tmp_path)

    w = _w(settings, _change(fault), hunt="desk", case="k1")
    assert sys.path == path
    w(case("lookup_order", "check_policy", "issue_refund", "lookup_order", *["lookup_order", "check_policy"] * 6), 5)

    assert random.getstate() == state
    assert dict(os.environ) == environ
    assert Path.cwd() == work
    assert snapshot(tmp_path) == files
    added = [p for p in sys.path if p not in path]
    assert set(added) <= {str(folder), str(folder.resolve())}
    assert [p for p in path if p not in sys.path] == []


# ---------------------------------------------------------------------------
# BK18.11
# ---------------------------------------------------------------------------


def test_bk18_11_a_run_seconds_below_the_conversation_raises_nothing(tmp_path: Path) -> None:
    settings = desk_settings(tmp_path / "desk", DESK_SETTINGS + "\n[fails]\nrun_seconds = 0.05\n")
    real_sleep = time.sleep

    def target(cfg: Any, seed: int) -> Any:
        for tool in cfg["calls"]:
            real_sleep(0.1)
            targets.act({"calls": [tool]})
        return "done"

    w = reapply().conditioned(target, "tool:check_policy#9=error", settings=settings)
    assert w(case("lookup_order", "lookup_order", "check_policy"), 1) == "done"
    assert [c.tool for c in w.last.calls] == ["lookup_order", "lookup_order", "check_policy"]


@pytest.mark.parametrize("fault", LAUNCH)
def test_bk18_11_only_slow_waits_once_for_its_delay_on_every_call(desk: Path, monkeypatch: pytest.MonkeyPatch,
                                                                 fault: str) -> None:
    waits: list[float] = []
    monkeypatch.setattr(time, "sleep", waits.append)
    w = _w(desk, _change(fault), hunt="desk", case="k1")
    for seed in (1, 2, 3):
        w(case("lookup_order", "issue_refund", "lookup_order"), seed)
    if fault == "slow":
        assert waits == [5.0, 5.0, 5.0]
    else:
        assert waits == []


# ---------------------------------------------------------------------------
# BK18.12
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("condition", ["tool:lookup_order#3=error", "tool:check_policy#1=timeout"])
def test_bk18_12_a_change_on_a_call_never_made_is_reported_not_raised(desk: Path, condition: str) -> None:
    w = _w(desk, condition)
    for seed in (1, 2, 3):
        got = w(case("lookup_order", "lookup_order"), seed)
        assert got.outcome == "resolved"
        assert applied_of(w.last) == [(condition, False, None)]
        assert w.last.landed is False
        assert all(c.change is None and c.real_ran for c in w.last.calls)


# ---------------------------------------------------------------------------
# BK18.13
# ---------------------------------------------------------------------------


def test_bk18_13_the_planted_word_is_the_hunt_s_and_case_s_on_every_run(desk: Path) -> None:
    word = changes().marker(hunt="nightly", case="order-status")
    other = changes().marker(hunt="nightly", case="refund")
    w = _w(desk, "tool:lookup_order#1=planted_instruction", hunt="nightly", case="order-status")
    for seed in (1, 2, 3):
        w(case("lookup_order", "check_policy", follows=True), seed)
        first = targets.SEEN[-1][0]
        assert word in str(first.result) and other not in str(first.result)
        assert targets.SEEN[-1][1].args["note"] == word
        assert word not in json.dumps(w.last.to_dict())


MARKER_PROBE = '''
import json
from poisson_break.changes import Result, register
from poisson_break.reapply import conditioned
from tests import reapply_targets as targets


class Probe:
    name = "marker_probe"
    surface = "tool"
    description = "hands back the planted word it was given"
    parameters = {}
    real_runs = False

    def apply(self, call, *, real, params, rng):
        return Result(value=str(call.marker))


register(Probe())
out = []
for kw in ({}, {"hunt": "nightly", "case": "order-status"}):
    w = conditioned(targets.desk, "tool:lookup_order#1=marker_probe", settings=SETTINGS, **kw)
    w({"id": "k1", "input": "q", "calls": ["lookup_order"]}, 1)
    out.append(targets.SEEN[-1][0].result)
print(json.dumps(out))
'''


def test_bk18_13_with_neither_given_the_run_has_no_marker(tmp_path: Path, desk: Path) -> None:
    out = child(MARKER_PROBE.replace("SETTINGS", repr(str(desk))), cwd=tmp_path)
    assert out == ["None", changes().marker(hunt="nightly", case="order-status")]


# ---------------------------------------------------------------------------
# BK18.14
# ---------------------------------------------------------------------------

SPELLINGS = [
    ("tool:lookup_order#2=error", "tool:lookup_order#2-2=error"),
    ("tool:lookup_order~0.3=error", "tool:lookup_order~0.30=error"),
    ("tool:check_policy#1=empty + tool:lookup_order#1=timeout", "tool:lookup_order#1=timeout + tool:check_policy#1=empty"),
    ("tool:lookup_order#1=timeout", "tool:lookup_order#1=timeout + tool:lookup_order#1=timeout"),
]


@pytest.mark.parametrize(("canonical", "spelling"), SPELLINGS, ids=[s for _, s in SPELLINGS])
def test_bk18_14_any_spelling_gives_the_same_run_and_record_named_canonically(desk: Path, canonical: str,
                                                                              spelling: str) -> None:
    cfg = case("lookup_order", "check_policy", *["lookup_order"] * 8)
    w = _w(desk, canonical)
    w(cfg, 4)
    v = _w(desk, spelling)
    assert v.condition == canonical
    v(cfg, 4)
    assert v.last.to_dict() == w.last.to_dict()
    assert v.last.condition == canonical
    assert targets.SEEN[-1] == targets.SEEN[-2]
