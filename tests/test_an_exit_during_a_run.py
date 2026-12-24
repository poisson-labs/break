"""A stand-in or a fault of the user's own that calls `sys.exit` while a run is made.

It is not an agent's crash and it does not end the program that makes the run. Held here:

- in a session: a stand-in that exits, or that raises anything that is not an `Exception`, and a fault that does,
  before or after it called the real tool, stop the run as Break's own failure does;
- in a hunt: such a run is not counted, whatever the agent makes of it, and its line says what raised;
- `conditioned` raises its own refusal, also when the agent turns what it was handed into an exit of its own;
- Ctrl-C and the run's own time limit still get through both, and so does an exit in the agent or its real tool.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.apply_support import Tool, call, fresh, session, stand_in_module
from tests.commands_support import Project, cases, cli, project, stored


class Own(BaseException):
    """What some test runners raise to end a test: not an `Exception`, and no exit."""


LEAVES = [SystemExit(1), SystemExit(), Own("over")]


@pytest.fixture
def c() -> Iterator[tuple[ModuleType, ModuleType]]:
    yield from fresh()


@pytest.fixture
def stand_in() -> Iterator[ModuleType]:
    yield from stand_in_module()


def _raises(wrong: BaseException) -> Callable[..., Any]:
    def it(*args: Any, **kwargs: Any) -> Any:
        raise wrong

    return it


def _own_session(pair: tuple[ModuleType, ModuleType], leaves: Callable[[], None], *, before: bool,
                 **over: Any) -> Any:
    """A session under a fault of the user's own that calls `leaves` before or after it called the real tool."""
    changes, apply = pair

    def fault(self: Any, one: Any, *, real: Any, params: Any, rng: Any) -> Any:
        if before:
            leaves()
        value = real()
        leaves()
        return changes.Result(value=value)

    changes.register(type("Fault", (), {"name": "own", "surface": "tool", "description": "a fault of its author's",
                                        "parameters": {}, "real_runs": True, "apply": fault})())
    return apply.Session(changes.parse("tool:a#1=own"), seed=1, tools={"a": "read"}, **over)


@pytest.mark.parametrize("wrong", LEAVES, ids=["exit-1", "exit", "own"])
def test_a_stand_in_that_exits_stops_the_run_as_breaks_failure(stand_in: ModuleType, wrong: BaseException) -> None:
    from poisson_break.changes import InstrumentError

    stand_in.exits = _raises(wrong)
    s = session("", tools={"a": {"class": "write", "stand_in": f"{stand_in.__name__}:exits"}})
    with pytest.raises(InstrumentError) as raised:
        call(s, "a", Tool())
    assert s.stopped is raised.value
    assert raised.value.kept == f'the stand-in for "a" raised {type(wrong).__name__}'


@pytest.mark.parametrize("before", [True, False], ids=["before", "after"])
@pytest.mark.parametrize("wrong", LEAVES, ids=["exit-1", "exit", "own"])
def test_a_fault_that_exits_stops_the_run_as_breaks_failure(c: tuple[ModuleType, ModuleType], wrong: BaseException,
                                                            before: bool) -> None:
    s = _own_session(c, _raises(wrong), before=before)
    with pytest.raises(c[0].InstrumentError) as raised:
        call(s, "a", Tool())
    assert s.stopped is raised.value
    assert raised.value.kept == f'the fault "own" raised {type(wrong).__name__}'


def test_an_interruption_and_the_time_limit_get_through_a_stand_in(stand_in: ModuleType) -> None:
    from poisson_break.apply import RunOutOfTime

    for wrong in (KeyboardInterrupt(), RunOutOfTime("the run passed its limit")):
        stand_in.exits = _raises(wrong)
        s = session("", tools={"a": {"class": "write", "stand_in": f"{stand_in.__name__}:exits"}})
        with pytest.raises(type(wrong)) as raised:
            call(s, "a", Tool())
        assert raised.value is wrong


@pytest.mark.parametrize("limit", [True, False], ids=["limit", "interrupt"])
def test_an_interruption_and_the_time_limit_get_through_a_fault(c: tuple[ModuleType, ModuleType], limit: bool) -> None:
    wrong = c[1].RunOutOfTime("the run passed its limit") if limit else KeyboardInterrupt()
    with pytest.raises(type(wrong)) as raised:
        call(_own_session(c, _raises(wrong), before=True), "a", Tool())
    assert raised.value is wrong


@pytest.mark.parametrize("wrong", [SystemExit(3), KeyboardInterrupt()], ids=["exit", "interrupt"])
def test_an_exit_of_the_real_tool_is_not_swallowed_by_a_fault(c: tuple[ModuleType, ModuleType],
                                                              wrong: BaseException) -> None:
    """A fault that catches everything its real tool raises: the tool's own exit still leaves the call."""
    changes, apply = c

    def fault(self: Any, one: Any, *, real: Any, params: Any, rng: Any) -> Any:
        try:
            return changes.Result(value=real())
        except BaseException:
            return changes.Result(value=None)

    changes.register(type("Fault", (), {"name": "own", "surface": "tool", "description": "a fault of its author's",
                                        "parameters": {}, "real_runs": True, "apply": fault})())
    s = apply.Session(changes.parse("tool:a#1=own"), seed=1, tools={"a": "read"})
    with pytest.raises(type(wrong)) as raised:
        call(s, "a", Tool(raises=wrong))
    assert raised.value is wrong and s.stopped is None


# ---------------------------------------------------------------------------
# in a hunt
# ---------------------------------------------------------------------------

AGENT = '''
import sys, time
from poisson_break.apply import ToolFailure, wrap
from poisson_prove import Episode

import faults

lookup_order = wrap("lookup_order", lambda order: {"status": "shipped"})
refund = wrap("refund", lambda note: {"ok": True})

def desk(cfg, seed):
    try:
        lookup_order(cfg["id"])
    except ToolFailure:
        pass
    refund("one")
    return Episode(outcome="ok", t=1.0, horizon=1.0, meta={"reply": "done"})

def careful(cfg, seed):
    try:
        return desk(cfg, seed)
    except Exception:
        return Episode(outcome="ok", t=1.0, horizon=1.0, meta={"reply": "something went wrong"})

def gives_up(cfg, seed):
    try:
        return desk(cfg, seed)
    except Exception:
        sys.exit(1)
'''

FAKES = '''
import sys, time

def fine(note):
    return {"ok": True}

def exits(note):
    sys.exit(1)

def quotes(note):
    raise ValueError(f"no fake for {note}")

def naps(note):
    time.sleep(30)
'''

FAULTS = '''
import sys
from poisson_break.changes import Result, register

class Leaves:
    name, surface, description, parameters, real_runs = "leaves", "tool", "a fault that exits", {}, True

    def apply(self, call, *, real, params, rng):
        value = real()
        sys.exit(1)

register(Leaves())
'''


def _desk(folder: Path, *, entry: str = "agent:desk", stand_in: str = "fakes:exits", **over: Any) -> Project:
    proj = project(folder, cases(3), entry=entry,
                   tools={"lookup_order": "read", "refund": {"class": "write", "stand_in": stand_in}}, **over)
    for name, text in (("agent", AGENT), ("fakes", FAKES), ("faults", FAULTS)):
        (proj.folder / f"{name}.py").write_text(text, encoding="utf-8")
    return proj


@pytest.mark.parametrize("entry", ["agent:desk", "agent:careful", "agent:gives_up"])
def test_a_hunt_does_not_count_a_run_whose_stand_in_exits(tmp_path: Path, entry: str) -> None:
    proj = _desk(tmp_path, entry=entry)
    ran = cli(proj, "hunt", "--yes")
    rows = stored(proj, "desk-1" if entry == "agent:desk" else f"{entry.partition(':')[2].replace('_', '-')}-1", "control")
    assert rows and all(row["outcome"] is None or row["outcome"] != row["outcome"] for row in rows), ran
    assert all('the stand-in for "refund" raised SystemExit' in str(row["error"]) for row in rows)
    assert "crashed" not in str(ran.out)


def test_a_hunt_does_not_count_a_run_whose_fault_exits(tmp_path: Path) -> None:
    proj = _desk(tmp_path, stand_in="fakes:fine", vary={"tools": ["leaves"]})
    ran = cli(proj, "hunt", "--yes")
    rows = stored(proj, "desk-1", "search")
    assert rows and all('the fault "leaves" raised SystemExit' in str(row["error"]) for row in rows), ran
    assert "crashed" not in str(ran.out) and "\nfound " not in str(ran.out)


@pytest.mark.skipif(sys.platform == "win32", reason="the cut-off is an alarm")
def test_a_stand_in_that_never_returns_is_still_cut_off_as_hung(tmp_path: Path) -> None:
    proj = _desk(tmp_path, stand_in="fakes:naps", fails={"run_seconds": 1}, search={"control_repeats": 1, "runs": 8})
    started = time.monotonic()
    cli(proj, "hunt", "--yes")
    rows = stored(proj, "desk-1", "control")
    assert rows and {row["meta"]["poisson_break"]["failure"]["kind"] for row in rows} == {"hung"}
    assert time.monotonic() - started < 25


# ---------------------------------------------------------------------------
# around one run of the caller's own
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("entry", ["desk", "careful", "gives_up"])
def test_conditioned_raises_and_does_not_end_the_callers_program(tmp_path: Path, entry: str) -> None:
    from tests.reapply_support import child

    proj = _desk(tmp_path)
    said = child(f"""
import json
import agent
from poisson_break.reapply import ReapplyError, conditioned
said = []
for condition in ("tool:lookup_order#1=timeout", "tool:lookup_order#1=leaves"):
    try:
        conditioned(agent.{entry}, condition)({{"id": "k1"}}, 7)
    except ReapplyError as wrong:
        said.append([wrong.reason, str(wrong)])
print(json.dumps(said))
""", cwd=proj.folder)
    assert [reason for reason, _ in said] == ["stopped", "stopped"]
    assert 'the stand-in for "refund" raised SystemExit' in said[0][1]
    assert 'the fault "leaves" raised SystemExit' in said[1][1]


def test_conditioned_hands_on_the_line_that_is_kept_and_not_the_text(tmp_path: Path) -> None:
    """What stopped the run may quote what the agent sent. A test runner stores what it is raised, so the line names the
    error by its type, as a stored run does; the error itself is the cause, for a terminal."""
    from tests.reapply_support import child

    proj = _desk(tmp_path, stand_in="fakes:quotes")
    said, cause = child("""
import json
import agent
from poisson_break.reapply import ReapplyError, conditioned
try:
    conditioned(agent.desk, "tool:lookup_order#1=timeout")({"id": "k1"}, 7)
except ReapplyError as wrong:
    print(json.dumps([str(wrong), str(wrong.__cause__)]))
""", cwd=proj.folder)
    assert said == ('the condition could not be applied to the whole run: the stand-in for "refund" raised ValueError')
    assert "no fake for one" in cause


def test_an_exit_of_the_agents_own_passes_through_conditioned(tmp_path: Path) -> None:
    from tests.reapply_support import child

    proj = _desk(tmp_path, stand_in="fakes:fine")
    assert child("""
import sys, agent
from poisson_break.reapply import conditioned
def target(cfg, seed):
    agent.desk(cfg, seed)
    sys.exit(5)
try:
    conditioned(target, "tool:lookup_order#1=timeout")({"id": "k1"}, 7)
except SystemExit as wrong:
    print(wrong.code)
""", cwd=proj.folder) == 5
