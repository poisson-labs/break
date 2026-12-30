"""`Hunt.landing` counts an arm's runs for a condition written any way `run_arm` takes it: the changes in another order or
one of them twice, a rate or a call with more digits than it needs, and a `Condition`. A name a store holds that Break
would write otherwise today is found too, by either name. A condition the arm has no run of is in 0 of 0.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from typing import Any

import pytest

from tests.commands_support import Project, opened
from tests.landing_support import FIRST, HUNT, INVOICE, SECOND, TWO, counts, rewritten, scripted, write_script

RATE = "tool:lookup_order~0.3=error"
TONE = f"env:tone=terse + {SECOND}"
WRITTEN = {
    RATE: ("tool:lookup_order~0.30=error", "tool:lookup_order~0.3000=error", f"{RATE} + {RATE}"),
    TWO: (f"{SECOND} + {INVOICE}", "tool:lookup_order#2-2=error + tool:get_invoice#1-1=error"),
    TONE: (f"{SECOND} + env:tone=terse",),
}


@pytest.fixture()
def desk(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Project]:
    proj = scripted(tmp_path_factory.mktemp("spellings"), [FIRST], orders=3, repeats=3, env={"tone": ["terse"]})
    with pytest.MonkeyPatch.context() as patch, contextlib.chdir(proj.folder):
        for name, value in {**proj.env, "BREAK_TEST_RUNS_LOG": str(proj.runs_log), "HOME": str(proj.home)}.items():
            patch.setenv(name, value)
        yield proj


def plain(landing: Any) -> dict[str, Any]:
    return {**landing, "changes": [dict(one) for one in landing["changes"]]}


def test_every_way_run_arm_takes_a_condition_counts_its_runs(desk: Project) -> None:
    from poisson_break.changes import parse
    from poisson_break.hunt import run_arm

    ids = ["k1", "k2", "k3"]
    for number, (condition, others) in enumerate(WRITTEN.items(), start=1):
        write_script(desk, ["ioooooo."] * 5 + ["io."] * 4)
        hunt, arm = opened(desk, HUNT), f"confirm-{number}"
        given = parse(condition, env={"tone": ["terse"]})
        run_arm(hunt, arm, ids, others[0], repeats=3)
        held = counts(desk, arm, condition)
        assert held["runs"] == 9 and 0 < held["landed"], held
        for asked in (condition, given, *others):
            assert run_arm(hunt, arm, ids, asked, repeats=3), asked  # it takes it, and runs nothing more
            assert plain(hunt.landing(arm, asked)) == held, asked
    assert len(desk.runs()) == 27


def test_a_condition_the_arm_has_no_run_of_is_in_none(desk: Project) -> None:
    from poisson_break.hunt import run_arm

    write_script(desk, ["oo."] * 9)
    hunt = opened(desk, HUNT)
    run_arm(hunt, "confirm-1", ["k1", "k2", "k3"], SECOND, repeats=3)
    for arm, asked, names in (("confirm-1", FIRST, [FIRST]), ("confirm-9", SECOND, [SECOND]),
                              ("confirm-1", f"{SECOND} + {INVOICE}", [INVOICE, SECOND]),
                              ("confirm-1", "tool:lookup_order~0.20=error", ["tool:lookup_order~0.2=error"]),
                              ("confirm-1", "tool:lookup_order#1=gone", ["tool:lookup_order#1=gone"])):
        assert plain(hunt.landing(arm, asked)) == {
            "runs": 0, "landed": 0, "not_counted": 0, "changes": [{"change": name, "landed": 0} for name in names]}, asked


@pytest.mark.parametrize(("position", "fault", "asked"), [
    ("~0.30", "error", ("tool:lookup_order~0.30=error", RATE)), ("~0.3", "gone", ("tool:lookup_order~0.3=gone",))])
def test_a_stored_name_break_would_write_otherwise_now_is_found(
        desk: Project, position: str, fault: str, asked: tuple[str, ...]) -> None:
    """A rate with a digit more, and a fault this Break does not have."""
    from poisson_break.hunt import run_arm

    write_script(desk, ["oooooo."] * 9)
    run_arm(opened(desk, HUNT), "confirm-1", ["k1", "k2", "k3"], RATE, repeats=3)

    def older(_: int, row: dict[str, Any]) -> None:
        row["meta"]["poisson_break"]["condition"]["changes"][0].update(call=position, fault=fault)

    rewritten(desk, "confirm-1", older)
    held = counts(desk, "confirm-1", RATE)
    assert held["runs"] == 9 and held["landed"]
    for one in asked:
        found = opened(desk, HUNT).landing("confirm-1", one)
        assert {key: found[key] for key in ("runs", "landed", "not_counted")} == {
            key: held[key] for key in ("runs", "landed", "not_counted")}, one
        assert [change["landed"] for change in found["changes"]] == [held["landed"]], one
