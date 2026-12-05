"""When the system is loaded, and when Break wraps its tools: the preparation first, then the wrapping, at each call.

Invariants held here (each case in a fresh child, on the system under `src/`):
- BK18.30  The order of loading does not change what lands: the tool's module and the agent imported before the
           `Conditioned` is made, nothing imported until the preparation, or the agent imported inside the target,
           give the same landings and the same record. With a closure that took the tool when it loaded, the calls
           through it miss the run in the first two orders alike, and the record's `limits` holds `held elsewhere`;
           with no such closure it does not.
- BK18.33  The preparation comes first: making the `Conditioned` loads no module of the system, leaves `sys.path` as
           it was and needs neither of the system's variables; at each call the preparation is called exactly once,
           the first time before any module of the system is loaded, and the agent's client is built with what it
           set; with no preparation the first call is `tool refused` and the target is never called; what the
           preparation raises leaves the call as the same object, with nothing wrapped and the target never called.
- BK18.35  A fault of the user's own: registered by a module the agent imports, making the `Conditioned` on its name
           succeeds, the first call applies it, and `Conditioned.condition` is canonical from then on; registered by
           no module that is loaded, the first call is `unknown change`, its line holding the installed version, the
           target never called; `chosen` on a finding with that name, in a process that has not imported the module,
           gives `pinnable` false, `unknown change`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.reapply_support import SHOW_REFUSAL, child, finding_text, prepare_source, write_src

ONE = "tool:lookup_order#1=timeout"

HEAD = SHOW_REFUSAL + '''
import json, sys

def mine():
    return sorted(m for m in sys.modules if m == "my_app" or m.startswith("my_app."))

def calls(w):
    return [[c.tool, c.call, c.change, c.real_ran] for c in w.last.calls]

def record(w):
    return w.last.to_dict()
'''


def _run(root: Path, body: str) -> Any:
    return child(prepare_source(root) + HEAD + "\nfrom poisson_break.reapply import conditioned\n" + body, cwd=root)


# ---------------------------------------------------------------------------
# BK18.30
# ---------------------------------------------------------------------------

ORDERS = {
    "imported before": '''
prepare()
w = conditioned(target, CONDITION, settings=ROOT + "/break.toml", prepare=prepare)
''',
    "imported at the preparation": '''
w = conditioned(target, CONDITION, settings=ROOT + "/break.toml", prepare=prepare)
''',
    "imported inside the target": '''
def ready():
    if SRC not in sys.path:
        sys.path.insert(0, SRC)
    os.environ["MY_APP_KEY"] = "placeholder-key"
    os.environ["MY_APP_BASE"] = "http://model.invalid"
w = conditioned(target, CONDITION, settings=ROOT + "/break.toml", prepare=ready)
''',
}

RUN_TWICE = '''
out = []
for seed in (1, 2):
    w({"id": "k1", "input": "q"}, seed)
    out.append(record(w))
from my_app import agent
print(json.dumps({"records": out, "saw": [str(x) for x in agent.SAW]}))
'''


@pytest.mark.parametrize("order", sorted(ORDERS))
def test_bk18_30_the_order_of_loading_does_not_change_what_lands(tmp_path: Path, order: str) -> None:
    root = write_src(tmp_path / "app")
    out = _run(root, f"CONDITION = {ONE!r}\n" + ORDERS[order] + RUN_TWICE)
    for got in out["records"]:
        assert [(c["tool"], c["call"], c["change"], c["real_ran"]) for c in got["calls"]] == [
            ("lookup_order", 1, ONE, False)]
        assert got["landed"] is True
        assert got["limits"] == []
    assert out["saw"] == ["the lookup failed: ToolTimeout"] * 2


@pytest.mark.parametrize("order", ["imported before", "imported at the preparation"])
def test_bk18_30_calls_through_a_closure_miss_the_run_and_the_record_says_so(tmp_path: Path, order: str) -> None:
    root = write_src(tmp_path / "app", held=True)
    out = _run(root, f"CONDITION = {ONE!r}\n" + ORDERS[order] + RUN_TWICE + '''
import my_app.tools as tools
print(json.dumps({"asked": tools.ASKED}))
''')
    assert out["asked"] == ["q", "q"], "each run's call through the closure ran the real tool, past the run"


@pytest.mark.parametrize("order", ["imported before", "imported at the preparation"])
def test_bk18_30_a_held_tool_is_named_in_the_record_s_limits(tmp_path: Path, order: str) -> None:
    root = write_src(tmp_path / "app", held=True)
    out = _run(root, f"CONDITION = {ONE!r}\n" + ORDERS[order] + RUN_TWICE)
    for got in out["records"]:
        assert [(c["tool"], c["call"], c["change"]) for c in got["calls"]] == [("lookup_order", 1, ONE)]
        assert got["limits"] == ["held elsewhere"]


# ---------------------------------------------------------------------------
# BK18.33
# ---------------------------------------------------------------------------


def test_bk18_33_making_the_wrapper_loads_nothing_and_needs_no_variable(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app")
    out = _run(root, f'''
path = list(sys.path)
had = [n for n in ("MY_APP_KEY", "MY_APP_BASE") if n in os.environ]
w = conditioned(target, {ONE!r}, settings=ROOT + "/break.toml", prepare=prepare)
made = {{"modules": mine(), "path_same": sys.path == path, "had": had, "prepared": len(PREPARED)}}
for seed in (1, 2, 3):
    w({{"id": "k1", "input": "q"}}, seed)
from my_app import agent
print(json.dumps({{"made": made, "prepared": PREPARED, "built": agent.BUILT, "calls": calls(w)}}))
''')
    assert out["made"] == {"modules": [], "path_same": True, "had": [], "prepared": 0}
    assert len(out["prepared"]) == 3
    assert out["prepared"][0] == []
    assert out["built"] == {"key": "placeholder-key", "base": "http://model.invalid"}
    assert out["calls"] == [["lookup_order", 1, ONE, False]]


def test_bk18_33_with_no_preparation_the_first_call_is_tool_refused(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app")
    out = _run(root, f'''
called = []
w = conditioned(lambda cfg, seed: called.append(seed), {ONE!r}, settings=ROOT + "/break.toml")
try:
    w({{"id": "k1", "input": "q"}}, 1)
    refused = None
except Exception as wrong:
    refused = shown(wrong)
print(json.dumps({{"refused": refused, "called": called, "modules": mine()}}))
''')
    assert out["refused"]["reason"] == "tool refused"
    assert out["called"] == []
    assert out["modules"] == []


def test_bk18_33_what_the_preparation_raises_passes_as_it_is_with_nothing_wrapped(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app")
    out = _run(root, f'''
called = []
raised = RuntimeError("the preparation fell over")
def failing():
    prepare()
    raise raised
w = conditioned(lambda cfg, seed: called.append(seed), {ONE!r}, settings=ROOT + "/break.toml", prepare=failing)
try:
    w({{"id": "k1", "input": "q"}}, 1)
    same = False
except BaseException as wrong:
    same = wrong is raised
import my_app.tools as tools, my_app.agent as agent
print(json.dumps({{"same": same, "called": called, "reached": w.reached is None,
                   "wrapped": [hasattr(tools.lookup_order, "__wrapped__"), hasattr(agent.lookup_order, "__wrapped__")]}}))
''')
    assert out == {"same": True, "called": [], "reached": True, "wrapped": [False, False]}


# ---------------------------------------------------------------------------
# BK18.35
# ---------------------------------------------------------------------------

OWN = "tool:lookup_order#1-1=parcel_lost"
OWN_CANONICAL = "tool:lookup_order#1=parcel_lost"


def test_bk18_35_a_fault_registered_by_a_module_the_agent_imports_settles_at_the_first_call(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app", own_fault=True)
    out = _run(root, f'''
w = conditioned(target, {OWN!r}, settings=ROOT + "/break.toml", prepare=prepare)
before = w.condition
w({{"id": "k1", "input": "q"}}, 1)
after = w.condition
w({{"id": "k1", "input": "q"}}, 2)
from my_app import agent
print(json.dumps({{"before": before, "after": after, "later": w.condition, "calls": calls(w),
                   "saw": [str(x) for x in agent.SAW], "record_name": w.last.condition}}))
''')
    assert out["before"] == OWN
    assert out["after"] == OWN_CANONICAL and out["later"] == OWN_CANONICAL
    assert out["record_name"] == OWN_CANONICAL
    assert out["calls"] == [["lookup_order", 1, OWN_CANONICAL, False]]
    assert out["saw"] == ["Your parcel was lost."] * 2


def test_bk18_35_a_fault_no_loaded_module_registers_is_unknown_change_at_the_first_call(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app")
    out = _run(root, f'''
import poisson_break
called = []
w = conditioned(lambda cfg, seed: called.append(seed), {OWN!r}, settings=ROOT + "/break.toml", prepare=prepare)
try:
    w({{"id": "k1", "input": "q"}}, 1)
    refused = None
except Exception as wrong:
    refused = shown(wrong)
print(json.dumps({{"refused": refused, "called": called, "version": poisson_break.__version__}}))
''')
    assert out["refused"]["reason"] == "unknown change"
    assert out["version"] in out["refused"]["text"]
    assert "\n" not in out["refused"]["text"]
    assert out["called"] == []


def test_bk18_35_chosen_on_that_name_without_the_module_is_not_pinnable(tmp_path: Path) -> None:
    path = tmp_path / "finding.toml"
    path.write_text(finding_text(condition=OWN_CANONICAL), encoding="utf-8")
    out = child(f'''
import json
from poisson_break.reapply import chosen
got = chosen({str(path)!r})
print(json.dumps([got.pinnable, got.why_not, got.condition]))
''', cwd=tmp_path)
    assert out == [False, "unknown change", OWN_CANONICAL]
