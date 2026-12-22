"""The timer that cuts a run off at its limit leaves the program's signals as it found them.

Held here, on the main thread of a program that has `SIGALRM`: after a run the handler of `SIGALRM` and the
program's own timer are what they were, whatever the limit and whenever the alarm goes off: with a limit longer
than the system's timer holds; when the alarm goes off as the run is being left; when the program's own alarm goes
off as the run starts; and when the timer cannot be set at all. An alarm is set off at one line of the timer's code
by tracing it, which is where a real one can land.
"""

from __future__ import annotations

import inspect
import signal
import sys
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from poisson_break import hunt as hunt_module
from poisson_break.hunt import RunOutOfTime

pytestmark = pytest.mark.skipif(
    not (hasattr(signal, "setitimer") and hasattr(signal, "SIGALRM"))
    or threading.current_thread() is not threading.main_thread(),
    reason="the timer works on the main thread of a program with SIGALRM")

CutOff = hunt_module._CutOff


@pytest.fixture(autouse=True)
def program() -> Iterator[list[float]]:
    """A program with its own handler of the alarm and no timer running; what its handler saw."""
    seen: list[float] = []

    def mine(signum: int, frame: Any) -> None:
        seen.append(time.monotonic())

    before = signal.signal(signal.SIGALRM, mine)
    signal.setitimer(signal.ITIMER_REAL, 0)
    try:
        yield seen
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def at_line(method: str, text: str, then: Callable[[], None]) -> Callable[..., Any]:
    """A trace function that calls `then` once, as the line of `_CutOff.<method>` holding `text` is reached."""
    source, first = inspect.getsourcelines(getattr(CutOff, method))
    line = first + next(place for place, held in enumerate(source) if text in held)
    done: list[bool] = []

    def local(frame: Any, event: str, arg: Any) -> Any:
        if event == "line" and frame.f_lineno == line and not done:
            done.append(True)
            then()
        return local

    def tracer(frame: Any, event: str, arg: Any) -> Any:
        return local if frame.f_code is getattr(CutOff, method).__code__ else None

    return tracer


def traced(tracer: Callable[..., Any], call: Callable[[], Any]) -> Any:
    sys.settrace(tracer)
    try:
        return call()
    finally:
        sys.settrace(None)


def as_found(seen: list[float]) -> None:
    handler = signal.getsignal(signal.SIGALRM)
    assert getattr(handler, "__name__", "") == "mine", f"the program's handler is not back: {handler!r}"
    assert signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0), "a timer is left running"


@pytest.mark.parametrize("seconds", [1e20, 1e9, 1.7e308, float("inf")])
def test_a_limit_longer_than_the_timer_holds_still_runs_and_leaves_nothing(program: list[float],
                                                                          seconds: float) -> None:
    with CutOff(seconds):
        ran = True
    assert ran
    as_found(program)


def test_a_run_past_its_limit_is_still_cut_off(program: list[float]) -> None:
    with pytest.raises(RunOutOfTime), CutOff(0.05):
        time.sleep(5)
    as_found(program)
    assert program == []


@pytest.mark.parametrize("line", ["if not self._on", "self._put_back()"])
def test_an_alarm_that_goes_off_as_the_run_is_left_raises_nothing_and_leaves_nothing(program: list[float],
                                                                                    line: str) -> None:
    cut = CutOff(30)
    cut.__enter__()

    def late() -> None:
        cut._due = time.monotonic() - 1  # the limit passed just as the run ended
        signal.raise_signal(signal.SIGALRM)

    traced(at_line("__exit__", line, late), lambda: cut.__exit__(None, None, None))
    as_found(program)
    time.sleep(1.2)  # the alarm asked for again a second later is not left behind either
    as_found(program)
    assert program == []


@pytest.mark.parametrize("line", ["self._started = time.monotonic()", "self._due = ",
                                  "self._pending = signal.setitimer(signal.ITIMER_REAL, 0)"])
def test_the_programs_own_alarm_going_off_as_a_run_starts_reaches_the_program(program: list[float],
                                                                             line: str) -> None:
    signal.setitimer(signal.ITIMER_REAL, 20.0, 7.0)
    cut = CutOff(30)
    traced(at_line("__enter__", line, lambda: signal.raise_signal(signal.SIGALRM)), cut.__enter__)
    assert len(program) == 1, "the program's alarm reached the program's handler"
    cut.__exit__(None, None, None)
    left, every = signal.getitimer(signal.ITIMER_REAL)
    assert 19.0 < left <= 20.0 and every == 7.0, "the program's timer is given back, with its interval"
    assert getattr(signal.getsignal(signal.SIGALRM), "__name__", "") == "mine"


def test_the_programs_timer_runs_on_after_a_run(program: list[float]) -> None:
    signal.setitimer(signal.ITIMER_REAL, 20.0, 7.0)
    with CutOff(30):
        time.sleep(0.05)
    left, every = signal.getitimer(signal.ITIMER_REAL)
    assert 19.0 < left < 20.0 and every == 7.0


def test_a_timer_that_cannot_be_set_leaves_the_programs_signals_as_they_were(program: list[float],
                                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    signal.setitimer(signal.ITIMER_REAL, 20.0, 7.0)
    real = signal.setitimer

    def refusing(which: int, seconds: float, interval: float = 0.0) -> tuple[float, float]:
        if seconds == 30:
            raise OSError("the timer cannot be set")
        return real(which, seconds, interval)

    monkeypatch.setattr(signal, "setitimer", refusing)
    with pytest.raises(OSError, match="cannot be set"):
        CutOff(30).__enter__()
    monkeypatch.undo()
    left, every = signal.getitimer(signal.ITIMER_REAL)
    assert 19.0 < left <= 20.0 and every == 7.0
    assert getattr(signal.getsignal(signal.SIGALRM), "__name__", "") == "mine"
