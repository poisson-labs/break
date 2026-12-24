"""Every way `conditioned` and a `Conditioned` refuse, each in one line, at the point it is raised.

Invariant held here:
- BK18.15  Each of the ways `bad condition`, `unknown change`, `not a tool change`, `bad seed`, `no settings`,
           `tool refused`, `no marker`, `already conditioned`, `bad target`, `already running` and `stopped` is a
           `ReapplyError`, a `ValueError`, with that reason and a message of one line holding no module id, raised
           when the wrapper is made or when it is called, as each way says, with the target never called for all
           but `stopped`. Case by case, with the suggestion where one is given; where two ways apply at one point,
           the one higher in the order is raised: made, `bad target`, `already conditioned`, `bad condition`,
           `not a tool change`, `unknown change`, `no marker`, `no settings`, `tool refused`; called, `bad seed`,
           `already running`, then what the preparation raises, `tool refused`, `unknown change`, and after the
           target, `stopped`.
"""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any

import pytest

from tests import reapply_targets as targets
from tests.reapply_support import (
    DESK_SETTINGS,
    SHOW_REFUSAL,
    case,
    changes,
    child,
    desk_settings,
    prepare_source,
    reapply,
    refusal,
    settings_module,
    write_src,
)

MODULE_ID = re.compile(r"\bBK\d+|§")


@pytest.fixture(autouse=True)
def _clean() -> None:
    targets.reset()


@pytest.fixture
def desk(tmp_path: Path) -> Path:
    return desk_settings(tmp_path / "desk")


def _made(settings: Path, condition: Any, target: Any = targets.desk, **kw: Any) -> Any:
    error = refusal(reapply().conditioned, target, condition, settings=settings, **kw)
    assert not MODULE_ID.search(str(error)), str(error)
    assert targets.CALLED == []
    return error


def _called(w: Any, cfg: Any = None, seed: Any = 1) -> Any:
    error = refusal(w, cfg if cfg is not None else case("lookup_order"), seed)
    assert not MODULE_ID.search(str(error)), str(error)
    assert targets.CALLED == []
    return error


# ---------------------------------------------------------------------------
# made: the condition
# ---------------------------------------------------------------------------

BAD = ["", None, "tool:lookup_order=timeout", "tool:lookup_order#0=timeout", "not::valid"]


@pytest.mark.parametrize("condition", BAD, ids=repr)
def test_bk18_15_a_name_that_does_not_read_is_bad_condition_with_no_suggestion(desk: Path, condition: Any) -> None:
    error = _made(desk, condition)
    assert error.reason == "bad condition"
    assert error.suggestion is None


def test_bk18_15_a_condition_object_is_bad_condition(desk: Path) -> None:
    error = _made(desk, changes().parse("tool:lookup_order#1=timeout"))
    assert error.reason == "bad condition" and error.suggestion is None


NOT_TOOL = ["input:typos", "env:inventory=empty", "user:repeats@2", "model:timeout#1", "env:prompt=concise + polite"]


@pytest.mark.parametrize("piece", NOT_TOOL)
@pytest.mark.parametrize("beside", [False, True], ids=["alone", "beside a tool change"])
def test_bk18_15_a_change_that_is_not_on_a_tool_is_refused(desk: Path, piece: str, beside: bool) -> None:
    condition = f"tool:lookup_order#1=timeout + {piece}" if beside else piece
    error = _made(desk, condition)
    assert error.reason == "not a tool change"
    assert error.suggestion is None
    assert piece.split(":")[0] in str(error)


def test_bk18_15_an_unknown_surface_is_unknown_change_with_the_nearest_name(desk: Path) -> None:
    error = _made(desk, "tools:lookup_order#1=timeout")
    assert error.reason == "unknown change"
    assert error.suggestion == "tool:lookup_order#1=timeout"


@pytest.mark.parametrize(("condition", "reason"), [
    ("input:typos + tool:lookup_order#1=timout", "not a tool change"),
    ("tool:x=timeout + input:typos", "bad condition"),
    ("tools:lookup_order#1=timeout + input:typos", "not a tool change"),
    ("tools:lookup_order#1=timeout + tool:lookup_order=timeout", "bad condition"),
])
def test_bk18_15_with_several_wrong_pieces_the_worst_is_raised(desk: Path, condition: str, reason: str) -> None:
    assert _made(desk, condition).reason == reason


# ---------------------------------------------------------------------------
# called: a fault word the catalogue does not hold
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("condition", "suggestion"), [
    ("tool:lookup_order#1=timout", "tool:lookup_order#1=timeout"),
    ("tool:lookup_order#1=lost_write", None),
])
def test_bk18_15_a_fault_word_the_catalogue_lacks_is_refused_at_the_call(desk: Path, condition: str,
                                                                        suggestion: str | None) -> None:
    import poisson_break

    w = reapply().conditioned(targets.desk, condition, settings=desk)
    error = _called(w)
    assert error.reason == "unknown change"
    assert error.suggestion == suggestion
    assert poisson_break.__version__ in str(error)


# ---------------------------------------------------------------------------
# called: the seed
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("seed", [True, 1.0, "1", None], ids=repr)
def test_bk18_15_a_seed_that_is_not_a_whole_number_is_bad_seed(desk: Path, seed: Any) -> None:
    w = reapply().conditioned(targets.desk, "tool:lookup_order#1=timeout", settings=desk)
    error = _called(w, seed=seed)
    assert error.reason == "bad seed"
    assert w.last is None


def test_bk18_15_a_negative_seed_is_a_seed(desk: Path) -> None:
    w = reapply().conditioned(targets.desk, "tool:lookup_order#1=timeout", settings=desk)
    w(case("lookup_order"), -1)
    assert w.last.seed == -1
    assert targets.CALLED[0][1] == -1


# ---------------------------------------------------------------------------
# made: the settings
# ---------------------------------------------------------------------------

SETTINGS_TEXTS = {
    "not toml": "version = = 1\n",
    "only tools": '[tools]\nlookup_order = "read"\n',
    "a write tool not made safe": DESK_SETTINGS.replace(
        'issue_refund = { class = "write", stand_in = "tests.reapply_targets:refund_stand_in" }',
        'issue_refund = "write"'),
}


@pytest.mark.parametrize("how", ["no file", *SETTINGS_TEXTS])
def test_bk18_15_settings_the_loader_refuses_are_no_settings_with_its_line(tmp_path: Path, how: str) -> None:
    path = tmp_path / "s" / "break.toml"
    if how != "no file":
        desk_settings(path.parent, SETTINGS_TEXTS[how])
    with pytest.raises(settings_module().SettingsError) as loader:
        settings_module().load(path)
    error = _made(path, "tool:lookup_order#1=timeout")
    assert error.reason == "no settings"
    assert " ".join(str(loader.value).split()) in str(error)


def test_bk18_15_a_whole_file_with_more_than_tools_is_taken(tmp_path: Path) -> None:
    text = DESK_SETTINGS + '\n[fails]\noutcomes = ["unresolved"]\n\n[search]\nseed = 3\n'
    w = reapply().conditioned(targets.desk, "tool:lookup_order#1=timeout", settings=desk_settings(tmp_path, text))
    w(case("lookup_order"), 1)
    assert w.last.landed


# ---------------------------------------------------------------------------
# made: the tools
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("condition", "text", "tool"), [
    ("tool:mystery#1=error", DESK_SETTINGS, "mystery"),
    ("tool:check_policy#1=error", DESK_SETTINGS.replace('check_policy = "read"', 'check_policy = "off"'),
     "check_policy"),
    ("tool:lookup_order#1=lost_reply", DESK_SETTINGS, "lookup_order"),
])
def test_bk18_15_a_change_the_tool_lines_refuse_is_tool_refused_when_made(tmp_path: Path, condition: str, text: str,
                                                                         tool: str) -> None:
    error = _made(desk_settings(tmp_path, text), condition)
    assert error.reason == "tool refused"
    assert error.tool == tool


def test_bk18_15_a_stand_in_that_cannot_be_loaded_is_tool_refused_at_the_call(tmp_path: Path) -> None:
    text = DESK_SETTINGS.replace("tests.reapply_targets:refund_stand_in", "tests.reapply_nowhere:refund_stand_in")
    w = reapply().conditioned(targets.desk, "tool:lookup_order#1=timeout", settings=desk_settings(tmp_path, text))
    error = _called(w)
    assert error.reason == "tool refused"
    assert error.tool == "issue_refund"


def test_bk18_15_an_at_module_that_is_not_there_is_tool_refused_at_the_call(tmp_path: Path) -> None:
    root = write_src(tmp_path / "app")
    out = child(prepare_source(root) + SHOW_REFUSAL + '''
import json
from poisson_break.reapply import conditioned
called = []
w = conditioned(lambda cfg, seed: called.append(seed), "tool:lookup_order#1=timeout", settings=ROOT + "/break.toml")
try:
    w({"id": "k1", "input": "q"}, 1)
except Exception as wrong:
    print(json.dumps({"refusal": shown(wrong), "called": called}))
''', cwd=root)
    assert out["called"] == []
    assert out["refusal"]["type"] == "ReapplyError" and out["refusal"]["value_error"]
    assert out["refusal"]["reason"] == "tool refused"
    assert out["refusal"]["tool"] == "lookup_order"
    assert "\n" not in out["refusal"]["text"]


# ---------------------------------------------------------------------------
# made: the marker
# ---------------------------------------------------------------------------

PLANTED = "tool:lookup_order#1=planted_instruction"


@pytest.mark.parametrize(("condition", "kw"), [
    (PLANTED, {}),
    (PLANTED, {"hunt": "desk"}),
    (PLANTED, {"case": "k1"}),
    ("tool:lookup_order#1=timeout", {"hunt": "", "case": "k1"}),
    ("tool:lookup_order#1=timeout", {"hunt": "desk", "case": 7}),
    (PLANTED, {"hunt": "desk", "case": ""}),
], ids=["neither", "no case", "no hunt", "empty hunt", "case not text", "empty case"])
def test_bk18_15_a_missing_or_empty_hunt_or_case_is_no_marker(desk: Path, condition: str, kw: dict[str, Any]) -> None:
    assert _made(desk, condition, **kw).reason == "no marker"


# ---------------------------------------------------------------------------
# made: the target
# ---------------------------------------------------------------------------


def test_bk18_15_a_conditioned_target_is_already_conditioned(desk: Path) -> None:
    inner = reapply().conditioned(targets.desk, "tool:lookup_order#1=timeout", settings=desk)
    error = _made(desk, "tool:check_policy#1=error", target=inner)
    assert error.reason == "already conditioned"
    assert "+" in str(error)


async def _async_target(cfg: Any, seed: int) -> Any:
    return None


@pytest.mark.parametrize(("target", "kw"), [(None, {}), (_async_target, {}), (targets.desk, {"prepare": 3})],
                         ids=["no target", "async", "prepare not callable"])
def test_bk18_15_a_target_that_cannot_be_called_is_bad_target(desk: Path, target: Any, kw: dict[str, Any]) -> None:
    assert _made(desk, "tool:lookup_order#1=timeout", target=target, **kw).reason == "bad target"


# ---------------------------------------------------------------------------
# the order, where two ways apply
# ---------------------------------------------------------------------------


def test_bk18_15_the_order_when_the_wrapper_is_made(tmp_path: Path, desk: Path) -> None:
    missing = tmp_path / "missing" / "break.toml"
    inner = reapply().conditioned(targets.desk, "tool:lookup_order#1=timeout", settings=desk)
    assert _made(missing, "", target=None).reason == "bad target"
    assert _made(missing, "", target=inner).reason == "already conditioned"
    assert _made(missing, "not::valid", hunt="").reason == "bad condition"
    assert _made(missing, "input:typos", hunt="").reason == "not a tool change"
    assert _made(missing, "tools:lookup_order#1=timeout", hunt="").reason == "unknown change"
    assert _made(missing, PLANTED).reason == "no marker"
    assert _made(missing, "tool:mystery#1=error").reason == "no settings"


def test_bk18_15_a_bad_seed_is_raised_before_already_running(desk: Path) -> None:
    w = reapply().conditioned(targets.desk, "tool:lookup_order#1=timeout", settings=desk)
    seen: list[Any] = []

    def target(cfg: Any, seed: int) -> Any:
        try:
            w(case("lookup_order"), True)
        except Exception as wrong:
            seen.append(getattr(wrong, "reason", None))
        return "done"

    reapply().conditioned(target, "tool:check_policy#1=error", settings=desk)(case(), 1)
    assert seen == ["bad seed"]


def test_bk18_15_already_running_is_raised_before_the_preparation(desk: Path) -> None:
    prepared: list[int] = []
    w = reapply().conditioned(targets.desk, "tool:lookup_order#1=timeout", settings=desk,
                              prepare=lambda: prepared.append(1))
    started, finish = threading.Event(), threading.Event()

    def slow(cfg: Any, seed: int) -> Any:
        started.set()
        finish.wait(10)
        return "done"

    outer = reapply().conditioned(slow, "tool:check_policy#1=error", settings=desk)
    worker = threading.Thread(target=outer, args=(case(), 1))
    worker.start()
    try:
        assert started.wait(10)
        assert _called(w).reason == "already running"
        assert prepared == []
    finally:
        finish.set()
        worker.join(10)


def test_bk18_15_unknown_change_at_the_call_comes_after_tool_refused(tmp_path: Path) -> None:
    text = DESK_SETTINGS.replace("tests.reapply_targets:refund_stand_in", "tests.reapply_nowhere:refund_stand_in")
    w = reapply().conditioned(targets.desk, "tool:lookup_order#1=timout", settings=desk_settings(tmp_path, text))
    assert _called(w).reason == "tool refused"
