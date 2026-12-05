"""A `Conditioned` run through Prove's own executor into Prove's store.

Invariants held here:
- BK18.29  The record survives Prove: a conditioned rollout run through Prove's executor into a `Store` leaves a
           stored row whose `meta["poisson_break_reapplied"]` equals that call's `.last.to_dict()`, read back through
           `Store.read`.
- BK18.34  A stopped run under a catch-all: with a target that turns every `Exception` of the agent's into an Episode
           with the outcome `app_error`, and an agent that calls a tool the settings do not class, the call raises
           `ReapplyError` `stopped` and returns no Episode; the same when the agent swallows the error and the target
           returns `resolved`, and when the target raises an error of its own after the run stopped. Run through
           Prove's executor, the row is an errored row with no outcome, and its error text holds Break's line.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests import reapply_targets as targets
from tests.reapply_support import KEY, case, desk_settings, reapply


@pytest.fixture(autouse=True)
def _clean() -> None:
    targets.reset()


def _through_prove(rollout: Any, cfg: dict[str, Any], folder: Path) -> list[dict[str, Any]]:
    """One conversation of `rollout` on `cfg`, planned and run by Prove's executor into a store under `folder`, and
    the rows read back."""
    from poisson_prove.executor import plan, run_local
    from poisson_prove.sampler import SweepSpec
    from poisson_prove.store import Store

    store = Store(folder / "store")
    spec = SweepSpec.build([cfg], replicates=1, target_id="tests.reapply_targets:desk", t_unit="seconds")
    planned = plan(spec, store, run_salt="reapply")
    run_local(planned, rollout, store)
    return list(store.read(planned.run_id).to_dict("records"))


def test_bk18_29_the_stored_row_carries_the_call_s_record(tmp_path: Path) -> None:
    w = reapply().conditioned(targets.desk, "tool:lookup_order#2=timeout", settings=desk_settings(tmp_path / "desk"))
    (row,) = _through_prove(w, {"id": "k1", "input": "q", "calls": ["lookup_order", "check_policy", "lookup_order"]},
                            tmp_path)
    assert row["outcome"] == "resolved"
    assert row["meta"][KEY] == w.last.to_dict()
    assert row["meta"]["lab"] == {"kept": True}
    assert row["seed"] == w.last.seed
    assert [c["change"] for c in row["meta"][KEY]["calls"]] == [None, None, "tool:lookup_order#2=timeout"]


def _catch_all(cfg: Any, seed: int) -> Any:
    """A target that turns any exception of the agent's into an outcome, as a harness does."""
    from poisson_prove import Episode

    try:
        targets.check_policy(topic="refunds")
        targets.mystery()
    except Exception as wrong:
        return Episode(outcome="app_error", t=0.0, horizon=1.0, meta={"error": type(wrong).__name__})
    return Episode(outcome="resolved", t=0.0, horizon=1.0)


def _swallows(cfg: Any, seed: int) -> Any:
    from poisson_prove import Episode

    targets.act({"calls": ["lookup_order", "mystery", "check_policy"]})
    return Episode(outcome="resolved", t=0.0, horizon=1.0)


def _raises_after(cfg: Any, seed: int) -> Any:
    try:
        targets.mystery()
    except Exception:
        pass
    raise RuntimeError("the target's own error, after the run stopped")


@pytest.mark.parametrize("target", [_catch_all, _swallows, _raises_after],
                         ids=["turned into app_error", "swallowed by the agent", "a later error of the target's"])
def test_bk18_34_a_stopped_run_is_never_an_outcome(tmp_path: Path, target: Any) -> None:
    w = reapply().conditioned(target, "tool:lookup_order#1=timeout", settings=desk_settings(tmp_path / "desk"))
    returned: list[Any] = []
    with pytest.raises(reapply().ReapplyError) as raised:
        returned.append(w({"id": "k1"}, 1))
    assert returned == []
    assert raised.value.reason == "stopped"
    assert type(raised.value.__cause__).__name__ == "ToolRefused"
    assert "mystery" in str(raised.value)


@pytest.mark.parametrize("target", [_catch_all, _swallows], ids=["turned into app_error", "swallowed by the agent"])
def test_bk18_34_through_prove_the_row_is_errored_with_break_s_line(tmp_path: Path, target: Any) -> None:
    w = reapply().conditioned(target, "tool:lookup_order#1=timeout", settings=desk_settings(tmp_path / "desk"))
    with pytest.raises(reapply().ReapplyError) as direct:
        w(case("lookup_order"), 1)
    line = str(direct.value)
    (row,) = _through_prove(w, case("lookup_order"), tmp_path)
    assert row["outcome"] is None
    assert row["error"] and line in row["error"]
    assert "ReapplyError" in row["error"]
