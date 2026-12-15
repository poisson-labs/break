"""One confirm and one recheck end to end on the installed Trace itself, with no stand-in (BK7.14's "one
end-to-end case with Trace installed": the one test here that calls the installed Trace for real). On a Python later
than any Trace runs on, where Break installs without it, the same confirm and the same recheck are refused before any
run, on that real interpreter and with nothing standing in.

Like BK0's tests that read Trace, it is red while no Trace is installed: Break pins Trace at a commit on GitHub until
Trace is on PyPI. Break's numbers are held to a direct call of the installed
Trace on the same two stored arms, on the same machine, which is exact (BK7.5). It also holds the recorded documents
the other tests read to what Trace prints today: the same runs give the same verdicts, and the same p-values to within
a relative 1e-9, since Trace's last digits differ between the machine the documents were recorded on and another
(2026-11-06: GitHub's Linux runners printed `test.p` and `difference.lo` a few units in the last place away from the
Mac's recording, with every verdict the same).
"""

from __future__ import annotations

import importlib.metadata
import json
import math
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from packaging.version import Version

from tests import confirm_targets as targets
from tests.confirm_support import (
    PLANTED,
    RECORDED,
    confirm_module,
    name_of,
    on,
    open_scenario,
    ready,
    refused,
    stand_in,
)
from tests.release_compat_support import HIGHEST, LOWEST, TRACE_RUNS_HERE, files_of, held_trace_is_left_out


def _recorded(made_from: str) -> dict:
    for line in RECORDED.read_text(encoding="utf-8").splitlines():
        held = json.loads(line)
        if held["made_from"] == made_from:
            return json.loads(held["stdout"])
    raise AssertionError(made_from)


def _direct(h: Any, old: str, new: str) -> dict[str, Any]:
    """What the installed Trace prints for two of the hunt's arms, called directly as Break calls it."""
    command = [sys.executable, "-m", "poisson_trace", "fix-check", f"{h.name}-{old}", f"{h.name}-{new}",
               "--inputs", "all", "--event", "failed", "--max-mde", "0.2", "--store", str(h.store), "--json"]
    done = subprocess.run(command, cwd=h.folder, capture_output=True, text=True, check=False)
    assert done.stdout, done.stderr
    printed: dict[str, Any] = json.loads(done.stdout)
    return printed


def _refused_with_no_trace(h: Any, call: Any) -> None:
    """`call` is refused for want of a Trace, naming the Pythons Trace runs on and this one, with nothing stored."""
    runs, before = h.target.runs, files_of(Path(h.folder))
    refusal = refused(call, h)
    assert refusal.reason == "trace missing"
    for python in (LOWEST, HIGHEST, platform.python_version()):
        assert python in str(refusal), (python, str(refusal))
    assert h.target.runs == runs
    assert files_of(Path(h.folder)) == before


def _confirm_and_recheck_are_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """What Break promises where no Trace runs: the marker left Trace out, and `confirm` and `recheck` say so. The
    finding to recheck is one the stand-in confirmed; the stand-in is gone before anything is asked."""
    held_trace_is_left_out()
    _refused_with_no_trace(ready(tmp_path / "confirm", PLANTED), confirm_module().confirm)
    with monkeypatch.context() as with_trace:
        stand_in(with_trace, tmp_path / "trace")
        h = ready(tmp_path / "hunts", PLANTED)
        assert [name_of(f.condition) for f in confirm_module().confirm(h).findings] == [on("error")]
    now = open_scenario(tmp_path / "hunts", PLANTED, weak=targets.MENDED, existing=True)
    _refused_with_no_trace(now, confirm_module().recheck)


def test_confirm_and_recheck_on_the_pinned_trace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTHONPATH", raising=False)
    if not TRACE_RUNS_HERE:
        _confirm_and_recheck_are_refused(tmp_path, monkeypatch)
        return
    assert Version(importlib.metadata.version("poisson-trace")) >= Version(confirm_module().TRACE_VERSION)
    h = ready(tmp_path / "hunts", PLANTED)
    done = confirm_module().confirm(h)
    assert [name_of(f.condition) for f in done.findings] == [on("error")]
    assert [t.verdict for t in done.tested] == ["confirmed", "too small to tell", "too small to tell"]
    for t in done.tested:
        direct = _direct(h, "confirm-control", f"confirm-{t.number}")
        assert (t.p, t.difference, t.lo, t.hi) == (direct["test"]["p"], direct["difference"]["points"],
                                                   direct["difference"]["lo"], direct["difference"]["hi"])
        recorded = _recorded(f"planted: confirm-control against confirm-{t.number}")
        assert (direct["verdict"], direct["direction"]) == (recorded["verdict"], recorded["direction"])
        assert math.isclose(direct["test"]["p"], recorded["test"]["p"], rel_tol=1e-9)
    now = open_scenario(tmp_path / "hunts", PLANTED, weak=targets.MENDED, existing=True)
    (found,) = confirm_module().recheck(now)
    assert found.phrase == "fails less"
    assert found.gap_days is not None and 0 <= found.gap_days < 1
