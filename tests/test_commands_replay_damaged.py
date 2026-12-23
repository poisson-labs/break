"""`replay` on a finding whose stored runs cannot be read is one plain line and exit 1, as it is in every other command.

It said "an unexpected failure inside poisson-break", exit 3, with the reason in a log file, though the fault was in the
folder: a file cut short by a full disk, a file its owner cannot read, a hunt copied by half.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import Project, cases, cli, nexts, project

ARM = "desk-1-confirm-1"


@pytest.fixture(scope="module")
def confirmed(tmp_path_factory: pytest.TempPathFactory) -> Project:
    proj = project(tmp_path_factory.mktemp("confirmed"), cases(6, weak_to=["error"]))
    assert cli(proj, "hunt", "--yes").exit == 0
    assert cli(proj, "confirm", "--yes").exit == 0
    return proj


def part(arm: Path) -> Path:
    return sorted((arm / "episodes").glob("*.parquet"))[0]


def overwritten(arm: Path) -> Path:
    part(arm).write_bytes(b"not rows at all")
    return part(arm)


def not_readable(arm: Path) -> Path:
    part(arm).chmod(0)
    return part(arm)


def manifest_cut_short(arm: Path) -> Path:
    path = arm / "manifest.json"
    path.write_bytes(path.read_bytes()[:20])
    return path


@pytest.mark.parametrize("damage", [
    overwritten,
    pytest.param(not_readable, marks=pytest.mark.skipif(os.geteuid() == 0, reason="root reads every file")),
    manifest_cut_short])
def test_replay_on_a_damaged_store_is_one_line_and_exit_1(confirmed: Project, damage: Any) -> None:
    arm = confirmed.hunt("desk-1") / "store" / ARM
    kept = {path: path.read_bytes() for path in (part(arm), arm / "manifest.json")}
    runs = len(confirmed.runs())
    damage(arm)
    try:
        ran = cli(confirmed, "replay", "1")
    finally:
        for path, held in kept.items():
            path.chmod(0o644)
            path.write_bytes(held)
    assert ran.exit == 1, ran
    errors = [text for text in ran.err.splitlines() if text.startswith("error: ")]
    assert len(errors) == 1 and "store" in errors[0] and ARM in errors[0], ran
    assert "unexpected failure" not in ran.err and "Traceback" not in ran.err and ran.out == "", ran
    assert nexts(ran) == ["poisson-break findings 1 --hunt desk-1"]
    assert not (confirmed.home / ".cache").exists(), "it wrote to the log of unexpected failures"
    assert len(confirmed.runs()) == runs
    assert cli(confirmed, "replay", "1").exit == 0, "the store put back, it replays"
