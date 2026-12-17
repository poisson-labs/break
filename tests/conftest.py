"""Shared fixtures: the network guard, and how the tests run the command.

**The network guard.** Open-source Break opens no socket of its own and sends nothing anywhere.
The whole suite runs under a guard that fails any connection attempted from the test process,
and every child process the tests start gets the same guard through `PYTHONPATH`
(`tests/_guard/sitecustomize.py`). A test that needs the network does not belong here.

**Running the command.** `run_command(words)` runs the installed console script `poisson-break`;
`run_module(words)` runs `python -m poisson_break`. Both run with the guard, a clean environment
and no terminal. The in-process entry point is `poisson_break.cli.main(argv, prog=...)`, which
the tests call directly where the command's name must be rendered from `prog`.

**The wheel and the sdist.** `dist` builds both from this tree once in a test run, and `wheel` is that
wheel. Every test that reads what the tree builds reads these; a test that builds a tree it has
changed builds its own.
"""

from __future__ import annotations

import fcntl
import os
import socket
import subprocess
import sys
import tomllib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from packaging.requirements import Requirement

TESTS = Path(__file__).resolve().parent
GUARD = TESTS / "_guard"
REPO = TESTS.parent

#: Set for the processes the tests start when Trace's recorded answers stand in for Trace there
#: (`trace_replay`, below, and `tests/_guard/sitecustomize.py`).
REPLAY = "BREAK_TEST_TRACE_REPLAY"


def _trace_required_here() -> bool:
    """Whether Break requires Trace on the Python the tests run on, as `pyproject.toml` declares
    it: a requirement on `poisson-trace` with no marker, or with one that is true here."""
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    return any(r.name == "poisson-trace" and (r.marker is None or r.marker.evaluate())
               for r in map(Requirement, project["dependencies"]))


#: Whether Break's requirement puts Trace beside it on this Python, so that an installer installs it.
TRACE_RUNS_HERE = _trace_required_here()

# The two names the command is typed as. Every output a test reads must be rendered from the
# name given, and from no literal.
PROGS = ("poisson-break", "poisson break")


class NetworkGuard(RuntimeError):
    """Raised when something under test tries to open a connection."""


def _refuse(*args: Any, **kwargs: Any) -> Any:
    raise NetworkGuard(f"the network guard: a connection was attempted ({args!r})")


@pytest.fixture(autouse=True, scope="session")
def network_guard() -> Iterator[None]:
    """Every connection from the test process fails, for the whole session."""
    saved = (socket.socket.connect, socket.socket.connect_ex, socket.create_connection,
             socket.getaddrinfo)
    socket.socket.connect = _refuse  # type: ignore[method-assign]
    socket.socket.connect_ex = _refuse  # type: ignore[method-assign]
    socket.create_connection = _refuse  # type: ignore[assignment]
    socket.getaddrinfo = _refuse  # type: ignore[assignment]
    try:
        yield
    finally:
        (socket.socket.connect, socket.socket.connect_ex, socket.create_connection,  # type: ignore[method-assign]
         socket.getaddrinfo) = saved


@dataclass(frozen=True)
class Dist:
    """What the tree builds: the wheel and the source distribution, as files to read and never to write."""

    wheel: Path
    sdist: Path


@pytest.fixture(scope="session")
def dist(tmp_path_factory: pytest.TempPathFactory) -> Dist:
    """The wheel and the sdist built from this tree with hatchling, as the install jobs build them: once in a test
    run, by the first test that asks. Under pytest-xdist each worker is a session of its own with a folder under one
    they share, so the build goes into the shared one, behind a lock, and the workers after the first read it."""
    here = tmp_path_factory.getbasetemp()
    shared = here.parent if "PYTEST_XDIST_WORKER" in os.environ else here
    out = shared / "built-from-this-tree"
    with open(shared / "built-from-this-tree.lock", "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not out.exists():
            making = Path(f"{out}.part")
            done = subprocess.run([sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-t", "sdist",
                                   "-d", str(making)], cwd=REPO, capture_output=True, text=True, timeout=300)
            assert done.returncode == 0, done.stdout + done.stderr
            making.rename(out)
    (wheel,) = out.glob("*.whl")
    (sdist,) = out.glob("*.tar.gz")
    return Dist(wheel, sdist)


@pytest.fixture(scope="session")
def wheel(dist: Dist) -> Path:
    """The wheel built from this tree."""
    return dist.wheel


@pytest.fixture(autouse=True, scope="session")
def trace_replay() -> Iterator[None]:
    """On a Python where Break's requirement leaves Trace out, the Trace that Break starts from the test process
    itself is the replay of what Trace printed for the same runs (`tests/trace_replay`), and `REPLAY` tells the guard
    of each child the tests start to find it there too (`tests/_guard/sitecustomize.py`). A test of having no Trace
    takes `PYTHONPATH` away. Where Break requires Trace, the installed Trace answers and this does nothing."""
    if TRACE_RUNS_HERE:
        yield
        return
    with pytest.MonkeyPatch.context() as patched:
        patched.setenv("PYTHONPATH", str(TESTS / "trace_replay"), prepend=os.pathsep)
        patched.setenv(REPLAY, "1")
        yield


def guarded_env() -> dict[str, str]:
    """A clean environment for a child process: the guard on `PYTHONPATH`, no key-like variable,
    no terminal hints, UTF-8."""
    env = {k: v for k, v in os.environ.items()
           if not any(w in k.upper() for w in ("KEY", "TOKEN", "SECRET", "PASSWORD"))
           and k not in ("PYTHONPATH", "CI", "NO_COLOR", "FORCE_COLOR", "TERM", "COLUMNS")}
    env["PYTHONPATH"] = str(GUARD)
    env["PYTHONIOENCODING"] = "utf-8"
    env["LC_ALL"] = "C.UTF-8"
    env["LANG"] = "C.UTF-8"
    return env


@dataclass(frozen=True)
class Ran:
    exit: int
    stdout: str
    stderr: str


def _run(argv: Sequence[str], cwd: Path | None = None) -> Ran:
    done = subprocess.run(list(argv), capture_output=True, text=True, timeout=120,
                          env=guarded_env(), stdin=subprocess.DEVNULL, cwd=cwd)
    return Ran(done.returncode, done.stdout, done.stderr)


def console_script() -> Path:
    """The installed `poisson-break` beside the test interpreter. Missing means the package is
    not installed with its script, which is a real mistake, so the test fails."""
    script = Path(sys.executable).parent / "poisson-break"
    if not script.exists():
        raise AssertionError(f"the console script is not installed beside the interpreter: {script}")
    return script


def run_command(words: Sequence[str], cwd: Path | None = None) -> Ran:
    """`poisson-break WORDS`, as a user types it."""
    return _run([str(console_script()), *words], cwd=cwd)


def run_module(words: Sequence[str], cwd: Path | None = None) -> Ran:
    """`python -m poisson_break WORDS`."""
    return _run([sys.executable, "-m", "poisson_break", *words], cwd=cwd)


def run_python(code: str, cwd: Path | None = None) -> Ran:
    """A fresh interpreter running `code`, under the guard."""
    return _run([sys.executable, "-c", code], cwd=cwd)
