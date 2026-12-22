"""A hunt whose process is killed in the middle of a run, and taken up again, ends where the same hunt left to run ends.

The command runs in a child, and the run that is line `n` of the targets' runs log is held where it starts; the child's
process group is then sent SIGKILL, so nothing of Break's own runs after it, and that run is never stored. Taken up with
`hunt --hunt desk-1 --yes --json`, the hunt makes that run and the ones it never reached, and ends with the same rows on
the same seeds, the same proposals and candidates, and the same document and exit code as a hunt left to run. Held at a
run of the control, the first run of the search, and the hunt's last run, which for `random` is a run of the shrink.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import Project, child_env, cli, project, store_runs, stored


def _killed_in_run(proj: Project, words: list[str], run: int, marker: Path) -> None:
    process = subprocess.Popen([sys.executable, "-m", "poisson_break", *words], cwd=proj.folder,
                               env=child_env(proj, BREAK_TEST_HOLD_AT=str(run), BREAK_TEST_HOLD_FILE=str(marker)),
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True)
    deadline = time.monotonic() + 180
    while not marker.exists():
        assert process.poll() is None, ("the command ended before the run was held", process.communicate())
        assert time.monotonic() < deadline, "the run was never held"
        time.sleep(0.01)
    os.killpg(process.pid, signal.SIGKILL)
    process.communicate(timeout=60)
    assert process.returncode == -signal.SIGKILL
    assert len(proj.runs()) == run


def _held(proj: Project) -> dict[str, list[tuple[Any, ...]]]:
    """Each arm's rows as case, condition, seed and outcome."""
    return {arm: sorted((row["meta"]["poisson_break"]["case"], row["meta"]["poisson_break"]["condition"]["name"],
                         int(row["seed"]), row["outcome"] if isinstance(row["outcome"], str) else None)
                        for row in stored(proj, "desk-1", arm))
            for arm in ("control", "search", "shrink") if f"desk-1-{arm}" in store_runs(proj, "desk-1")}


def _text(proj: Project, name: str) -> str | None:
    path = proj.hunt("desk-1") / name
    return path.read_text(encoding="utf-8") if path.exists() else None


@pytest.mark.parametrize("strategy", ["screen", "random"])
def test_killed_in_a_run_and_taken_up_it_ends_as_the_hunt_left_to_run(strategy: str, tmp_path: Path) -> None:
    settings = {"search": {"strategy": strategy}, "confirm": {"candidates": 2}}
    whole = project(tmp_path / "whole", **settings)
    left_to_run = cli(whole, "hunt", "--yes", "--json", "--name", "desk-1")
    assert left_to_run.exit == 0, left_to_run
    runs = len(whole.runs())
    if strategy == "random":
        assert _held(whole).get("shrink"), "the last run is a run of the shrink"

    for at in (3, 7, runs):
        proj = project(tmp_path / f"at-{at}", **settings)
        _killed_in_run(proj, ["hunt", "--yes", "--json", "--name", "desk-1"], at, tmp_path / f"held-{at}")
        again = cli(proj, "hunt", "--hunt", "desk-1", "--yes", "--json")
        assert again.exit == left_to_run.exit, (at, again)
        assert json.loads(str(again.out)) == json.loads(str(left_to_run.out)), at
        assert _held(proj) == _held(whole), at
        assert _text(proj, "proposals.jsonl") == _text(whole, "proposals.jsonl"), at
        assert _text(proj, "candidates.json") == _text(whole, "candidates.json"), at
        assert len(proj.runs()) == runs + 1, f"killed in run {at}: only the run never stored is made again"
