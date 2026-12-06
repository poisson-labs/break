"""The wrapper: one call of a `Conditioned` runs the target once under the condition.

Invariants held here:
- BK18.3  A conversation run as `conditioned(target, ...)(cfg, seed)` has the same calls, the same `applied`, and
          shows the agent the same values and failures, as the same run made by a hunt's own arm on that seed; and,
          on its own, each change lands exactly on the calls a table written by hand says.
- BK18.4  The target is called exactly once, with the same `cfg` object, unchanged, and the same seed, by place and
          by name. A returned `Episode` equals the target's in `outcome`, `t`, `horizon` and `confidence`, and its
          `meta` is the target's with exactly one key added; the target's own Episode and `meta` are as they were.
          A return that is no Episode comes back as the same object.
- BK18.5  `Reapplied` has exactly seven fields; `changes` holds `records.Applied` and `calls` `records.Call`;
          `to_dict()` has the seven keys in order, as JSON holds them, `limits` empty on the desk; no argument,
          result or marker is in it.
- BK18.6  The target's own exception passes as the same object; after every way out no run is open; `.last` is
          `None` before the first call and that call's record after every way out; an instrument error or a
          `ToolRefused` the agent swallowed makes the call raise `ReapplyError` `stopped`, whose `__cause__` is the
          object the run stopped on.
- BK18.7  Wrapping happens once: `reached` is `None` before the first call; twenty calls, and calls of two
          `Conditioned` from one settings file, replace nothing a second time and one tool call takes one number; a
          `Conditioned` made later from a second settings file reaches its own tool; a tool with a `wrap` line is
          reached the same way; and `reached` equals what `load_target` gives for the same settings.
"""

from __future__ import annotations

import copy
import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from tests import reapply_targets as targets
from tests.reapply_support import (
    APPLIED_KEYS,
    CALL_KEYS,
    DESK_SETTINGS,
    KEY,
    RECORD_KEYS,
    SHOW_REFUSAL,
    SRC_SETTINGS_BOTH,
    applied_of,
    calls_of,
    case,
    changes,
    child,
    desk_settings,
    hunt_module,
    prepare_source,
    reapply,
    records,
    settings_module,
    write_src,
)

TOOLS = ["lookup_order", "check_policy", "issue_refund"]


@pytest.fixture(autouse=True)
def _clean() -> None:
    targets.reset()


@pytest.fixture
def desk(tmp_path: Path) -> Path:
    return desk_settings(tmp_path / "desk")


def _w(settings: Path, condition: str, target: Any = targets.desk, **kw: Any) -> Any:
    return reapply().conditioned(target, condition, settings=settings, **kw)


# ---------------------------------------------------------------------------
# BK18.3
# ---------------------------------------------------------------------------

AGREEMENT = [
    ("tool:lookup_order#2-3=error", case("lookup_order", "check_policy", "lookup_order", "lookup_order")),
    ("tool:check_policy#1=timeout + tool:lookup_order#*=empty", case("lookup_order", "check_policy", "lookup_order")),
    ("tool:lookup_order~0.5=malformed", case(*["lookup_order"] * 6, "check_policy")),
    ("tool:lookup_order#1=planted_instruction", case("lookup_order", "check_policy", follows=True)),
    ("tool:lookup_order#2=stale + tool:check_policy#1=cut_off", case("lookup_order", "lookup_order", "check_policy")),
]


@pytest.mark.parametrize(("condition", "one"), AGREEMENT, ids=[c for c, _ in AGREEMENT])
def test_bk18_3_a_conditioned_run_equals_the_hunt_s_own_run_on_that_seed(tmp_path: Path, desk: Path,
                                                                        condition: str, one: dict[str, Any]) -> None:
    from poisson_prove.store import Store

    hunt = hunt_module()
    settings = settings_module().loads(DESK_SETTINGS + f'\n[output]\nfolder = "{tmp_path / "hunts"}"\n')
    h = hunt.open_hunt(settings, target=hunt.RolloutTarget(targets.desk, tools=TOOLS), cases=[one], name="desk")
    hunt.run_arm(h, "confirm-1", [one["id"]], condition, repeats=1)
    (row,) = Store(h.store).read("desk-confirm-1").to_dict("records")
    stored = records().RunRecord.from_dict(row["meta"][records().META_KEY])
    seen_by_the_hunt = targets.SEEN[-1]

    w = _w(desk, condition, hunt="desk", case=one["id"])
    w(dict(one), int(row["seed"]))
    assert calls_of(w.last) == [(c.tool, c.call, c.change, c.real_ran) for c in stored.calls]
    assert tuple(w.last.changes) == tuple(stored.condition.changes)
    assert targets.SEEN[-1] == seen_by_the_hunt


def test_bk18_3_each_change_lands_on_the_calls_a_hand_table_gives(desk: Path) -> None:
    timeout, error = "tool:check_policy#1=timeout", "tool:lookup_order#2-3=error"
    w = _w(desk, f"{error} + {timeout}")
    w(case("lookup_order", "check_policy", "lookup_order", "lookup_order", "check_policy", "lookup_order"), 11)
    assert calls_of(w.last) == [
        ("lookup_order", 1, None, True),
        ("check_policy", 1, timeout, False),
        ("lookup_order", 2, error, False),
        ("lookup_order", 3, error, False),
        ("check_policy", 2, None, True),
        ("lookup_order", 4, None, True),
    ]
    assert applied_of(w.last) == [(timeout, True, 1), (error, True, 2)]
    assert w.last.landed is True
    kinds = [s.error.kind if s.error else None for s in targets.SEEN[-1]]
    assert kinds == [None, "timeout", "error", "error", None, None]


# ---------------------------------------------------------------------------
# BK18.4
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("by", ["place", "name"])
def test_bk18_4_the_target_is_called_once_with_the_same_cfg_and_seed(desk: Path, by: str) -> None:
    cfg = case("lookup_order", "check_policy", extra={"nested": [1, 2]})
    before = copy.deepcopy(cfg)
    w = _w(desk, "tool:lookup_order#1=timeout")
    if by == "place":
        w(cfg, 41)
    else:
        w(cfg, seed=41)
    assert len(targets.CALLED) == 1
    got_cfg, got_seed = targets.CALLED[0]
    assert got_cfg is cfg
    assert cfg == before
    assert got_seed == 41 and type(got_seed) is int


def test_bk18_4_a_returned_episode_keeps_every_field_and_gains_one_key(desk: Path) -> None:
    from poisson_prove import Episode

    kept: list[Any] = []

    def target(cfg: Any, seed: int) -> Any:
        targets.act(cfg)
        episode = Episode(outcome="resolved", t=2.5, horizon=9.0, confidence=0.8,
                          meta={"reply": "done", "lab": {"kept": True}})
        kept.append((episode, episode.meta, dict(episode.meta)))
        return episode

    w = _w(desk, "tool:lookup_order#1=timeout", target=target)
    got = w(case("lookup_order"), 3)
    (theirs, their_meta, their_meta_then) = kept[0]
    assert isinstance(got, Episode)
    assert (got.outcome, got.t, got.horizon, got.confidence) == ("resolved", 2.5, 9.0, 0.8)
    assert set(got.meta) == set(their_meta_then) | {KEY}
    assert got.meta["lab"] == {"kept": True} and got.meta["reply"] == "done"
    assert got.meta[KEY] == w.last.to_dict()
    assert theirs.meta is their_meta and dict(their_meta) == their_meta_then
    assert KEY not in their_meta
    assert (theirs.outcome, theirs.t, theirs.horizon, theirs.confidence) == ("resolved", 2.5, 9.0, 0.8)


def test_bk18_4_a_key_of_the_target_s_own_under_the_record_s_name_is_replaced(desk: Path) -> None:
    from poisson_prove import Episode

    def target(cfg: Any, seed: int) -> Any:
        targets.act(cfg)
        return Episode(outcome="resolved", t=0.0, horizon=1.0, meta={KEY: "the target's own", "other": 1})

    w = _w(desk, "tool:lookup_order#1=timeout", target=target)
    got = w(case("lookup_order"), 3)
    assert got.meta[KEY] == w.last.to_dict() and got.meta["other"] == 1


@pytest.mark.parametrize("returned", ["done", None, {"outcome": "resolved"}, 7], ids=repr)
def test_bk18_4_a_return_that_is_no_episode_comes_back_as_the_same_object(desk: Path, returned: Any) -> None:
    def target(cfg: Any, seed: int) -> Any:
        targets.act(cfg)
        return returned

    got = _w(desk, "tool:lookup_order#1=timeout", target=target)(case("lookup_order"), 1)
    assert got is returned


# ---------------------------------------------------------------------------
# BK18.5
# ---------------------------------------------------------------------------


def test_bk18_5_the_record_has_its_seven_fields_and_keys(desk: Path) -> None:
    module = reapply()
    w = _w(desk, "tool:lookup_order#1=timeout + tool:check_policy#2=error")
    w(case("lookup_order", "check_policy", "lookup_order"), 5)
    record = w.last
    assert isinstance(record, module.Reapplied)
    assert [f.name for f in dataclasses.fields(module.Reapplied)] == list(RECORD_KEYS)
    with pytest.raises(dataclasses.FrozenInstanceError):
        record.seed = 6  # type: ignore[misc]
    assert isinstance(record.changes, tuple) and all(isinstance(c, records().Applied) for c in record.changes)
    assert isinstance(record.calls, tuple) and all(isinstance(c, records().Call) for c in record.calls)
    held = record.to_dict()
    assert list(held) == list(RECORD_KEYS)
    assert held["schema"] == "poisson_break.reapplied/1"
    assert held["condition"] == "tool:check_policy#2=error + tool:lookup_order#1=timeout"
    assert held["seed"] == 5
    assert isinstance(held["changes"], list) and all(list(c) == list(APPLIED_KEYS) for c in held["changes"])
    assert isinstance(held["calls"], list) and all(list(c) == list(CALL_KEYS) for c in held["calls"])
    assert held["landed"] is False
    assert held["limits"] == []
    assert json.loads(json.dumps(held)) == held


def test_bk18_5_no_argument_result_or_marker_is_in_the_record(desk: Path) -> None:
    w = _w(desk, "tool:check_policy#1=planted_instruction + tool:lookup_order#1=stale", hunt="desk", case="k1")
    w(case("lookup_order", "check_policy", "check_policy", follows=True), 5)
    word = changes().marker(hunt="desk", case="k1")
    assert any(word in str(s.result) for s in targets.SEEN[-1])
    text = json.dumps(w.last.to_dict())
    for planted in (targets.ARG_WORD, targets.RESULT_WORD, word, "Where is order", "shipped"):
        assert planted not in text, planted


# ---------------------------------------------------------------------------
# BK18.6
# ---------------------------------------------------------------------------

EVERY_CALL = "tool:lookup_order#*=error"


def _no_run_open() -> None:
    """A wrapped tool called now is the tool itself: under an open run of `EVERY_CALL` it would fail."""
    before = len(targets.RAN)
    assert targets.lookup_order("after") == "Order 7 shipped on Tuesday."
    assert targets.RAN[before:] == [("lookup_order", {"query": "after", "detail": None})]


def test_bk18_6_the_target_s_own_exception_passes_as_the_same_object(desk: Path) -> None:
    raised = RuntimeError("the agent fell over")

    def target(cfg: Any, seed: int) -> Any:
        targets.act(cfg)
        raise raised

    w = _w(desk, EVERY_CALL, target=target)
    with pytest.raises(RuntimeError) as caught:
        w(case("lookup_order"), 2)
    assert caught.value is raised
    _no_run_open()


def test_bk18_6_no_run_is_open_after_any_way_out_and_last_is_that_call_s(desk: Path) -> None:
    def target(cfg: Any, seed: int) -> Any:
        targets.act(cfg)
        if cfg.get("how") == "raise":
            raise RuntimeError("raised")
        if cfg.get("how") == "interrupt":
            raise KeyboardInterrupt
        if cfg.get("how") == "stop":
            targets.act({"calls": ["mystery"]})
        return "returned"

    w = _w(desk, EVERY_CALL, target=target)
    assert w.last is None
    assert w(case("lookup_order", how="return"), 1) == "returned"
    assert w.last.seed == 1 and calls_of(w.last) == [("lookup_order", 1, EVERY_CALL, False)]
    _no_run_open()
    for seed, how, expected in ((2, "raise", RuntimeError), (3, "interrupt", KeyboardInterrupt),
                                (4, "stop", reapply().ReapplyError)):
        with pytest.raises(expected):
            w(case("lookup_order", how=how), seed)
        assert w.last is not None and w.last.seed == seed, how
        assert calls_of(w.last)[0] == ("lookup_order", 1, EVERY_CALL, False), how
        _no_run_open()


def test_bk18_6_last_is_never_the_earlier_call_s_record_when_the_target_raises(desk: Path) -> None:
    w = _w(desk, "tool:lookup_order#1=timeout")
    w(case("lookup_order"), 1)
    first = w.last
    with pytest.raises(RuntimeError):
        w(case("lookup_order", "lookup_order", "check_policy", **{"raise": "no"}), 2)
    assert w.last is not first and w.last.seed == 2
    assert calls_of(w.last) == [("lookup_order", 1, "tool:lookup_order#1=timeout", False),
                                ("lookup_order", 2, None, True), ("check_policy", 1, None, True)]


def test_bk18_6_a_tool_refused_the_agent_swallowed_is_a_stopped_call(desk: Path) -> None:
    caught: list[BaseException] = []

    def target(cfg: Any, seed: int) -> Any:
        targets.act(cfg)
        try:
            targets.mystery()
        except Exception as wrong:
            caught.append(wrong)
        return "it went on"

    w = _w(desk, "tool:lookup_order#1=timeout", target=target)
    error = _stopped(w, case("lookup_order"))
    assert caught and error.__cause__ is caught[0]
    assert type(caught[0]).__name__ == "ToolRefused"


def test_bk18_6_an_instrument_error_the_agent_swallowed_is_a_stopped_call(tmp_path: Path) -> None:
    settings = desk_settings(tmp_path / "broken", DESK_SETTINGS.replace("refund_stand_in", "broken_stand_in"))
    caught: list[BaseException] = []

    def target(cfg: Any, seed: int) -> Any:
        try:
            targets.issue_refund(request="r")
        except Exception as wrong:
            caught.append(wrong)
        targets.act(cfg)
        return "it went on"

    w = _w(settings, "tool:lookup_order#1=timeout", target=target)
    error = _stopped(w, case("lookup_order"))
    assert caught and error.__cause__ is caught[0]
    assert isinstance(caught[0], changes().InstrumentError)


def _stopped(w: Any, cfg: dict[str, Any]) -> Any:
    with pytest.raises(reapply().ReapplyError) as raised:
        w(cfg, 9)
    assert raised.value.reason == "stopped"
    assert w.last is not None and w.last.seed == 9
    _no_run_open()
    return raised.value


# ---------------------------------------------------------------------------
# BK18.7
# ---------------------------------------------------------------------------

ONE = "tool:lookup_order#1=timeout"

REACHED = '''
def reached(w):
    return None if w.reached is None else [dataclasses.asdict(r) for r in w.reached]

def calls(w):
    return [[c.tool, c.call, c.change, c.real_ran] for c in w.last.calls]
'''


def _src_child(root: Path, body: str) -> Any:
    head = prepare_source(root) + SHOW_REFUSAL + REACHED + "\nimport json, dataclasses, sys\n"
    head += "from poisson_break.reapply import conditioned\n"
    return child(head + body, cwd=root)


def test_bk18_7_the_tools_are_wrapped_once_over_twenty_calls_and_two_conditioned(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app")
    out = _src_child(root, f'''
w = conditioned(target, {ONE!r}, settings=ROOT + "/break.toml", prepare=prepare)
v = conditioned(target, {ONE!r}, settings=ROOT + "/break.toml", prepare=prepare)
before = reached(w)
seen = []
for seed in range(20):
    w({{"id": "k1", "input": "q"}}, seed)
    seen.append([calls(w), reached(w)])
    v({{"id": "k1", "input": "q"}}, seed)
    seen.append([calls(v), reached(v)])
import my_app.tools as tools
print(json.dumps({{"before": before, "seen": seen, "asked": len(tools.ASKED)}}))
''')
    assert out["before"] is None
    first_reached = out["seen"][0][1]
    lookup = next(r for r in first_reached if r["tool"] == "lookup_order")
    assert lookup["how"] == "at load"
    assert sorted(lookup["places"]) == ["my_app.agent:lookup_order", "my_app.tools:lookup_order"]
    for got_calls, got_reached in out["seen"]:
        assert got_calls == [["lookup_order", 1, ONE, False]]
        assert got_reached == first_reached
    assert out["asked"] == 0


def test_bk18_7_a_conditioned_made_later_from_a_second_settings_file_reaches_its_tool(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app")
    second = root / "second"
    second.mkdir()
    (second / "break.toml").write_text(SRC_SETTINGS_BOTH, encoding="utf-8")
    stock = "tool:check_stock#1=timeout"
    out = _src_child(root, f'''
w = conditioned(target, {ONE!r}, settings=ROOT + "/break.toml", prepare=prepare)
w({{"id": "k1", "input": "q"}}, 1)
first = calls(w)
v = conditioned(target, {stock!r}, settings=ROOT + "/second/break.toml", prepare=prepare)
v({{"id": "k1", "input": "q", "stock": True}}, 1)
print(json.dumps({{"first": first, "second": calls(v), "landed": v.last.landed, "reached": reached(v)}}))
''')
    assert out["first"] == [["lookup_order", 1, ONE, False]]
    assert out["second"] == [["lookup_order", 1, None, True], ["check_stock", 1, stock, False]]
    assert out["landed"] is True
    check = next(r for r in out["reached"] if r["tool"] == "check_stock")
    assert check["how"] == "at load" and "my_app.other:check_stock" in check["places"]


def test_bk18_7_a_tool_with_a_wrap_line_is_reached_the_same_way(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app", wrap_line=True)
    out = _src_child(root, f'''
w = conditioned(target, {ONE!r}, settings=ROOT + "/break.toml", prepare=prepare)
results = []
for seed in range(3):
    w({{"id": "k1", "input": "q"}}, seed)
    results.append(calls(w))
print(json.dumps({{"calls": results, "reached": reached(w), "landed": w.last.landed}}))
''')
    assert out["calls"] == [[["lookup_order", 1, ONE, False]]] * 3
    assert out["landed"] is True
    assert [(r["tool"], r["how"]) for r in out["reached"]] == [("lookup_order", "wrap")]


def test_bk18_7_reached_equals_what_load_target_gives_for_the_same_settings(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app", held=True)
    mine = _src_child(root, f'''
w = conditioned(target, {ONE!r}, settings=ROOT + "/break.toml", prepare=prepare)
w({{"id": "k1", "input": "q"}}, 1)
print(json.dumps(reached(w)))
''')
    theirs = _src_child(root, '''
from poisson_break import hunt, settings
prepare()
loaded = hunt.load_target(settings.load(ROOT + "/break.toml"))
print(json.dumps([dataclasses.asdict(r) for r in loaded.reached]))
''')
    assert mine == theirs
    assert mine[0]["held_elsewhere"], "F-held's closure is listed"
