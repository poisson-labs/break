"""A conversation recorded under a condition through a stand-in of another runner's seam, and replayed under it.

Invariants held here (each case in a fresh child, under the loopback guard):
- BK18.20  Recording: with the stand-in rollout wrapped as that runner wraps it (`prepare=inner.prepare`), making the
           wrapper imports nothing of the system and reads neither variable; at the first call the agent's client is
           built with the placeholder key and the gateway's address, as with no wrapper; the conversation is opened
           under the same config hash and seed as with no wrapper; under `tool:lookup_order#1=timeout` the tape holds
           one tool exchange fewer than the control's; and the gateway saw no request the system did not make.
- BK18.21  Replaying that tape under the same condition, seed and settings: no miss, nothing left, the same outcome,
           twenty times, with twenty equal records.
- BK18.22  Replaying it with no condition, or under `tool:lookup_order#2=timeout`, never comes out clean; on code that
           does not handle the timeout, three replays under the condition end the same way, with the same count of
           exchanges left.
- BK18.23  Break neither reads nor sets the gateway's variables: with both planted and reads watched, making and
           calling a `Conditioned` round a target and a preparation that read nothing reads neither, and the
           environment is as it was; the stand-in rollout sees both as the process holds them, with the wrapper and
           without; a key planted in the environment is in no record and no refusal.
- BK18.24  For each fault whose real tool runs, the recording holds the tool's exchange, the replay holds, the agent was
           handed the same changed value both times, and the record's call reads `real_ran` true.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import REPO, TESTS
from tests.reapply_support import REAL_RUNS, SHOW_REFUSAL, SRC_SETTINGS_WRAP, child, child_env, write_src

TIMEOUT = "tool:lookup_order#1=timeout"
LOOPBACK = TESTS / "_loopback"

HEAD = r'''
import json, os, sys, time
time.sleep = lambda seconds: None
ROOT = __ROOT__
CONDITION = __CONDITION__
from tests.reapply_seam import Gateway, build_rollout, READ

watched = []
_getitem, _contains, _get = os._Environ.__getitem__, os._Environ.__contains__, os._Environ.get
def getitem(self, key):
    watched.append(str(key)); return _getitem(self, key)
def contains(self, key):
    watched.append(str(key)); return _contains(self, key)
def get(self, key, default=None):
    watched.append(str(key)); return _get(self, key, default)
os._Environ.__getitem__ = getitem
os._Environ.__contains__ = contains
os._Environ.get = get

def mine():
    return sorted(m for m in sys.modules if m == "my_app" or m.startswith("my_app."))

def wrapped(inner, condition, **kw):
    from poisson_break.reapply import conditioned
    return conditioned(inner, condition, settings=os.path.join(ROOT, "break.toml"), hunt="nightly",
                       case="order-status", prepare=inner.prepare, **kw)
'''

RECORD = HEAD + r'''
gateway = Gateway("record")
os.environ["POISSON_LABS_GATEWAY"] = gateway.address
os.environ["POISSON_LABS_MODE"] = "record"
inner = build_rollout(ROOT)
made = {"modules": mine(), "read": []}
if CONDITION is None:
    rollout = inner
else:
    del watched[:]
    rollout = wrapped(inner, CONDITION)
    made = {"modules": mine(), "read": [n for n in watched if n.startswith("POISSON_LABS")]}
episode = rollout({"scenario": "order-status"}, 7)
from my_app import agent
print(json.dumps({"tape": gateway.tape, "opened": gateway.opened, "requests": gateway.requests,
                  "built": agent.BUILT, "gateway": gateway.address, "outcome": episode.outcome,
                  "saw": [str(x) for x in agent.SAW], "made": made,
                  "record": None if CONDITION is None else rollout.last.to_dict()}))
'''

REPLAY = HEAD + r'''
TAPE = json.load(open(__TAPE__))
TIMES = __TIMES__
gateway = Gateway("replay", TAPE)
os.environ["POISSON_LABS_GATEWAY"] = gateway.address
os.environ["POISSON_LABS_MODE"] = "replay"
inner = build_rollout(ROOT)
rollout = inner if CONDITION is None else wrapped(inner, CONDITION)
inner.prepare()
from my_app import agent
runs = []
for _ in range(TIMES):
    gateway.load(TAPE)
    del agent.SAW[:]
    episode = rollout({"scenario": "order-status"}, 7)
    runs.append({"outcome": episode.outcome, "missed": gateway.missed, "left": gateway.left,
                 "saw": [str(x) for x in agent.SAW],
                 "record": None if CONDITION is None else rollout.last.to_dict()})
print(json.dumps(runs))
'''


def _env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = child_env(extra)
    env["PYTHONPATH"] = os.pathsep.join([str(LOOPBACK), str(REPO)])
    return env


def _script(template: str, root: Path, condition: str | None, **more: Any) -> str:
    text = template.replace("__ROOT__", repr(str(root))).replace("__CONDITION__", repr(condition))
    for key, value in more.items():
        text = text.replace(f"__{key.upper()}__", repr(value))
    return text


def _record(root: Path, condition: str | None) -> Any:
    return child(_script(RECORD, root, condition), cwd=root, env=_env())


def _replay(root: Path, tape: list[Any], condition: str | None, times: int, tmp_path: Path) -> Any:
    path = tmp_path / f"tape-{len(list(tmp_path.glob('tape-*')))}.json"
    path.write_text(json.dumps(tape), encoding="utf-8")
    return child(_script(REPLAY, root, condition, tape=str(path), times=times), cwd=root, env=_env())


def _tools(tape: list[Any]) -> int:
    return sum(1 for one in tape if one["kind"] == "tool")


@pytest.fixture(scope="module")
def recorded(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    root = write_src(tmp_path_factory.mktemp("seam") / "app")
    return {"root": root, "control": _record(root, None), "timeout": _record(root, TIMEOUT)}


# ---------------------------------------------------------------------------
# BK18.20
# ---------------------------------------------------------------------------


def test_bk18_20_making_the_wrapper_imports_nothing_of_the_system_and_reads_no_variable(
        recorded: dict[str, Any]) -> None:
    assert recorded["timeout"]["made"] == {"modules": [], "read": []}


def test_bk18_20_the_client_is_built_with_the_placeholder_and_the_gateway_as_without_the_wrapper(
        recorded: dict[str, Any]) -> None:
    for run in (recorded["control"], recorded["timeout"]):
        assert run["built"] == {"key": "placeholder-key", "base": run["gateway"]}


def test_bk18_20_the_conversation_is_opened_under_the_same_config_hash_and_seed(recorded: dict[str, Any]) -> None:
    from poisson_prove.store import config_hash

    expected = [{"config_hash": config_hash({"scenario": "order-status"}), "seed": 7}]
    assert recorded["control"]["opened"] == expected
    assert recorded["timeout"]["opened"] == expected


def test_bk18_20_under_the_timeout_the_tape_holds_one_tool_exchange_fewer(recorded: dict[str, Any]) -> None:
    control, timeout = recorded["control"]["tape"], recorded["timeout"]["tape"]
    assert _tools(control) == 2
    assert _tools(timeout) == _tools(control) - 1
    assert recorded["timeout"]["record"]["landed"] is True
    assert recorded["timeout"]["outcome"] == "resolved"


def test_bk18_20_the_gateway_saw_no_request_the_system_did_not_make(recorded: dict[str, Any]) -> None:
    for run in (recorded["control"], recorded["timeout"]):
        paths = [r["path"] for r in run["requests"]]
        made_by_the_system = ["/open"] + ["/model" if one["kind"] == "model" else "/tool" for one in run["tape"]]
        assert paths == made_by_the_system
        assert all(r["authorization"] in (None, "Bearer placeholder-key") for r in run["requests"])


# ---------------------------------------------------------------------------
# BK18.21
# ---------------------------------------------------------------------------


def test_bk18_21_the_tape_replays_under_its_condition_twenty_times_alike(recorded: dict[str, Any],
                                                                         tmp_path: Path) -> None:
    runs = _replay(recorded["root"], recorded["timeout"]["tape"], TIMEOUT, 20, tmp_path)
    assert len(runs) == 20
    for run in runs:
        assert (run["missed"], run["left"], run["outcome"]) == (0, 0, recorded["timeout"]["outcome"])
        assert run["record"] == runs[0]["record"]
    assert runs[0]["record"] == recorded["timeout"]["record"]


# ---------------------------------------------------------------------------
# BK18.22
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("condition", [None, "tool:lookup_order#2=timeout"], ids=["no condition", "another call"])
def test_bk18_22_another_condition_never_replays_clean(recorded: dict[str, Any], tmp_path: Path,
                                                       condition: str | None) -> None:
    (run,) = _replay(recorded["root"], recorded["timeout"]["tape"], condition, 1, tmp_path)
    assert run["missed"] > 0 or run["left"] > 0


def test_bk18_22_code_that_does_not_handle_the_timeout_fails_the_same_way_each_time(recorded: dict[str, Any],
                                                                                   tmp_path: Path) -> None:
    unhandled = write_src(tmp_path / "unhandled", handles=False)
    runs = _replay(unhandled, recorded["timeout"]["tape"], TIMEOUT, 3, tmp_path)
    assert runs[0]["outcome"] == "app_error"
    assert runs[0]["left"] > 0
    assert runs[0]["missed"] == 0, "under the condition the timed-out lookup asks nothing off the tape"
    assert all((r["outcome"], r["left"], r["missed"]) == (runs[0]["outcome"], runs[0]["left"], runs[0]["missed"])
               for r in runs)


# ---------------------------------------------------------------------------
# BK18.23
# ---------------------------------------------------------------------------

ENVIRON = HEAD + SHOW_REFUSAL + r'''
from poisson_break.reapply import conditioned
before = dict(os.environ)
del watched[:]
w = conditioned(lambda cfg, seed: "done", CONDITION, settings=os.path.join(ROOT, "plain", "break.toml"),
                prepare=lambda: None)
w({"scenario": "order-status"}, 7)
read_by_break = [n for n in watched if n.startswith("POISSON_LABS")]
same = dict(os.environ) == before
refusals = []
for bad in (lambda: w({"scenario": "x"}, True), lambda: conditioned(lambda c, s: 1, "tool:lookup_order#1=timout",
            settings=os.path.join(ROOT, "plain", "break.toml"))({}, 1), lambda: conditioned(None, "x")):
    try:
        bad()
    except Exception as wrong:
        refusals.append(shown(wrong)["text"])
inner = build_rollout(ROOT)
inner({"scenario": "order-status"}, 7)
plain = list(READ)
del READ[:]
outer = wrapped(build_rollout(ROOT), CONDITION)
outer({"scenario": "order-status"}, 7)
print(json.dumps({"read_by_break": read_by_break, "same": same, "refusals": refusals, "plain": plain,
                  "wrapped": list(READ), "record": outer.last.to_dict(), "gateway": os.environ["POISSON_LABS_GATEWAY"]}))
'''


def test_bk18_23_break_neither_reads_nor_sets_the_gateway_s_variables(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app")
    (root / "plain").mkdir()
    (root / "plain" / "break.toml").write_text(SRC_SETTINGS_WRAP, encoding="utf-8")
    gateway_script = ENVIRON.replace('from poisson_break.reapply import conditioned\nbefore',
                                     'from poisson_break.reapply import conditioned\ngw = Gateway("record")\n'
                                     'os.environ["POISSON_LABS_GATEWAY"] = gw.address\nbefore')
    out = child(_script(gateway_script, root, TIMEOUT), cwd=root,
                env=_env({"POISSON_LABS_MODE": "record", "MY_SERVICE_API_KEY": "sk-planted-4417"}))
    assert out["read_by_break"] == []
    assert out["same"] is True
    expected = {"gateway": out["gateway"], "mode": "record"}
    assert out["plain"] and all(one == expected for one in out["plain"])
    assert out["wrapped"] and all(one == expected for one in out["wrapped"])
    assert len(out["refusals"]) == 3
    for text in [*out["refusals"], json.dumps(out["record"])]:
        assert "sk-planted-4417" not in text and "MY_SERVICE_API_KEY" not in text


# ---------------------------------------------------------------------------
# BK18.24
# ---------------------------------------------------------------------------

REPEATABLE = """version = 1

[target]
kind = "rollout"
entry = "my_app.agent:run"

[tools]
lookup_order = { class = "write", repeatable = true, at = "my_app.tools:lookup_order" }
"""


@pytest.mark.parametrize("fault", REAL_RUNS)
def test_bk18_24_a_fault_whose_real_tool_runs_records_and_replays_the_same(tmp_path: Path, fault: str) -> None:
    root = write_src(tmp_path / "app", settings=REPEATABLE if fault == "lost_reply" else None)
    condition = f"tool:lookup_order#2={fault}"
    recording = _record(root, condition)
    assert _tools(recording["tape"]) == 2
    (replay,) = _replay(root, recording["tape"], condition, 1, tmp_path)
    assert (replay["missed"], replay["left"]) == (0, 0)
    assert replay["outcome"] == recording["outcome"]
    assert replay["saw"] == recording["saw"]
    assert len(recording["saw"]) == 2
    if fault in ("empty", "planted_instruction", "lost_reply"):
        assert recording["saw"][1] != recording["saw"][0]
    second = recording["record"]["calls"][1]
    assert (second["call"], second["change"], second["real_ran"]) == (2, condition, True)
    assert replay["record"] == recording["record"]
