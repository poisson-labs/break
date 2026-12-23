"""What the settings name and Break cannot use is refused before any run, in one line, and in the same words by
`doctor` and `hunt`.

A project's own modules hold each kind of mistake: a module that exits as it is imported, a name that is not there,
something that cannot be called, and an async function, as the check of `[fails] own`, as a tool's `stand_in` and as a
strategy. No target is ever run: the agent here writes a file when it is.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import (Project, cases, cli, hunt_names, json_document, nexts, project, refused_once, strip,
                                    verdict)
from tests.conftest import run_python

FILES = {
    "agent.py": '''
from pathlib import Path

from poisson_break.apply import wrap
from poisson_prove import Episode

lookup_order = wrap("lookup_order", lambda order: "shipped")
refund = wrap("refund", lambda order: "refunded")

def desk(cfg, seed):
    Path("ran").write_text("yes")
    lookup_order(cfg["id"])
    refund(cfg["id"])
    return Episode(outcome="ok", t=1.0, horizon=1.0, meta={"reply": "done"})
''',
    "exits.py": "import sys\nsys.exit(0)\n",
    "says_why.py": "raise SystemExit('FAKES_URL is not set')\n",
    "stopped.py": "raise KeyboardInterrupt\n",
    "mine.py": '''
items = []

def check(run):
    return None

async def acheck(run):
    return None

class Asks:
    async def __call__(self, run):
        return None

asks = Asks()

def fake(order):
    return "refunded"

async def afake(order):
    return "refunded"

class Search:
    async def propose(self, seen, budget, *, rng):
        return []
''',
}


def proj_with(folder: Path, *, own: str = "mine:check", stand_in: str = "mine:fake", strategy: str = "screen") -> Project:
    proj = project(folder, cases(3), entry="agent:desk", fails={"own": own}, search={"strategy": strategy},
                   vary={"tools": ["error"]},
                   tools={"lookup_order": "read", "refund": {"class": "write", "stand_in": stand_in}})
    for name, text in FILES.items():
        (proj.folder / name).write_text(text, encoding="utf-8")
    return proj


def refusals(proj: Project) -> tuple[str, str]:
    """What `doctor` says and what `hunt` says, each once, with nothing run, made or left."""
    ran = cli(proj, "doctor")
    assert ran.exit == 4, ran
    word, doctors = verdict(ran)
    assert word == "not ready", ran
    hunts = refused_once(cli(proj, "hunt", "--yes"), 1).removeprefix("error: ")
    assert not (proj.folder / "ran").exists() and hunt_names(proj) == []
    return doctors, hunts


STAND_IN = 'the stand-in for "refund", '
CHECK = "your check, "

BAD: list[Any] = [
    pytest.param({"stand_in": "exits:fake"}, STAND_IN + '"exits:fake", could not be loaded (SystemExit: 0)',
                 id="a stand-in's module exits"),
    pytest.param({"stand_in": "says_why:fake"},
                 STAND_IN + '"says_why:fake", could not be loaded (SystemExit: FAKES_URL is not set)',
                 id="a stand-in's module exits and says why"),
    pytest.param({"stand_in": "mine:items"}, STAND_IN + '"mine:items", is a list, not something that can be called',
                 id="a stand-in is a list"),
    pytest.param({"stand_in": "mine:afake"},
                 STAND_IN + '"mine:afake", is async, and Break calls a tool and reads what it returns',
                 id="a stand-in is async"),
    pytest.param({"own": "exits:check"}, CHECK + '"exits:check", could not be loaded (SystemExit: 0)',
                 id="a check's module exits"),
    pytest.param({"own": "mine:nothing"},
                 CHECK + '"mine:nothing", could not be loaded (AttributeError: module \'mine\' has no attribute \'nothing\')',
                 id="a check is not there"),
    pytest.param({"own": "mine:items"}, CHECK + '"mine:items", is a list, not something that can be called',
                 id="a check is a list"),
    pytest.param({"own": "mine:acheck"},
                 CHECK + '"mine:acheck", is async, and Break calls a plain function and reads what it returns: name a '
                 "plain function that runs it, such as def check(run): return asyncio.run(acheck(run))",
                 id="a check is async"),
    pytest.param({"own": "mine:asks"},
                 CHECK + '"mine:asks", is async, and Break calls a plain function and reads what it returns: name a '
                 "plain function that runs it, such as def check(run): return asyncio.run(asks(run))",
                 id="a check is an object with an async call"),
    pytest.param({"strategy": "exits:Search"},
                 'the strategy "exits:Search" could not be loaded: importing exits raised SystemExit: 0',
                 id="a strategy's module exits"),
    pytest.param({"strategy": "mine:Search"},
                 'the strategy "mine:Search" has an async propose, and Break calls a plain one and reads the proposals '
                 "it returns: run the async one inside it, such as def propose(self, seen, budget, *, rng): return "
                 "asyncio.run(self.search(seen, budget, rng=rng))", id="a strategy's propose is async"),
]


@pytest.mark.parametrize("way, line", BAD)
def test_doctor_and_hunt_refuse_it_in_the_same_words(tmp_path: Path, way: dict[str, str], line: str) -> None:
    doctors, hunts = refusals(proj_with(tmp_path, **way))
    assert doctors == hunts == line


def test_what_is_right_is_ready(tmp_path: Path) -> None:
    """The project the mistakes are made in: with none, it is ready and hunts."""
    proj = proj_with(tmp_path)
    assert verdict(cli(proj, "doctor"))[0] == "ready"
    assert cli(proj, "hunt", "--yes").exit == 0
    assert (proj.folder / "ran").exists()


def test_a_stand_in_s_module_that_exits_leaves_a_document_under_json(tmp_path: Path) -> None:
    """It printed nothing at all, and a CI step on the exit code passed."""
    ran = cli(proj_with(tmp_path, stand_in="exits:fake"), "doctor", "--json")
    assert ran.exit == 4, ran
    document = json_document(ran)
    assert document["verdict"] == "not ready"
    assert document["sentence"] == STAND_IN + '"exits:fake", could not be loaded (SystemExit: 0)'
    assert nexts(cli(proj_with(tmp_path, stand_in="exits:fake"), "doctor")) == ["poisson-break doctor"]


@pytest.mark.parametrize("way", [{"stand_in": "stopped:fake"}, {"own": "stopped:check"}], ids=["stand-in", "check"])
def test_ctrl_c_while_a_module_loads_still_gets_through(tmp_path: Path, way: dict[str, str]) -> None:
    ran = cli(proj_with(tmp_path, **way), "doctor")
    assert ran.exit == 130, ran
    assert strip(ran.out).startswith("stopped"), ran


def test_conditioned_refuses_a_stand_in_s_module_that_exits_and_the_program_goes_on(tmp_path: Path) -> None:
    proj = proj_with(tmp_path, stand_in="exits:fake")
    ran = run_python(f"""
import os, sys
os.chdir({str(proj.folder)!r})
sys.path.insert(0, {str(proj.folder)!r})
from poisson_break.reapply import conditioned
import agent
try:
    conditioned(agent.desk, "tool:lookup_order#1=error", settings="break.toml")({{"id": "a", "input": "x"}}, 1)
except ValueError as wrong:
    print(" ".join(str(wrong).split()))
print("the program went on")
""")
    assert ran.exit == 0, ran.stderr
    line, last = ran.stdout.strip().splitlines()
    assert line == STAND_IN + '"exits:fake", could not be loaded (SystemExit: 0)'
    assert last == "the program went on"
    assert not (proj.folder / "ran").exists()
