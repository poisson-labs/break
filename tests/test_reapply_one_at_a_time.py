"""One conditioned conversation at a time in a process, and what a record says of calls from threads.

Invariants held here:
- BK18.31  A call of a `Conditioned` from inside its own target, a call of another `Conditioned` from inside it, and a
           call from a second thread while the first is running are each `already running`, with the inner target
           never called; the outer run's record is what it is without them; when the outer call ends a new call is
           taken.
- BK18.32  An agent that calls the named tool from two threads gives a record whose `limits` holds `threads`; the
           same agent on one thread, or one that uses a second thread only for a tool the condition does not name,
           does not.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import pytest

from tests import reapply_targets as targets
from tests.reapply_support import case, desk_settings, reapply

ONE = "tool:lookup_order#1=timeout"
CFG = case("lookup_order", "check_policy", "lookup_order")


@pytest.fixture(autouse=True)
def _clean() -> None:
    targets.reset()


@pytest.fixture
def desk(tmp_path: Path) -> Path:
    return desk_settings(tmp_path / "desk")


def _plain_record(desk: Path) -> Any:
    w = reapply().conditioned(targets.desk, ONE, settings=desk)
    w(CFG, 5)
    return w.last.to_dict()


@pytest.mark.parametrize("inner", ["the same", "another"])
def test_bk18_31_a_call_from_inside_the_target_is_already_running(desk: Path, inner: str) -> None:
    expected = _plain_record(desk)
    targets.reset()
    inner_called: list[int] = []
    refused: list[Any] = []
    other = reapply().conditioned(lambda cfg, seed: inner_called.append(seed), "tool:check_policy#1=error",
                                  settings=desk)
    holder: dict[str, Any] = {}

    def outer_target(cfg: Any, seed: int) -> Any:
        episode = targets.desk(cfg, seed)
        try:
            (holder["w"] if inner == "the same" else other)(cfg, 99)
        except Exception as wrong:
            refused.append(wrong)
        return episode

    w = reapply().conditioned(outer_target, ONE, settings=desk)
    holder["w"] = w
    w(CFG, 5)
    assert [getattr(r, "reason", None) for r in refused] == ["already running"]
    assert inner_called == [] and [seed for _, seed in targets.CALLED] == [5]
    assert w.last.to_dict() == expected
    w(CFG, 5)
    assert w.last.to_dict() == expected
    other(CFG, 6)
    assert inner_called == [6]


def test_bk18_31_a_call_from_a_second_thread_while_one_runs_is_already_running(desk: Path) -> None:
    expected = _plain_record(desk)
    targets.reset()
    started, finish = threading.Event(), threading.Event()
    second_called: list[int] = []

    def outer_target(cfg: Any, seed: int) -> Any:
        episode = targets.desk(cfg, seed)
        started.set()
        finish.wait(10)
        return episode

    w = reapply().conditioned(outer_target, ONE, settings=desk)
    other = reapply().conditioned(lambda cfg, seed: second_called.append(seed), ONE, settings=desk)
    worker = threading.Thread(target=w, args=(CFG, 5))
    worker.start()
    try:
        assert started.wait(10)
        for wrapper in (w, other):
            with pytest.raises(reapply().ReapplyError) as raised:
                wrapper(CFG, 7)
            assert raised.value.reason == "already running"
    finally:
        finish.set()
        worker.join(10)
    assert second_called == []
    assert w.last.to_dict() == expected
    other(CFG, 8)
    assert second_called == [8]


@pytest.mark.parametrize(("threads", "limits"), [("named", ["threads"]), (None, []), ("other", [])],
                         ids=["the named tool from two threads", "one thread", "a second thread for another tool"])
def test_bk18_32_calls_of_the_named_tool_from_two_threads_are_said_in_limits(desk: Path, threads: str | None,
                                                                           limits: list[str]) -> None:
    w = reapply().conditioned(targets.desk, ONE, settings=desk)
    keys = {"threads": threads} if threads else {}
    w(case("lookup_order", "check_policy", **keys), 3)
    assert list(w.last.limits) == limits
    assert w.last.to_dict()["limits"] == limits
    tools = [c.tool for c in w.last.calls]
    if threads == "named":
        assert tools.count("lookup_order") == 2
    if threads == "other":
        assert tools.count("check_policy") == 2
