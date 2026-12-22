"""Targets that are async, for the tests of a target Break cannot call: `(cfg, seed)` functions as `target.entry`
names them, each handing back something to await where a plain target hands back an `Episode`.

`BREAK_TEST_RUNS_LOG`, where set, gets one line for each time one of them is called or awaited, so a test can see that
none was."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Mapping
from typing import Any

from poisson_prove import Episode


def _note(what: str) -> None:
    log = os.environ.get("BREAK_TEST_RUNS_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as out:
            out.write(what + "\n")


async def desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    """The agent most async frameworks give: `async def`."""
    _note("awaited")
    return Episode(outcome="ok", t=0.0, horizon=1.0, meta={"reply": "Found it."})


async def streams(cfg: Mapping[str, Any], seed: int) -> AsyncIterator[Episode]:
    """An async generator."""
    _note("awaited")
    yield Episode(outcome="ok", t=0.0, horizon=1.0, meta={})


class Desk:
    """An object whose call is `async def`."""

    async def __call__(self, cfg: Mapping[str, Any], seed: int) -> Episode:
        _note("awaited")
        return Episode(outcome="ok", t=0.0, horizon=1.0, meta={})


an_object = Desk()


def hands_back_a_coroutine(cfg: Mapping[str, Any], seed: int) -> Any:
    """A plain function that returns its async agent's coroutine without running it: nothing at load says so."""
    _note("called")
    return desk(cfg, seed)


def wrapped(cfg: Mapping[str, Any], seed: int) -> Episode:
    """The async agent wrapped as the refusal says to: a plain function that runs it."""
    return asyncio.run(desk(cfg, seed))
