"""An agent whose one tool has the name `BREAK_TEST_TOOL_NAME` gives, for the tests of what is said of a tool's name."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from poisson_prove import Episode

from poisson_break.apply import wrap
from tests.commands_targets import _lookup_order, _note

look_up = wrap(os.environ.get("BREAK_TEST_TOOL_NAME", "lookup_order"), _lookup_order)


def desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    _note("named_tool_desk", cfg, seed)
    look_up(str(cfg.get("id")))
    return Episode(outcome="done", t=0.0, horizon=1.0, meta={"reply": "done", "ended": "returned"})
