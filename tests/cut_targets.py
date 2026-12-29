"""The desk of `tests/commands_targets.py`, whose process is ended in a run of a test's choosing.

`BREAK_TEST_CUT_IN` names an arm by the end of its Prove run's name, as in `-reference-1`, and with `:3` after it the
third run made there; a run is in an arm once the arm's folder is in a store under the folder of hunts, and the store
makes it just before the arm's first run. `BREAK_TEST_CUT_BY` is the signal: `SIGKILL`, after which nothing of Break's
own runs and the run is never stored, or `SIGINT`, Ctrl-C.
"""

from __future__ import annotations

import os
import signal
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from poisson_prove import Episode

from tests import commands_targets

_made = [0]


def desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    arm, _, count = os.environ.get("BREAK_TEST_CUT_IN", "").partition(":")
    if arm and any(Path("break-runs").glob(f"**/store/*{arm}")):
        _made[0] += 1
        if _made[0] == int(count or 1):
            os.kill(os.getpid(), getattr(signal, os.environ["BREAK_TEST_CUT_BY"]))
    return commands_targets.desk(cfg, seed)
