"""A desk of which a fault, a stand-in and a check each fail some runs, for `tests/test_commands_hunt_not_counted.py`.

It is loaded only by the command's child process, as `[target] entry`: importing it registers the tool fault `cracked`.
What goes wrong in a run is in the words of the case's request:

- `fault`: `cracked`, put on the look-up, raises a KeyError of its own;
- `stand-in`: the desk sends a note, and the stand-in of `send_note` raises;
- `judge`: the check raises, which it does for a run Break's own checks found ok;
- `weak`: the desk gives up where its look-up raised;
- `sometimes`: the desk gives up in two runs of three, by the seed, before it sends a note.

`BREAK_TEST_RUNS_LOG`, `BREAK_TEST_HOLD_AT` and `BREAK_TEST_HOLD_FILE` are those of `tests/commands_targets.py`.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from typing import Any

from poisson_prove import Episode

from poisson_break.apply import wrap
from poisson_break.changes import CATALOG, CallContext, Result, register
from tests.commands_targets import _note


class Cracked:
    name = "cracked"
    surface = "tool"
    description = "a fault with a mistake in it"
    parameters: Mapping[str, object] = {}
    real_runs = False

    def apply(self, call: CallContext, *, real: Callable[[], Any], params: Mapping[str, object],
              rng: random.Random) -> Result:
        if any("fault" in str(value) for value in call.args.values()):
            raise KeyError("state")
        return Result(value="cracked")


if not any(line.surface == "tool" and line.name == "cracked" for line in CATALOG):
    register(Cracked())


def _lookup_order(request: str) -> str:
    return "shipped"


def _send_note(request: str) -> str:
    raise RuntimeError("the real tool ran")


lookup_order = wrap("lookup_order", _lookup_order)
send_note = wrap("send_note", _send_note)


def stand_in(request: str) -> str:
    raise ConnectionError("the test server is down")


def check(run: Any) -> str | None:
    if "judge" in run.reply:
        raise ValueError("no such order")
    return None


def desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    _note("desk", cfg, seed)
    request = str(cfg["input"])
    meta = {"reply": request, "tokens_in": 1000, "tokens_out": 0}
    gave_up = "sometimes" in request and bool(seed % 3)
    if not gave_up:
        try:
            lookup_order(request)
        except Exception:
            gave_up = "weak" in request
    if gave_up:
        return Episode(outcome="unresolved", t=0.0, horizon=1.0, meta=meta)
    if "stand-in" in request:
        send_note(request)
    return Episode(outcome="done", t=0.0, horizon=1.0, meta=meta)
