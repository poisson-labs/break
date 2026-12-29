"""The landing counts in the library: `confirm()`, `recheck()` and `replay()` hand them back, and the classes they are in
can still be built as a caller of Break 0.3.11 builds them.

The hunt is one scripted project of `tests/landing_support.py`, run in this process: the counts a function hands back are
held to the rows in the store, and what `replay` hands back to the calls the script makes.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from typing import Any, NamedTuple

import pytest

from tests.commands_support import Project, opened
from tests.landing_support import FIRST, HUNT, OLD_DESK, SECOND, TWO, counts, scripted, write_script


@pytest.fixture(scope="module")
def desk(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Project]:
    proj = scripted(tmp_path_factory.mktemp("library"), [SECOND, TWO], orders=3, repeats=3)
    with pytest.MonkeyPatch.context() as patch, contextlib.chdir(proj.folder):
        for name, value in {**proj.env, "BREAK_TEST_RUNS_LOG": str(proj.runs_log), "HOME": str(proj.home)}.items():
            patch.setenv(name, value)
        yield proj


class Handed(NamedTuple):
    confirmation: Any
    rechecked: list[Any]
    beside_old: list[Any]


@pytest.fixture(scope="module")
def handed(desk: Project) -> Handed:
    from poisson_break.confirm import confirm, recheck
    from poisson_break.settings import load

    write_script(desk, ["oi."] * 9, ["oox"] * 7 + ["ox"] + ["oo?"], ["ioox"] * 5 + ["ix"] * 4,
                 ["oox"] * 6 + ["ox"] * 3, ["ioox"] * 3 + ["oox"] * 6)
    confirmation = confirm(opened(desk, HUNT))
    write_script(desk, ["oox"] * 2 + ["ox"] * 6 + ["o?"], ["ioox"] * 4 + ["ix"] * 5)
    rechecked = recheck(opened(desk, HUNT))
    write_script(desk, ["oox"] + ["ox"] * 8, ["oox"] * 9, ["ix"] * 9, ["ioox"] * 9)
    old = _target(load(desk.settings), OLD_DESK)
    return Handed(confirmation, rechecked, recheck(opened(desk, HUNT), old=old))


def _target(settings: Any, entry: str) -> Any:
    import dataclasses

    from poisson_break.hunt import load_target

    return load_target(dataclasses.replace(settings, target=dataclasses.replace(settings.target, entry=entry)))


def plain(landing: Any) -> dict[str, Any]:
    """A count as `--json` writes it."""
    assert set(landing) == {"runs", "landed", "not_counted", "changes"}
    return {**landing, "changes": [dict(one) for one in landing["changes"]]}


def test_confirm_hands_back_each_candidates_counts(desk: Project, handed: Handed) -> None:
    first, second = handed.confirmation.tested
    assert plain(first.landing) == counts(desk, "confirm-1", SECOND) == {
        "runs": 8, "landed": 7, "not_counted": 1, "changes": [{"change": SECOND, "landed": 7}]}
    assert plain(second.landing) == counts(desk, "confirm-2", TWO)
    assert second.landing["landed"] == 5


def test_recheck_hands_back_the_counts_of_both_arms(desk: Project, handed: Handed) -> None:
    for rechecked, before, now in ((handed.rechecked, "reference-{}", "recheck-1-{}"),
                                   (handed.beside_old, "recheck-2-{}-old", "recheck-2-{}")):
        assert [one.finding for one in rechecked] == [1, 2]
        for one in rechecked:
            assert plain(one.landing_before) == counts(desk, before.format(one.finding), one.condition)
            assert plain(one.landing_now) == counts(desk, now.format(one.finding), one.condition)
    assert [(one.landing_before["landed"], one.landing_now["landed"]) for one in handed.rechecked] == [(6, 2), (3, 4)]
    assert [(one.landing_before["landed"], one.landing_now["landed"]) for one in handed.beside_old] == [(1, 9), (0, 9)]


def test_a_count_cannot_be_written_to(handed: Handed) -> None:
    for landing in (handed.confirmation.tested[0].landing, handed.rechecked[0].landing_before,
                    handed.rechecked[0].landing_now):
        with pytest.raises(TypeError):
            landing["landed"] = 0


def test_replay_hands_back_what_became_of_each_change(desk: Project, handed: Handed) -> None:
    from poisson_break.confirm import replay
    from poisson_break.records import Applied

    invoice = {"surface": "tool", "tool": "get_invoice", "fault": "error", "call": "#1"}
    second = {"surface": "tool", "tool": "lookup_order", "fault": "error", "call": "#2"}
    write_script(desk, ["oox"], ["io."])
    for landed in ((Applied(**invoice, applied=False, applied_call=None), Applied(**second, applied=True, applied_call=2)),
                   (Applied(**invoice, applied=True, applied_call=1), Applied(**second, applied=False, applied_call=None))):
        done = replay(opened(desk, HUNT), 2)
        assert done.applied == landed
        assert {call.change for call in done.calls} - {None} == {
            f"tool:{one.tool}{one.call}={one.fault}" for one in landed if one.applied}


def test_the_classes_are_built_with_the_arguments_they_took_before() -> None:
    from poisson_break.confirm import Rechecked, Replayed, Tested

    tested = Tested(number=1, condition=FIRST, arm="desk-1-confirm-1", verdict="confirmed", note=None, rate=1.0,
                    control_rate=0.0, difference=1.0, lo=None, hi=None, p=0.01, adjusted_p=0.01, repeats_needed=None,
                    inputs_needed=None, left_out={}, flagged=(), no_outcome=())
    rechecked = Rechecked(finding=1, condition=FIRST, phrase="fails less", before="desk-1-reference-1",
                          now="desk-1-recheck-1-1", rate_before=1.0, rate_now=0.0, difference=-1.0, lo=None, hi=None,
                          p=0.01, adjusted_p=0.01, repeats_needed=None, left_out={}, no_outcome=(), gap_days=0.0,
                          trace="poisson-trace fix-check")
    replayed = Replayed(finding=1, case="k1", seed=1, outcome="ok", kind=None, calls=())
    assert (tested.landing, rechecked.landing_before, rechecked.landing_now, replayed.applied) == (None, None, None, ())


def test_a_hunts_row_has_the_fields_it_had() -> None:
    """The counts are of an arm, and are on what an arm came to."""
    import dataclasses

    from poisson_break.hunt import RunRow

    assert [field.name for field in dataclasses.fields(RunRow)] == [
        "condition", "case", "seed", "outcome", "kind", "reported", "error", "landed", "came_back"]
