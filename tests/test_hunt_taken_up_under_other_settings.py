"""A hunt taken up again after `break.toml` was edited.

`tests/test_hunt_taken_up_at_every_stop.py` takes a hunt up under the settings it was made with. Here one setting has
moved since: `runs`, `candidates`, `cases_per_condition`, `strategy`, `[vary] tools` or `[vary] max_call`, up or down.
The hunt is made once for each strategy and each stage it ended in, copied, and taken up under each move.

Held after every one of them: a hunt whose candidates were written, confirmed or not, prints what it found, makes no run
and writes nothing.
"""

from __future__ import annotations

import json
import shutil
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import FAULTS, cases, settings_text
from tests.test_hunt_taken_up_at_every_stop import NAME, Folder, _ctrl_c, _rounded, _stopping

BASE: dict[str, dict[str, Any]] = {
    "search": {"runs": 32, "cases_per_condition": 2},
    "confirm": {"candidates": 2},
    "vary": {"tools": list(FAULTS), "max_call": 2},
}
CONTROL = 6  # three cases, twice each


def _move(table: str, key: str, value: Any) -> tuple[str, dict[str, dict[str, Any]]]:
    return f"{key} = {json.dumps(value)}", {table: {key: value}}


MOVES = dict([
    _move("search", "runs", 60), _move("search", "runs", 26), _move("search", "runs", 14), _move("search", "runs", 9),
    _move("confirm", "candidates", 3), _move("confirm", "candidates", 1),
    _move("search", "cases_per_condition", 3), _move("search", "cases_per_condition", 1),
    _move("search", "strategy", "screen"), _move("search", "strategy", "random"),
    _move("search", "strategy", "tests.strategies:FollowsFailures"),
    _move("vary", "tools", ["timeout", "rate_limited"]), _move("vary", "tools", [*FAULTS, "empty"]),
    _move("vary", "max_call", 1), _move("vary", "max_call", 3),
])
STAGES = ("finished", "confirmed")


class Edited(Folder):
    """A project folder whose settings can be moved one at a time from `BASE`."""

    def __init__(self, root: Path, strategy: str, monkeypatch: pytest.MonkeyPatch, *, entry: str | None = None,
                 **keys: Any) -> None:
        self.entry = entry
        super().__init__(root, strategy, monkeypatch)
        rows = cases(3, **(keys or {"weak_to": ["error"], "lookups": 2}))
        (root / "cases.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        self.move()

    def cap(self, dollars: float, runs: int = 60) -> None:
        self.move()

    def move(self, moved: Mapping[str, Mapping[str, Any]] | None = None) -> None:
        given = moved or {}
        tables = {name: {**held, **given.get(name, {})} for name, held in BASE.items()}
        tables["search"].setdefault("strategy", self.strategy)
        more = {} if self.entry is None else {"entry": self.entry}
        (self.root / "break.toml").write_text(settings_text(**tables, **more), encoding="utf-8")

    def files(self) -> dict[Path, tuple[bytes, int]]:
        return {path.relative_to(self.hunt): (path.read_bytes(), path.stat().st_mtime_ns)
                for path in self.hunt.rglob("*") if path.is_file()}


@dataclass
class Made:
    folder: Edited
    document: dict[str, Any]


@pytest.fixture(autouse=True)
def _own_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "path", list(sys.path))


def _made(root: Path, strategy: str, stage: str, monkeypatch: pytest.MonkeyPatch, **keys: Any) -> Made:
    """A hunt under `BASE` that got as far as `stage`: stopped by Ctrl-C part of the way through it, or left to run."""
    folder = Edited(root / "whole", strategy, monkeypatch, **keys)
    code, out = folder.new()
    assert code == 0 and json.loads(out)["verdict"] == "found", out
    stored = folder.stored()
    if stage == "confirmed":
        assert folder.run("confirm", "--yes", "--json")[0] == 0
    if stage in ("finished", "confirmed"):
        return Made(folder, _rounded(json.loads(out)))
    searched = len(stored["h-search"])
    at = {"control": 3, "search": CONTROL + searched // 2, "shrink": CONTROL + searched + max(1, len(stored.get("h-shrink", ())) // 2)}[stage]
    stopped = Edited(root / "stopped", strategy, monkeypatch, **keys)
    with _stopping(monkeypatch, at, _ctrl_c):
        assert stopped.new()[0] == 130
    return Made(stopped, {})


def _copy(made: Made, root: Path) -> Edited:
    copied = object.__new__(Edited)
    copied.__dict__.update(made.folder.__dict__, root=root, runs_log=root / "runs.jsonl")
    shutil.copytree(made.folder.root, root)
    return copied


@pytest.mark.parametrize(("strategy", "stage"), [
    (strategy, stage) for strategy in ("screen", "random") for stage in STAGES])
def test_taken_up_after_a_setting_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, strategy: str,
                                        stage: str) -> None:
    made = _made(tmp_path, strategy, stage, monkeypatch)
    for number, (moved, tables) in enumerate(MOVES.items()):
        where = f"{strategy}, stopped in {stage}, then {moved}"
        folder = _copy(made, tmp_path / f"moved-{number}")
        files, runs = folder.files(), folder.made()
        folder.move(tables)

        code, out = folder.again()
        assert "budget is" not in out, f"{where}: {out}"
        document = _rounded(json.loads(out))
        stored = folder.stored()
        assert folder.made() == sum(len(rows) for rows in stored.values()), f"{where}: a stored run was made again"

        assert code == 0, f"{where}: {out}"
        assert folder.files() == files and folder.made() == runs, f"{where}: it ran or wrote something"
        same = {key: value for key, value in made.document.items() if key != "not_looked_at"}
        assert {key: value for key, value in document.items() if key != "not_looked_at"} == same, where
        if "vary" not in tables:
            assert document == made.document, where


def test_a_confirmed_hunt_under_runs_that_stop_short_of_what_failed_prints_what_it_found(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The condition that failed is the search's fifth, and 14 runs cover two: the hunt still found it."""
    made = _made(tmp_path, "screen", "confirmed", monkeypatch)
    for runs in (14, 9, 8, 7, 1):
        made.folder.move({"search": {"runs": runs}})
        code, out = made.folder.run("hunt", "--hunt", NAME, "--yes")
        assert code == 0 and "\nfound " in out and "nothing found" not in out, f"runs = {runs}: {out}"


def test_a_hunt_that_has_its_candidates_does_not_load_its_strategy_nor_call_a_fault_it_ran_not_looked_at(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    made = _made(tmp_path, "screen", "finished", monkeypatch)
    made.folder.move({"search": {"strategy": "tests.strategies:NotThere"}, "vary": {"tools": ["timeout"]}})
    code, out = made.folder.again()
    document = json.loads(out)
    assert code == 0 and document["candidates"] == made.document["candidates"], out
    assert not {"error", "rate_limited"} & set(document["not_looked_at"]["faults_off"]), "the hunt ran both"


def test_the_plan_of_a_hunt_that_has_its_candidates_says_nothing_is_left(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    made = _made(tmp_path, "screen", "finished", monkeypatch)
    made.folder.move({"search": {"runs": 60}})
    code, out = made.folder.run("hunt", "--hunt", NAME, "--dry-run", "--json")
    assert code == 0 and json.loads(out)["runs"] == 0
    code, out = made.folder.run("hunt", "--hunt", NAME, "--dry-run")
    left = next(line for line in out.splitlines() if line.split()[:1] == ["left"])
    assert "0 runs of 60" in left and "a new hunt searches further" in left

