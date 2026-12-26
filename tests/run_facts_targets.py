"""An agent that meddles with `POISSON_AGENT_VERSION`: when it is imported, and again in each of its runs.

It is the desk of `tests/commands_targets.py` otherwise. A run whose number is odd sets the variable to a version of its
own, and an even one takes it out, so whatever a run is stored with was not read from the environment as it then stood.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from poisson_prove import Episode

from tests import commands_targets

VARIABLE = "POISSON_AGENT_VERSION"
MEDDLED = "d" * 64

os.environ[VARIABLE] = MEDDLED
_made = 0


def _meddle() -> None:
    global _made
    _made += 1
    if _made % 2:
        os.environ[VARIABLE] = MEDDLED
    else:
        os.environ.pop(VARIABLE, None)


def desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    _meddle()
    return commands_targets.desk(cfg, seed)


def old_desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    _meddle()
    return commands_targets.old_desk(cfg, seed)
