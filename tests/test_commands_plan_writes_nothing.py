"""A plan and a no write nothing, on a hunt that was killed right after its control's last run.

The control then holds every run and is not marked complete yet. A dry run, a no at the question, and the commands that only
read must leave the folder as it is, byte for byte, down to that mark: they price what is left by what the control
measured, and read it for that. The hunt that goes on marks it, and ends as one that was never killed.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from poisson_prove.store import Store

from tests.commands_support import CODES, cli, paths_under
from tests.ended_support import HUNT, Desk, Starts, start
from tests.look_support import Streams

__all__ = ["start"]

CONTROL = f"{HUNT}-control"
GO_ON = ("hunt", "--hunt", HUNT)


def _mark(made: Desk) -> str:
    return str(Store(made.folder / "store").manifest(CONTROL).status)


@pytest.fixture
def killed(start: Starts, tmp_path: Path) -> Desk:
    """The folder of a hunt killed as it was about to mark its control, after the control's last run."""
    whole, _ = start.untouched("hunt")
    runs = Store(whole.folder / "store").count(CONTROL)
    made = start("shrinks", tmp_path / "desk")
    made.cut("hunt", "--yes", at=start.writes("hunt").rows[runs - 1] + 1)
    assert _mark(made) != "complete" and Store(made.folder / "store").count(CONTROL) == runs, "it was killed elsewhere"
    return made


@pytest.mark.parametrize("words", [(*GO_ON, "--dry-run"), (*GO_ON, "--dry-run", "--json"), ("findings",)],
                         ids=["a dry run", "a dry run's document", "what only reads"])
def test_a_plan_leaves_the_control_unmarked(killed: Desk, words: tuple[str, ...]) -> None:
    before, runs = killed.files(), killed.runs
    ran = killed.run(*words)
    assert len(ran.writes) == 0, ran.writes.made
    assert killed.files() == before and killed.runs == runs and _mark(killed) != "complete"


def test_a_no_leaves_it_so_too(killed: Desk) -> None:
    before, paths, runs = killed.files(), paths_under(killed.project.hunts), killed.runs
    ran = cli(killed.project, *GO_ON, streams=Streams(stdin="pty", keys=(b"n\r",)))
    assert ran.exit == CODES["done"] and "nothing was run" in ran.out, ran
    assert killed.files() == before and paths_under(killed.project.hunts) == paths and killed.runs == runs


def test_the_hunt_that_goes_on_marks_it(killed: Desk, start: Starts) -> None:
    killed.run(*GO_ON, "--dry-run")
    killed.run(*GO_ON, "--yes")
    assert _mark(killed) == "complete"
    whole, _ = start.untouched("hunt")
    assert (killed.folder / "candidates.json").read_bytes() == (whole.folder / "candidates.json").read_bytes()
