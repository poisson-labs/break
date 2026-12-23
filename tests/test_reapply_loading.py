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

Held here too, of an agent that the target imports inside itself: a fault of its own is refused at every call, in a line
that says to import the module that registers it in `prepare`, and with that the same agent runs; and `reached` is right
after the first call, however the target ended, with a tool that has an `at` line not asked for again.

And of the folders of a call: it runs in a process whose own folder is gone, and the settings file's folder stays on the
import path after it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.reapply_support import SHOW_REFUSAL, child, finding_text, prepare_source, write_src

# One tool a `wrap` line reaches, above one an `at` line does.
SRC_SETTINGS_ONE_OF_EACH = '''version = 1

[target]
kind = "rollout"
entry = "my_app.agent:run"

[tools]
check_stock = "read"
lookup_order = { class = "read", at = "my_app.tools:lookup_order" }
'''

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


def test_pinnable_on_a_fault_of_your_own_turns_true_once_its_module_is_imported(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app", own_fault=True)
    path = tmp_path / "finding.toml"
    path.write_text(finding_text(condition=OWN_CANONICAL), encoding="utf-8")
    out = _run(root, LATE + f'''
from poisson_break.reapply import chosen
before = chosen({str(path)!r})
w = conditioned(late, before.condition, settings=ROOT + "/break.toml", prepare=registers)
taken = called_with(w, 1)
after = chosen({str(path)!r})
print(json.dumps([before.pinnable, before.why_not, taken, after.pinnable, after.why_not]))
''')
    assert out == [False, "unknown change", "ran", True, None]


# ---------------------------------------------------------------------------
# an agent imported inside the target
# ---------------------------------------------------------------------------

# A target that imports the agent itself, and two preparations: one that only makes the import possible, and one that
# also imports the module that registers the fault.
LATE = '''
called = []


def late(cfg, seed):
    called.append(seed)
    return target(cfg, seed)


def ready():
    if SRC not in sys.path:
        sys.path.insert(0, SRC)
    os.environ["MY_APP_KEY"] = "placeholder-key"
    os.environ["MY_APP_BASE"] = "http://model.invalid"


def registers():
    ready()
    import my_app.faults  # noqa: F401


def called_with(w, seed):
    try:
        w({"id": "k1", "input": "q"}, seed)
    except Exception as wrong:
        return shown(wrong)
    return "ran"
'''


@pytest.mark.parametrize("wrap_line", [False, True], ids=["an at line", "a wrap line"])
def test_a_fault_registered_only_inside_the_target_is_refused_and_the_line_names_prepare(tmp_path: Path,
                                                                                         wrap_line: bool) -> None:
    root = write_src(tmp_path / "app", own_fault=True, wrap_line=wrap_line)
    out = _run(root, LATE + f'''
w = conditioned(late, {OWN!r}, settings=ROOT + "/break.toml", prepare=ready)
print(json.dumps({{"said": [called_with(w, 1), called_with(w, 2)], "called": called}}))
''')
    assert out["called"] == []
    for refused in out["said"]:
        assert (refused["type"], refused["reason"], refused["cause"]) == ("ReapplyError", "unknown change",
                                                                          "ChangeError")
        assert ("a fault of your own has to be registered before the target is called: import the module that "
                "registers it in prepare") in refused["text"]


@pytest.mark.parametrize("wrap_line", [False, True], ids=["an at line", "a wrap line"])
def test_the_same_agent_runs_when_prepare_imports_the_module_that_registers_the_fault(tmp_path: Path,
                                                                                      wrap_line: bool) -> None:
    root = write_src(tmp_path / "app", own_fault=True, wrap_line=wrap_line)
    out = _run(root, LATE + f'''
w = conditioned(late, {OWN!r}, settings=ROOT + "/break.toml", prepare=registers)
said = [called_with(w, 1), called_with(w, 2)]
from my_app import agent
print(json.dumps({{"said": said, "called": called, "calls": calls(w), "saw": [str(x) for x in agent.SAW]}}))
''')
    assert out["said"] == ["ran", "ran"] and out["called"] == [1, 2]
    assert out["calls"] == [["lookup_order", 1, OWN_CANONICAL, False]]
    assert out["saw"] == ["Your parcel was lost."] * 2


@pytest.mark.parametrize("ends", ["returns", "raises", "stops"])
def test_reached_is_right_after_the_first_call_of_a_target_that_imports_the_agent(tmp_path: Path, ends: str) -> None:
    root = write_src(tmp_path / "app", wrap_line=True)
    out = _run(root, LATE + f'''
from poisson_break.apply import wrap
unclassed = wrap("nobody_classed_me", lambda: None)
ends = {ends!r}


def ending(cfg, seed):
    late(cfg, seed)
    if ends == "raises":
        raise RuntimeError("the target fell over")
    if ends == "stops":
        unclassed()


w = conditioned(ending, {ONE!r}, settings=ROOT + "/break.toml", prepare=ready)
out = []
for seed in (1, 2):
    said = called_with(w, seed)
    out.append([said if said == "ran" else said["reason"] or said["type"], [[r.tool, r.how] for r in w.reached],
                calls(w)[0]])
print(json.dumps(out))
''')
    said = {"returns": "ran", "raises": "RuntimeError", "stops": "stopped"}[ends]
    assert out == [[said, [["lookup_order", "wrap"]], ["lookup_order", 1, ONE, False]]] * 2


def test_a_tool_with_an_at_line_is_not_asked_for_again_after_the_target(tmp_path: Path) -> None:
    """A `wrap` line that runs inside the target for a tool that also has an `at` line is refused at the next call. The
    call that ran keeps its answer, and what it found of the tool."""
    root = write_src(tmp_path / "app", settings=SRC_SETTINGS_ONE_OF_EACH)
    out = _run(root, LATE + f'''
from poisson_break.apply import wrap


def wraps_both(cfg, seed):
    wrap("lookup_order", lambda query: "another")
    wrap("check_stock", lambda item: "another")
    late(cfg, seed)
    return "ran"


w = conditioned(wraps_both, {ONE!r}, settings=ROOT + "/break.toml", prepare=ready)
first = w({{"id": "k1", "input": "q"}}, 1)
reached = [[r.tool, r.how, r.at, len(r.places) > 0] for r in w.reached]
print(json.dumps({{"first": first, "reached": reached, "landed": w.last.landed, "second": called_with(w, 2)}}))
''')
    assert out["first"] == "ran" and out["landed"] is True
    assert out["reached"] == [["check_stock", "wrap", None, False],
                              ["lookup_order", "at load", "my_app.tools:lookup_order", True]]
    assert out["second"]["reason"] == "tool refused"


# ---------------------------------------------------------------------------
# the folders of a call
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("on_the_path", [True, False], ids=["with the current folder on the path", "without it"])
def test_a_call_runs_in_a_process_whose_folder_is_gone(tmp_path: Path, on_the_path: bool) -> None:
    root = write_src(tmp_path / "app")
    out = _run(root, LATE + f'''
import tempfile
if not {on_the_path!r}:
    sys.path.remove("")
gone = tempfile.mkdtemp()
os.chdir(gone)
w = conditioned(late, {ONE!r}, settings=ROOT + "/break.toml", prepare=ready)
os.rmdir(gone)
print(json.dumps({{"said": [called_with(w, 1), called_with(w, 2)], "here": "" in sys.path, "landed": w.last.landed,
                   "path": sys.path.count(ROOT)}}))
''')
    assert out == {"said": ["ran", "ran"], "here": on_the_path, "landed": True, "path": 1}


def test_the_settings_folder_stays_on_the_import_path_after_a_call(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    out = _run(root, LATE + f'''
os.chdir({str(elsewhere)!r})
w = conditioned(late, {ONE!r}, settings=ROOT + "/break.toml", prepare=ready)
before = sys.path.count(ROOT)
said = [called_with(w, 1), called_with(w, 2)]
print(json.dumps({{"said": said, "before": before, "after": sys.path.count(ROOT), "first": sys.path[0] == ROOT}}))
''')
    assert out == {"said": ["ran", "ran"], "before": 0, "after": 1, "first": True}
