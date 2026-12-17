"""The network guard for processes the tests start.

Put on `PYTHONPATH` by `tests/conftest.py`, Python imports this at start-up, before the
command under test runs. Every way of opening a connection then raises, so a command that
reaches out fails loudly instead of quietly. The guard in `conftest.py` does the same for the
test process itself.

Where `BREAK_TEST_TRACE_REPLAY` is set, on a Python where Break's requirement leaves Trace out
(`tests/conftest.py` sets it there), it also puts `tests/trace_replay` last on the import path:
what Trace printed for the same runs, recorded, so the tests of what Break does with Trace's
answers run there too. An installed Trace, a stand-in for one and a test that hides Trace each
come before it.
"""

from __future__ import annotations

import os
import socket
import sys
from pathlib import Path
from typing import Any


class NetworkGuard(RuntimeError):
    """Raised when something under test tries to open a connection."""


def _refuse(*args: Any, **kwargs: Any) -> Any:
    raise NetworkGuard(
        f"the network guard: a connection was attempted ({args!r}); "
        "open-source Break opens no socket of its own"
    )


socket.socket.connect = _refuse  # type: ignore[method-assign]
socket.socket.connect_ex = _refuse  # type: ignore[method-assign]
socket.create_connection = _refuse  # type: ignore[assignment]
socket.getaddrinfo = _refuse  # type: ignore[assignment]

if os.environ.get("BREAK_TEST_TRACE_REPLAY") == "1":
    # this file by the name it was compiled under: other start-up files run it with `exec`, where
    # `__file__` is theirs
    sys.path.append(str(Path(_refuse.__code__.co_filename).resolve().parents[1] / "trace_replay"))
