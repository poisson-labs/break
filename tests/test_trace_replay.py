"""The recorded answers the commands' tests are given on a Python no Trace runs on (`tests/trace_replay`).

- Each is what the installed Trace prints for runs with those counts, on every Python Trace runs on: the same verdict,
  direction, counts, guidance and cases, and every number to within a relative 1e-9, since Trace's last digits differ
  between machines. A Trace that answers otherwise makes the recordings wrong, and is found here.
- Asked as Break asks, the replay gives that answer with the two runs' own names and times, and refuses any runs it
  holds no answer for.
- Only a Python no Trace runs on uses it: elsewhere the children the tests start find the Trace installed.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import TESTS, run_python
from tests.release_compat_support import TRACE_RUNS_HERE, held_trace_is_left_out
from tests.trace_replay_record import RUNS, ask, replay, write_runs

REPLAY = TESTS / "trace_replay"
ANSWERS = replay().recorded()["answers"]
#: What Break reads of Trace's document, and what its tests read beside it.
READ = ("schema", "verdict", "direction", "test", "difference", "rows", "inputs", "guidance", "limits", "changes")


def _same(a: Any, b: Any, where: str) -> None:
    """Equal, and each number that is not whole within a relative 1e-9."""
    if isinstance(a, dict) and isinstance(b, dict):
        assert a.keys() == b.keys(), where
        for name in a:
            _same(a[name], b[name], f"{where}.{name}")
    elif isinstance(a, list) and isinstance(b, list):
        assert len(a) == len(b), where
        for n, (x, y) in enumerate(zip(a, b)):
            _same(x, y, f"{where}[{n}]")
    elif isinstance(a, float) and isinstance(b, float):
        assert math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12), (where, a, b)
    else:
        assert a == b, (where, a, b)


def _read_of(document: dict[str, Any]) -> dict[str, Any]:
    found = {name: document[name] for name in READ}
    found["changes"] = {"rows": sorted(({"case": r["config"]["case"], "flag": r["flag"]}
                                        for r in document["changes"]["rows"]), key=lambda r: str(r["case"]))}
    return found


def test_every_recorded_answer_is_the_installed_trace_s(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTHONPATH", raising=False)
    if not TRACE_RUNS_HERE:
        held_trace_is_left_out()
        return
    assert ANSWERS
    for n, (key, held) in enumerate(ANSWERS.items()):
        folder = tmp_path / str(n)
        folder.mkdir()
        done = ask(write_runs(folder, key), key)
        assert done.returncode == held["exit"], (key, done.stderr)
        _same(_read_of(json.loads(done.stdout)), _read_of(held["document"]), key)


def _replayed(folder: Path, key: str) -> Any:
    return ask(write_runs(folder, key), key, env={**os.environ, "PYTHONPATH": str(REPLAY)})


def test_the_replay_gives_the_recorded_answer_for_the_two_runs_asked_about(tmp_path: Path) -> None:
    from poisson_prove.store import Store

    key, held = next(iter(ANSWERS.items()))
    done = _replayed(tmp_path, key)
    assert done.returncode == held["exit"], done.stderr
    document = json.loads(done.stdout)
    assert _read_of(document) == _read_of(held["document"])
    store = Store(tmp_path / "store")
    for side, run in zip(("old", "new"), RUNS):
        assert document["runs"][side]["run_id"] == run
        assert document["runs"][side]["created_at"] == store.manifest(run).created_at
    assert document["gap_seconds"] > 0


def test_the_replay_refuses_runs_it_holds_no_answer_for_and_names_them(tmp_path: Path) -> None:
    key = json.dumps({"max_mde": 0.2, "new": {"k1": [1, 7, 0]}, "old": {"k1": [0, 7, 0]}}, sort_keys=True)
    assert key not in ANSWERS
    done = _replayed(tmp_path, key)
    assert done.returncode == 99 and done.stdout == ""
    assert key in done.stderr


def test_only_a_python_no_trace_runs_on_is_given_the_replay() -> None:
    ran = run_python("import importlib.util as u; print(u.find_spec('poisson_trace').origin)")
    assert ran.exit == 0, ran
    assert Path(ran.stdout.strip()).is_relative_to(REPLAY) is not TRACE_RUNS_HERE, ran
