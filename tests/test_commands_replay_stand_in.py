"""`replay` says whether the tool, its stand-in or neither ran on each call.

A write tool with a `stand_in` is never called: the stand-in runs in its place. The row of such a call says so, and does
not read as if the real tool had run, which for a tool that moves money would say that money moved.

- On the screen: `yes` for the tool, `no, its stand-in did` for the stand-in, `no` for neither.
- `--json` keeps `real_ran`, true when either ran, and has `stand_in_ran` beside it, true only for the stand-in.
- What a hunt stores of a call is unchanged.

The till here looks an order up and pays twice. Under a fault on the first payment one replay shows all three.
"""

from __future__ import annotations

import re

import pytest

from tests.commands_support import CODES, Project, cases, cli, json_document, project, stored
from tests.look_support import TERMINALS, strip

TILL = '''
from pathlib import Path

from poisson_prove import Episode


def look_up(order):
    return {"order": order, "owed": 40}


def pay(order, amount):
    Path("money-moved.txt").write_text(f"{order} {amount}", encoding="utf-8")
    return {"paid": amount}


def pretend_to_pay(order, amount):
    return {"paid": amount}


def till(cfg, seed):
    owed = look_up(cfg["id"])["owed"]
    unpaid = 0
    for part in (owed // 2, owed - owed // 2):
        try:
            pay(cfg["id"], part)
        except Exception:
            unpaid += part
    return Episode(outcome="unpaid" if unpaid else "paid", t=0.0, horizon=1.0, meta={"reply": "done"})
'''
FAULT = "tool:pay#1=error"


@pytest.fixture(scope="module")
def till(tmp_path_factory: pytest.TempPathFactory) -> Project:
    proj = project(tmp_path_factory.mktemp("till"), cases(6), entry="till:till", fails={"outcomes": ["unpaid"]},
                   vary={"tools": ["error"]},
                   tools={"look_up": {"class": "read", "at": "till:look_up"},
                          "pay": {"class": "write", "stand_in": "till:pretend_to_pay", "at": "till:pay"}})
    (proj.folder / "till.py").write_text(TILL, encoding="utf-8")
    for words in (("hunt", "--yes"), ("confirm", "--yes")):
        ran = cli(proj, *words)
        assert ran.exit == CODES["done"], ran
    assert f"  2  {FAULT} " in ran.out, ran
    return proj


def test_each_row_says_which_of_the_three_ran(till: Project) -> None:
    ran = cli(till, "replay", "2")
    assert ran.exit == CODES["done"], ran
    rows = [re.split(r" {2,}", line.strip()) for line in ran.out.splitlines()[1:]]
    assert rows == [["tool", "call", "change", "real tool ran"],
                    ["1", "look_up", "1", "none", "yes"],
                    ["2", "pay", "1", FAULT, "no"],
                    ["3", "pay", "2", "none", "no, its stand-in did"],
                    [f"{FAULT} first landed on call 1 of pay"]], ran
    assert not (till.folder / "money-moved.txt").exists()


def test_at_a_terminal_too(till: Project) -> None:
    ran = cli(till, "replay", "2", streams=TERMINALS)
    assert ran.exit == CODES["done"] and strip(ran.out).count("no, its stand-in did") == 1, ran


def test_the_document_keeps_real_ran_and_says_beside_it_that_the_stand_in_did(till: Project) -> None:
    ran = cli(till, "replay", "2", "--json")
    assert ran.exit == CODES["done"], ran
    assert json_document(ran)["calls"] == [
        {"tool": "look_up", "call": 1, "change": None, "real_ran": True, "stand_in_ran": False},
        {"tool": "pay", "call": 1, "change": FAULT, "real_ran": False, "stand_in_ran": False},
        {"tool": "pay", "call": 2, "change": None, "real_ran": True, "stand_in_ran": True}]


def test_a_stored_call_has_the_keys_it_had(till: Project) -> None:
    calls = [call for arm in ("confirm-1", "confirm-2") for row in stored(till, "till-1", arm)
             for call in row["meta"]["poisson_break"]["calls"]]
    assert {call["tool"] for call in calls} == {"look_up", "pay"}
    assert all(set(call) == {"tool", "call", "change", "real_ran"} for call in calls), calls
