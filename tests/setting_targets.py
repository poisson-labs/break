"""An agent that fails under one value of a setting of its own, for the tests of `[vary.env]`.

A setting Break varies is handed to the agent as a key of the request. A case may carry `fails_under`, pairs of a
setting's name and a value's text: a run of that case fails when the request holds one of those settings at that value,
and passes otherwise. Each run is noted in the runs log as every target of the commands' tests notes it, and the
`stop` of a script, as `tests/rate_targets.py` reads it, sends the command Ctrl-C from inside that run.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from poisson_prove import Episode

from tests.commands_targets import FAILING, _note, check_policy, lookup_order
from tests.rate_targets import _script, _stop_once


def desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    log = Path(os.environ["BREAK_TEST_RUNS_LOG"])
    _stop_once((len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0) + 1, _script())
    _note("setting_desk", cfg, seed)
    for look in (lambda: lookup_order(str(cfg.get("id"))), lambda: check_policy("refunds")):
        try:
            look()
        except Exception:  # a fault makes no difference to this agent
            pass
    failed = any(name in cfg and str(cfg[name]) == value for name, value in cfg.get("fails_under", ()))
    return Episode(outcome=FAILING if failed else "done", t=0.0, horizon=1.0, meta={"reply": "done", "ended": "returned"})
