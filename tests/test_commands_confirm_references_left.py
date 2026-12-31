"""The plan of a `confirm` that has only reference runs left to make says that it goes on, and how many there are.

A confirm that is cut once its arms are whole has the findings' reference runs to make, and their files to write where it
was cut before that. Its plan was that of a new stage, whole, at more than twice the runs it then made.
"""

from __future__ import annotations

import contextlib
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import cases, on, opened, prepared, project

SIZE = 9  # the runs of an arm: three cases, three times each
STAGE = 3 * SIZE


@pytest.fixture(scope="module")
def whole(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A project whose confirm ran to its end and found two."""
    from poisson_break.confirm import confirm

    proj = project(tmp_path_factory.mktemp("whole"), cases(3, weak_to=["error", "timeout"]), vary={"tools": ["error", "timeout"]})
    prepared(proj, [on("error"), on("timeout")])
    with contextlib.chdir(proj.folder):
        assert len(confirm(opened(proj, "desk-1")).findings) == 2
    return proj.folder


def _none(hunt: Path) -> None:
    for number in (1, 2):
        shutil.rmtree(hunt / "store" / f"desk-1-reference-{number}")


def _some(hunt: Path) -> None:
    """Four runs of the first are missing, and all of the second."""
    parts = sorted((hunt / "store" / "desk-1-reference-1" / "episodes").iterdir())
    assert len(parts) == SIZE
    for part in parts[:4]:
        part.unlink()
    about = hunt / "store" / "desk-1-reference-1" / "manifest.json"
    about.write_text(json.dumps({**json.loads(about.read_text(encoding="utf-8")), "status": "running"}), encoding="utf-8")
    shutil.rmtree(hunt / "store" / "desk-1-reference-2")


def _one_unwritten(hunt: Path) -> None:
    _none(hunt)
    (hunt / "findings" / "2.toml").unlink()


def _none_written(hunt: Path) -> None:
    _none(hunt)
    shutil.rmtree(hunt / "findings")


CUT: dict[str, tuple[Callable[[Path], None], int]] = {
    "before the reference runs": (_none, 2 * SIZE),
    "among them": (_some, SIZE + 4),
    "between two findings": (_one_unwritten, 2 * SIZE),
    "before the first finding": (_none_written, 2 * SIZE),
}


@pytest.mark.parametrize("cut", CUT)
def test_the_plan_is_what_is_left_and_no_more_is_run(cut: str, whole: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                      capsys: pytest.CaptureFixture[str]) -> None:
    from poisson_break import cli, look
    from tests.ended_support import held

    folder = tmp_path / "project"
    shutil.copytree(whole, folder)
    hunt = folder / "break-runs" / "desk-1"
    take, left = CUT[cut]
    take(hunt)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(folder)
    bars: list[Any] = []

    class Bar(look.Progress):
        def __init__(self, label: str, total: int) -> None:
            super().__init__(label, total)
            bars.append(self)

    monkeypatch.setattr(look, "Progress", Bar)

    assert cli.main(["confirm", "--dry-run", "--json"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["sentence"] == "go on with confirm stage 1 of desk-1: 2 candidates against a control"
    assert (plan["runs"], plan["stage"], plan["repeats"], plan["candidates"]) == (left, 1, 3, 2)
    assert plan["estimate"].startswith(f"{left} runs, ")

    before = held(hunt)
    assert sum(count for run, count in before.items() if "-confirm-" in run) == STAGE
    assert cli.main(["confirm", "--yes"]) == 0
    said = capsys.readouterr().out
    assert f"  left      {left} reference runs\n" in said and "up to" not in said, said
    assert sum(held(hunt).values()) - sum(before.values()) == left
    (bar,) = bars
    assert (bar.done, bar.total) == (left, left)
