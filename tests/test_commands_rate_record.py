"""What a rate writes, and when: its design before its first run, its rows in the record every run has, its result once.

- BD.15  the design is on disk before the first run
- BD.32  a row says it is a rate's, and holds the share of its condition under the mix
- BD.33  the run's record gains no key, and a rate writes no proposals
- BD.34  a rate's `hunt.json` holds its kind and the whole mix
- BD.35  a rate's one arm says what the probability in its rows is
- BD.36  a rate's row finds its share by its changes, whatever its name says
- BD.39  a rate opens no socket
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from tests.commands_support import stored
from tests.rate_support import (
    RATE,
    RATE_FIELDS,
    SEED,
    WEIGHTS,
    about,
    cases,
    document_of,
    hunt_file,
    measured,
    module,
    project,
    read_json,
    rows,
    script,
)
from tests.test_hunt_rows import CALL_FIELDS, CHANGE_FIELDS, SIGNAL_FIELDS, published

ARM_LINE = {"stage": "rate", "condition": None, "cases": None, "repeats": 1, "draws": 50,
            "probability_kind": "each_draw"}


@pytest.mark.parametrize("weights, kind", [(WEIGHTS, "declared"), (None, "default")], ids=["declared", "default"])
def test_bd15_the_design_is_on_disk_before_the_first_run(tmp_path: Path, weights: dict[str, str] | None, kind: str) -> None:
    """BD.15 and BD.34. The agent copies the folder of hunts as its first act of the first run. The copy holds the
    whole design: the mix, the number of draws, the seed, the kind, the arm. The result is not there yet."""
    p = project(tmp_path, weights=weights, name="busy hours" if weights else None)
    copied = tmp_path / "copied"
    script(p, copy={"at": 1, "to": str(copied)})
    measured(p)
    design, held = read_json(copied / RATE / "rate.json"), read_json(copied / RATE / "hunt.json")
    assert design == {"schema": "poisson_break.rate/1", "number": 1, "state": "unfinished",
                      "distribution": held["distribution"]["id"], "design": "draws_with_repeats", "draws": 50,
                      "seed": SEED, "cases": 2, "result": None}
    assert tuple(design) == RATE_FIELDS
    assert held["kind"] == "rate" and held["distribution"]["kind"] == kind
    if weights:
        assert held["distribution"] == document_of(weights, name="busy hours")
    assert held["arms"] == {f"{RATE}-rate": ARM_LINE} and held["stages"] == ["rate"]
    assert held["cases"] == ["k1", "k2"]

    after = about(p)
    assert {key: after[key] for key in RATE_FIELDS if key not in ("state", "result")} == {
        key: design[key] for key in RATE_FIELDS if key not in ("state", "result")}
    assert tuple(after) == RATE_FIELDS and after["state"] == "finished"
    assert hunt_file(p) == held, "nothing of the hunt's file moves once the first run has started"


def test_bd32_a_row_holds_its_conditions_share_of_the_mix(tmp_path: Path) -> None:
    """BD.32. Weights of 0.5, 1.5 and 3 are shares of 0.1, 0.3 and 0.6: neither one over the three conditions, nor the
    weights as a file writes them."""
    shares = {"": 0.6, "tool:lookup_order#1=error": 0.3, "tool:lookup_order#1=timeout": 0.1}
    p = project(tmp_path, weights={"tool:lookup_order#1=timeout": "0.5", "tool:lookup_order#1=error": "1.5",
                                   "no change": "3"})
    measured(p)
    held = rows(p)
    assert {one["condition"] for one in held} == set(shares)
    for one in held:
        assert one["record"]["selection"] == {"strategy": "base", "probability": shares[one["condition"]]}
        assert (one["record"]["stage"], one["record"]["arm"]) == ("rate", f"{RATE}-rate")
        assert one["record"]["hunt"] == RATE and one["rate"] == 1


def test_bd33_a_rates_rows_are_the_record_every_run_has(tmp_path: Path) -> None:
    """BD.33. No key is added to a run's record, at any depth; and a rate, which searches for nothing, leaves no file
    of proposals or candidates."""
    p = project(tmp_path)
    script(p, failed=[1, 2, 3])
    measured(p)
    key, top, nested = published()
    for row in stored(p, RATE, "rate"):
        assert set(row["meta"]) == {key, "case_id"}
        held = row["meta"][key]
        assert sorted(held) == sorted(top) and held["schema"] == "poisson_break.run/1"
        for table, fields in nested.items():
            assert sorted(held[table]) == sorted(fields)
        assert sorted(held["failure"]["signals"]) == sorted(SIGNAL_FIELDS)
        assert all(sorted(change) == sorted(CHANGE_FIELDS) for change in held["condition"]["changes"])
        assert all(sorted(call) == sorted(CALL_FIELDS) for call in held["calls"])
    assert sorted(path.name for path in p.hunt(RATE).iterdir()) == [
        "commands.json", "hunt.json", "rate.json", "store"]


def test_bd36_a_rates_row_finds_its_share_by_its_changes(tmp_path: Path) -> None:
    """BD.36. Each row's share is its reduced weight over the total, and it is found with the row's name blanked and
    the row read from its JSON, as someone who holds only the record has it."""
    p = project(tmp_path)
    measured(p)
    weight = {"": 6, "tool:lookup_order#1=error": 3, "tool:lookup_order#1=timeout": 1}
    for one in rows(p):
        record = copy.deepcopy(one["record"])
        record["condition"]["name"] = ""
        answer = module().base_probability(json.loads(json.dumps(record)), p.hunt(RATE))
        assert (answer.state, answer.weight, answer.total) == ("in_mix", weight[one["condition"]], 10)
        assert (answer.distribution, answer.kind) == (hunt_file(p)["distribution"]["id"], "declared")
        assert answer.probability_kind == "each_draw"
        assert answer.weight / answer.total == one["record"]["selection"]["probability"]


NO_SOCKET = """
import socket, sys
from poisson_break.cli import main

def refuse(*args, **kwargs):
    raise RuntimeError("a socket was made")

socket.socket.__init__ = refuse
sys.exit(main(sys.argv[1:], prog="poisson-break"))
"""


def test_bd39_a_rate_makes_no_socket(tmp_path: Path) -> None:
    """BD.39. A rate made, finished and shown in a process where making a socket at all raises."""
    import subprocess
    import sys

    from tests.commands_support import child_env

    p = project(tmp_path, cases(2))
    for words in (["rate", "--yes"], ["rate"], ["rate", "--again", "--yes", "--json"]):
        ran = subprocess.run([sys.executable, "-c", NO_SOCKET, *words], cwd=p.folder, env=child_env(p), timeout=120,
                             capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
        assert ran.returncode == 0 and "socket" not in ran.stderr, ran.stderr
    assert len(p.runs()) == 100
