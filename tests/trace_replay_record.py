"""Records what the installed Trace prints for two runs with given counts, for `tests/trace_replay`.

    python -m tests.trace_replay_record 'KEY' ...     adds an answer for each key
    python -m tests.trace_replay_record --again       asks again for every answer held

from the repository's root, on a Python Trace runs on. A key is the counts of the two runs and the largest difference
worth finding, as the replay prints it when it has no answer. The two runs are made here, in a temporary store: rows
with those outcomes and nothing else, which is all that Trace's test reads of a run.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType
from typing import Any

from tests.conftest import TESTS

RUNS = ("hunt-old", "hunt-new")


def replay() -> ModuleType:
    """The replay's module, loaded by its path: its package has the name of Trace's own."""
    spec = importlib.util.spec_from_file_location("trace_replay_main",
                                                  TESTS / "trace_replay" / "poisson_trace" / "__main__.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_runs(folder: Path, key: str) -> Path:
    """A store under `folder` holding the two runs a key counts."""
    from poisson_prove import Episode
    from poisson_prove.store import EpisodeRecord, RunManifest, Store

    asked = json.loads(key)
    store = Store(folder / "store")
    for run, side in zip(RUNS, ("old", "new")):
        store.create_run(RunManifest(run_id=run, target_id="tests:replay", t_unit="seconds", run_salt="replay",
                                     axis_types={"case": "categorical"}, backend="poisson-break",
                                     environment={"hunt": "hunt", "stage": "confirm"}))
        seed = 0
        for case, (failed, with_outcome, none) in asked[side].items():
            assert none == 0, "a run with no outcome is not made here"
            for n in range(with_outcome):
                episode = Episode(outcome="failed" if n < failed else "ok", t=0.0, horizon=1.0,
                                  meta={"poisson_break": {"case": case}, "case_id": case})
                store.append(run, [EpisodeRecord.from_episode(episode, run_id=run, config={"case": case}, seed=seed,
                                                              replicate_index=n, wall_time=0.0)])
                seed += 1
        store.mark_complete(run)
    return folder / "store"


def ask(store: Path, key: str, *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """`python -m poisson_trace fix-check` on the two runs, with the words Break gives it."""
    return subprocess.run([sys.executable, "-m", "poisson_trace", "fix-check", *RUNS, "--inputs", "all", "--event",
                           "failed", "--max-mde", repr(float(json.loads(key)["max_mde"])), "--store", str(store),
                           "--json"], cwd=store.parent, env=env, capture_output=True, text=True, timeout=240)


def without_the_machine_s(document: dict[str, Any]) -> dict[str, Any]:
    """The document without what belongs to the runs it was made from: their names and times, the repeats they were
    declared with, the line that names them, and the store's path. Break reads none of these but the time between."""
    for side in ("old", "new"):
        for name in ("run_id", "run_name", "target_id", "created_at", "declared_repeats"):
            document["runs"][side].pop(name)
    for name in ("gap_seconds", "next"):
        document.pop(name, None)
    document["prove"].pop("store")
    return document


def main(argv: list[str]) -> int:
    import importlib.metadata

    path = replay().RECORDED
    held = list(replay().recorded()["answers"]) if path.exists() else []
    keys = [k for k in held if argv == ["--again"] or k not in argv] + [k for k in argv if k != "--again"]
    lines = [json.dumps({"trace": importlib.metadata.version("poisson-trace")})]
    for key in keys:
        with tempfile.TemporaryDirectory() as folder:
            done = ask(write_runs(Path(folder), key), key)
        assert done.stdout, done.stderr
        lines.append(json.dumps({"key": key, "exit": done.returncode,
                                 "document": without_the_machine_s(json.loads(done.stdout))}))
    path.write_text("\n".join([lines[0], *sorted(lines[1:])]) + "\n", encoding="utf-8")
    print(f"{len(keys)} answers in {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
