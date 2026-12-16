"""What the release-compatibility tests share: a child told which Python it is on and which packages it has, and
the stand-in for Trace at any version.

**The child's Python and packages.** `tests/_reported/sitecustomize.py`, first on the child's `PYTHONPATH`, runs the
network guard and then reports the interpreter as `python` (for example `3.14.0`) and hides what `hidden` names. So
what Break does on 3.14 is held on every Python the suite runs on, and what it does on 3.13 is held on 3.14; a child
reported as another Python is the real interpreter in every other way. Break is held to read the running Python from
`sys.version_info` or `platform.python_version()`, which is what that file changes.

**A Python Trace does not run on.** The suite runs on Python 3.14 too, where Break's requirement on Trace does not
apply and no Trace is installed. `TRACE_RUNS_HERE` says which side this interpreter is on. A test of the installed
Trace holds, on the other side, what Break promises there, beginning with `held_trace_is_left_out()`. A test of what
Break prints and stores from Trace's answers runs there as it does elsewhere, on answers Trace gave for the same runs
(`tests/trace_replay`), which every child the tests start finds on such a Python unless Trace is hidden from it.

**No Trace.** `trace="missing"` is Trace not installed, as far as Break can tell: its module cannot be imported, by
Break or by the `python -m poisson_trace` Break starts, and `importlib.metadata` finds no `poisson-trace`. Any other
value of `trace` is the stand-in of `tests/trace_stand_in`, answering `--version` with that version (`None` for
`TRACE_VERSION`) and the probe with the recorded document, so its schema is `poisson-trace.fix-check/2` unless a
`patch` says otherwise.
"""

from __future__ import annotations

import importlib.metadata
import json
import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from packaging.requirements import Requirement

from tests.commands_support import Project, cli
from tests.conftest import GUARD, REPO
from tests.look_support import PIPED, Ran, Streams

REPORTED = REPO / "tests" / "_reported"
STAND_IN = REPO / "tests" / "trace_stand_in"
RECORDED = REPO / "tests" / "trace_recorded" / "fix_check_7e6fef6.jsonl"

#: The Pythons Trace runs on, as the lines that name the range carry them.
LOWEST, HIGHEST = "3.11", "3.13"

#: Whether Trace runs on the Python the tests run on, and so is installed beside Break.
TRACE_RUNS_HERE = sys.version_info[:2] <= tuple(int(part) for part in HIGHEST.split("."))


def held_trace_is_left_out() -> None:
    """On a Python later than any Trace runs on: the installed Break requires Trace under a marker that is false here
    and true on the Pythons Trace runs on, and no Trace is installed. So an installer left Trace out because Break
    told it to, and not by accident."""
    assert not TRACE_RUNS_HERE, sys.version
    (trace,) = [r for r in map(Requirement, importlib.metadata.requires("poisson-break") or [])
                if r.name == "poisson-trace"]
    assert trace.marker is not None, str(trace)
    assert not trace.marker.evaluate(), str(trace)
    for python in (LOWEST, HIGHEST):
        assert trace.marker.evaluate({"python_version": python}), (str(trace), python)
    # asked of a fresh interpreter: a stand-in for Trace may be on this process's own import path
    asked = ("import importlib.metadata as m, importlib.util as u; "
             "print(u.find_spec('poisson_trace'), 'poisson-trace' in {d.metadata['Name'] for d in m.distributions()})")
    done = subprocess.run([sys.executable, "-I", "-c", asked], capture_output=True, text=True, timeout=60)
    assert done.stdout.split() == ["None", "False"], (done.stdout, done.stderr)


def env(tmp_path: Path, *, python: str | None = None, trace: str | None = None,
        hidden: Sequence[str] = (), blocked: Sequence[str] = (), patch: Mapping[str, Any] | None = None,
        log: Path | None = None) -> dict[str, str | None]:
    """The changes to a command child's environment (`commands_support.cli(..., **env)`). `trace` is `"missing"`,
    `None` for the stand-in at `TRACE_VERSION`, or the version the stand-in says it is."""
    log = log or tmp_path / "trace-calls.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.touch()
    hidden, blocked = list(hidden), list(blocked)
    changes: dict[str, str | None] = {
        "PYTHONPATH": os.pathsep.join([str(REPORTED), str(STAND_IN), str(GUARD), str(REPO / "src"), str(REPO)]),
        "BREAK_TEST_TRACE_LOG": str(log),
        "BREAK_TEST_TRACE_RECORDED": str(RECORDED),
        "BREAK_TEST_PYTHON": python,
        "BREAK_TEST_TRACE_VERSION": None,
        "BREAK_TEST_TRACE_MISSING": None,
        "BREAK_TEST_TRACE_PATCH": None if patch is None else json.dumps(patch),
    }
    if trace == "missing":
        changes["BREAK_TEST_TRACE_MISSING"] = "1"
        hidden.append("poisson-trace")
        blocked.append("poisson_trace")
    elif trace is not None:
        changes["BREAK_TEST_TRACE_VERSION"] = trace
    changes["BREAK_TEST_HIDDEN"] = ",".join(hidden) or None
    changes["BREAK_TEST_BLOCKED"] = ",".join(blocked) or None
    return changes


def run(proj: Project, words: Sequence[str], tmp_path: Path, *, streams: Streams = PIPED, **how: Any) -> Ran:
    """`python -m poisson_break <words>` in the project's folder, in a child set up by `env(**how)`."""
    return cli(proj, *words, streams=streams, **env(tmp_path, **how))


def trace_calls(log: Path) -> list[list[str]]:
    """The words of each call the stand-in answered, in order."""
    return [json.loads(line)["argv"] for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]


def files_of(folder: Path) -> dict[str, int]:
    """Every file under `folder`, by its path below it, with its size: what a refusal must leave as it was."""
    return {str(p.relative_to(folder)): p.stat().st_size for p in sorted(folder.rglob("*")) if p.is_file()}
