"""`python -m poisson_trace` on a Python no Trace runs on: what the real Trace printed for runs with the same counts.

The commands' tests hunt, confirm and recheck with the Trace installed beside Break. On a Python later than any Trace
runs on there is none, and Break refuses `confirm` and `recheck` there, which its own tests hold. What those two
commands, and every command that reads a finding, print and store is Break's work on that Python too, so there the
child processes the tests start find this package (`tests/_guard/sitecustomize.py`), and every one of those tests runs
as it does elsewhere. A test that hides Trace from a child hides this as well.

It computes no statistic and knows no other answer. It takes the call Break makes, and counts each case's failed runs,
runs with an outcome and runs with none in the two runs named. `tests/trace_recorded/commands.jsonl` holds what Trace
printed for the same counts, without the two runs' names and times and the store's path; those are filled in from the
store asked about, the time between the runs among them. Counts with no recorded answer are an exit of 99 and a line
naming them and the command that records one. `tests/test_trace_replay.py` holds every recorded answer to the Trace
installed, on each Python it runs on.
"""

from __future__ import annotations

import datetime
import json
import platform
import sys
from pathlib import Path
from typing import Any

RECORDED = Path(__file__).resolve().parents[2] / "trace_recorded" / "commands.jsonl"
FLAGS = ("--store", "--event", "--inputs", "--max-mde")


def recorded() -> dict[str, Any]:
    """The Trace the answers are from, and each answer by its key."""
    first, *lines = RECORDED.read_text(encoding="utf-8").splitlines()
    return {"trace": json.loads(first)["trace"], "answers": {(held := json.loads(x))["key"]: held for x in lines}}


def counts(store: Any, run: str) -> dict[str, list[int]]:
    """Each case's failed runs, runs with an outcome and runs with none, as the store holds them."""
    found: dict[str, list[int]] = {}
    for row in store.read(run).to_dict("records"):
        held = found.setdefault(str(row["meta"]["poisson_break"]["case"]), [0, 0, 0])
        outcome = row["outcome"]
        if outcome is None or outcome != outcome:
            held[2] += 1
        else:
            held[1] += 1
            held[0] += outcome == "failed"
    return found


def key_of(old: dict[str, list[int]], new: dict[str, list[int]], max_mde: float) -> str:
    return json.dumps({"old": old, "new": new, "max_mde": max_mde}, sort_keys=True)


def filled(document: dict[str, Any], store: Any, path: str, old: str, new: str) -> dict[str, Any]:
    """The recorded document with what belongs to the two runs asked about: their names, when each was made and how far
    apart, and where the store is."""
    made = {}
    for side, run in (("old", old), ("new", new)):
        manifest = store.manifest(run)
        document["runs"][side].update(run_id=run, target_id=manifest.target_id, created_at=manifest.created_at)
        made[side] = datetime.datetime.fromisoformat(manifest.created_at.replace("Z", "+00:00"))
    document["prove"]["store"] = path
    document["gap_seconds"] = (made["new"] - made["old"]).total_seconds()
    return document


def main(argv: list[str]) -> int:
    held = recorded()
    if argv == ["--version"]:
        import importlib.metadata

        print(f"poisson-trace {held['trace']} (poisson-prove {importlib.metadata.version('poisson-prove')}, "
              f"Python {platform.python_version()})")
        return 0
    words = list(argv[3:])
    as_json = "--json" in words
    if as_json:
        words.remove("--json")
    given = dict(zip(words[::2], words[1::2]))
    if (argv[:1] != ["fix-check"] or not as_json or len(words) != 2 * len(FLAGS) or set(given) != set(FLAGS)
            or given["--event"] != "failed" or given["--inputs"] != "all"):
        print(f"error: the recorded answers are to the call Break makes, not to {argv!r}", file=sys.stderr)
        return 2
    from poisson_prove.store import Store

    old, new, path = argv[1], argv[2], given["--store"]
    store = Store(path)
    key = key_of(counts(store, old), counts(store, new), float(given["--max-mde"]))
    answer = held["answers"].get(key)
    if answer is None:
        print(f"no answer of Trace's is recorded for these runs; on a Python Trace runs on, record one with: "
              f"python -m tests.trace_replay_record '{key}'", file=sys.stderr)
        return 99
    print(json.dumps(filled(answer["document"], store, path, old, new), indent=2))
    return int(answer["exit"])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
