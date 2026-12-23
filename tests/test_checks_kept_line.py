"""The two lines of a run that was not counted: `error`, which a stored run keeps, and `shown`, which a terminal shows.

`error` names an error, or what was handed over, by its type. `shown` is the same line with the text. The hunts that
hold no file with the text are in `test_commands_text_not_kept.py`; this file holds each line Break writes from what a
run held that a hunt of a plain target does not reach, and what an `InstrumentError` of somebody else's says.
"""

from __future__ import annotations

from collections.abc import Callable
from types import ModuleType
from typing import Any

import pytest

from tests.apply_support import apply
from tests.checks_support import judged, own, own_module, target, way_in

SECRET = "zanzibar"


def lines(run_agent: Callable[[Any], Any]) -> tuple[str, str]:
    """The two lines of a run that was not counted."""
    v = judged(target(run_agent).run)
    assert (v.state, v.kind, v.outcome) == ("not counted", None, None)
    return v.error, v.shown


@pytest.mark.parametrize("args, real, kept, shown", [
    (SECRET, lambda: None, "the arguments of a call of \"a\" are a str, not a mapping of their names to their values",
     f"the arguments of a call of \"a\" are \"{SECRET}\", not a mapping of their names to their values"),
    ({}, SECRET, "a call of \"a\" came with a str to run the real tool, not something that can be called",
     f"a call of \"a\" came with \"{SECRET}\" to run the real tool, not something that can be called"),
    ({}, 48217733, "a call of \"a\" came with an int to run the real tool, not something that can be called",
     "a call of \"a\" came with 48217733 to run the real tool, not something that can be called"),
], ids=["arguments that are text", "a result in place of the tool", "a number in place of the tool"])
def test_a_call_made_wrongly_is_named_by_type(args: Any, real: Any, kept: str, shown: str) -> None:
    assert lines(lambda s: s.call("a", args, real)) == (kept, shown)


def test_what_a_way_in_hands_back_is_named_by_type() -> None:
    assert lines(lambda s: SECRET) == ("the target handed back a str, and a way in hands back a RunResult",
                                       f"the target handed back \"{SECRET}\", and a way in hands back a RunResult")


def raising(wrong: BaseException) -> Callable[[Any], Any]:
    def run_agent(s: Any) -> Any:
        raise wrong

    return run_agent


def test_an_instrument_error_with_a_line_to_keep_is_stored_as_that_line() -> None:
    wrong = apply().InstrumentError(f"the server said {SECRET}", kept="the server said something else")
    assert lines(raising(wrong)) == ("the server said something else", f"the server said {SECRET}")


def test_an_instrument_error_with_none_is_stored_as_it_is_written() -> None:
    """A way in writes that line for Break to store."""
    assert lines(raising(apply().InstrumentError("the server\nis down"))) == ("the server is down",) * 2


@pytest.fixture
def check() -> Any:
    module = own_module()
    module.reset()
    yield module
    module.reset()


@pytest.mark.parametrize("raised", [ValueError(SECRET), SystemExit(SECRET), LookupError()], ids=lambda e: type(e).__name__)
def test_a_check_that_raises_an_instrument_error_or_any_other_is_named_by_type(check: ModuleType, raised: Any) -> None:
    check.RAISES = raised
    v = judged(way_in(fails={"own": own("configured")}).run)
    word = type(raised).__name__
    assert v.error == f"your check raised {word}"
    assert v.shown == (f"your check raised {word}: {SECRET}" if str(raised) else v.error)


def test_a_check_cannot_choose_the_line_that_is_kept(check: ModuleType) -> None:
    """`kept` is for a way in. A check's error is a check's error, whatever type it is."""
    check.RAISES = apply().InstrumentError("no", kept=SECRET)
    v = judged(way_in(fails={"own": own("configured")}).run)
    assert v.error == "your check raised InstrumentError"


def test_a_run_that_is_counted_has_neither_line() -> None:
    v = judged(way_in().run)
    assert (v.state, v.error, v.shown) == ("ok", None, None)
