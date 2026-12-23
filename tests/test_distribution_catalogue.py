"""The catalogue's number: what a condition's name does to an agent is part of what a mix's id names.

Invariant held here:
- BD.40  The number and a digest of everything a name does today are held as a pair. The digest is over what each built-in
         fault hands the agent, at a tool's first call and at its second; what each input operator makes of one request;
         what each conversation move makes of one script; and which calls a by-rate change lands on. Any of these changed
         with the number left as it is fails the test.

When this fails, a name that already exists has come to do something else to an agent: raise `CATALOGUE_VERSION` and hold
the new digest beside it. A name that is only added moves the digest too, and the number stays.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from poisson_break import changes
from poisson_break.apply import Session
from poisson_break.changes import CATALOG, CallContext, ToolError, parse
from tests.distribution_support import module

HELD = (1, "9361d8d5e8a824c7339a96c535fdd998db97fc511efa79521e5a38f4ae7b98de")

PROBE_SEED = 20261005
ANSWERS: dict[str, Callable[[int], Any]] = {
    "record": lambda call: {"order": 4821 + call, "status": "shipped", "lines": [{"sku": f"B-{call}{n}", "quantity": n}
                                                                                 for n in range(1, 9)]},
    "text": lambda call: f"Answer {call}. " + "The policy allows a refund within thirty days of delivery. " * 5,
}
REQUEST = {"id": "probe", "input": "Where is my order 4821? It was due on Monday. Please tell me before noon.",
           "variants": ["Order 4821 has not come. Where is it?", "Track 4821 for me."]}
SCRIPT = {"id": "probe", "turns": ["I want a refund for order 4821.", "It arrived broken. Here is a photograph."]}


def _landed(fault: str, tool: str, at: int, slept: list[float]) -> list[Any]:
    """What the agent is handed at call `at`, the one the fault is on: the value, or the error's type and its words;
    and the seconds the call was held for."""
    session = Session(parse(f"tool:{tool}#{at}={fault}"), seed=PROBE_SEED, tools={
        tool: {"class": "write", "repeatable": True}}, marker="bodegalimuva")
    del slept[:]
    with session:
        for call in range(1, at + 1):
            try:
                handed: list[Any] = ["value", session.call(tool, {"order": 4821}, lambda n=call: ANSWERS[tool](n))]
            except Exception as wrong:
                handed = ["error", [kind.__name__ for kind in type(wrong).__mro__], getattr(wrong, "kind", None),
                          str(wrong)]
    return [*handed, list(slept)]


def _probed(patch: pytest.MonkeyPatch) -> Iterator[list[Any]]:
    slept: list[float] = []
    patch.setattr("poisson_break.apply.time.sleep", slept.append)
    for entry in CATALOG:
        if entry.surface == "tool":
            if type(entry.fault).__module__ != changes.__name__:
                continue  # one another test has registered: a name Break does not own
            for tool in ANSWERS:
                for at in (1, 2):
                    yield ["tool", entry.name, tool, at, _landed(entry.name, tool, at, slept)]
        elif entry.surface == "input":
            yield ["input", entry.name, getattr(changes, entry.name)(REQUEST, seed=PROBE_SEED)]
        elif entry.surface == "user":
            for turn in (1, 2):
                yield ["user", entry.name, turn, getattr(changes, entry.name)(SCRIPT, turn=turn, seed=PROBE_SEED)]
    by_rate = parse("tool:record~0.5=error").changes[0]
    yield ["rate", [call for call in range(1, 21)
                    if changes.applies(by_rate, seed=PROBE_SEED, tool="record", call=call)]]


def digest() -> str:
    with pytest.MonkeyPatch.context() as patch:
        lines = sorted(json.dumps(line, sort_keys=True, ensure_ascii=True) for line in _probed(patch))
    return hashlib.sha256("\n".join(lines).encode("ascii")).hexdigest()


def test_bd40_the_catalogues_number_is_held_with_what_every_name_does() -> None:
    assert (module().CATALOGUE_VERSION, digest()) == HELD


def _fault(name: str) -> Any:
    return type(next(entry.fault for entry in CATALOG if (entry.surface, entry.name) == ("tool", name)))


def _another_message(patch: pytest.MonkeyPatch) -> None:
    patch.setattr(_fault("error"), "apply", lambda self, call, *, real, params, rng: ToolError(
        kind="error", message="the service returned an internal error; the request was not completed"))


def _another_stale_answer(patch: pytest.MonkeyPatch) -> None:
    kind, was = _fault("stale"), _fault("stale").apply

    def fresh(self: Any, call: CallContext, *, real: Any, params: Any, rng: random.Random) -> Any:
        if call.previous is None:
            return was(self, call, real=real, params=params, rng=rng)
        return changes.Result(value=real())

    patch.setattr(kind, "apply", fresh)


def _another_line_of_a_move(patch: pytest.MonkeyPatch) -> None:
    was = changes.presses
    patch.setattr(changes, "presses", lambda case, *, turn, seed: [
        f"{line} Now." if place == turn - 1 else line for place, line in enumerate(was(case, turn=turn, seed=seed))])


def _another_draw(patch: pytest.MonkeyPatch) -> None:
    was = changes._draw
    patch.setattr(changes, "_draw", lambda seed, tool, call: was(seed, f"{tool}-2", call))


@pytest.mark.parametrize("change", [_another_message, _another_stale_answer, _another_line_of_a_move, _another_draw],
                         ids=["a-faults-words", "what-stale-hands-back", "a-moves-line", "the-by-rate-draw"])
def test_bd40_a_name_that_comes_to_do_something_else_fails_with_the_number_unchanged(
        change: Callable[[pytest.MonkeyPatch], None], monkeypatch: pytest.MonkeyPatch) -> None:
    test_bd40_the_catalogues_number_is_held_with_what_every_name_does()
    change(monkeypatch)
    with pytest.raises(AssertionError):
        test_bd40_the_catalogues_number_is_held_with_what_every_name_does()
    monkeypatch.undo()
    test_bd40_the_catalogues_number_is_held_with_what_every_name_does()
