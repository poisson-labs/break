"""A hunt's folder and what reads it agree: a hunt is made whole or not at all, and a hunt that is there opens.

Held here:
- A new hunt whose making is interrupted or fails leaves no folder behind, takes no number and blocks no name, and a
  failed write of `hunt.json` leaves the file as it was and no temporary file beside it.
- A hunt opened again with its own cases in another order goes on in its own order: the same rows, nothing run again.
- A hunt opened again after a `[vary.env]` value, or the whole table, was taken out of the settings still reads the
  conditions it stored under that value, with the value's own type.
- `run_arm` refuses an empty list of cases and a case named twice, before anything is stored.
- A store that cannot be read is a `HuntError` of one line from `stored`, `budget` and the stages, never the store's
  own error.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from tests.hunt_support import (
    case,
    changes,
    condition,
    desk,
    hunt,
    hunt_json,
    open_new,
    rollout,
    rows,
    settings_for,
    some_cases,
    store_of,
    targets,
)


@pytest.fixture(autouse=True)
def _fresh() -> None:
    targets().reset()


def root(tmp_path: Path) -> Path:
    return tmp_path / "break-runs"


def hunts_in(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


def one_line(wrong: BaseException) -> bool:
    text = str(wrong)
    return bool(text.strip()) and "\n" not in text


def reopen(h: Any, *, cases: Any = None, settings: Any = None, target: Any = None) -> Any:
    return hunt().open_hunt(h.settings if settings is None else settings, target=desk() if target is None else target,
                            cases=h.cases if cases is None else cases, name=h.name, existing=True)


# ---------------------------------------------------------------------------
# a hunt is made whole or not at all
# ---------------------------------------------------------------------------


def _interrupt() -> Any:
    raise KeyboardInterrupt


def _no_room(*_: Any, **__: Any) -> Any:
    raise OSError(28, "No space left on device")


@pytest.mark.parametrize("name", [None, "mine"], ids=["numbered", "named"])
def test_an_interrupt_while_the_commit_is_read_leaves_no_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                name: str | None) -> None:
    """Reading the commit can take seconds. Ctrl-C there leaves nothing: the number is not used up and the name is
    free."""
    with monkeypatch.context() as patched:
        patched.setattr(hunt(), "_commit_reading", _interrupt)
        with pytest.raises(KeyboardInterrupt):
            open_new(root(tmp_path), name=name)
    assert hunts_in(root(tmp_path)) == []
    made = open_new(root(tmp_path), name=name)
    assert made.name == (name or "refund-agent-1")
    assert hunts_in(root(tmp_path)) == [made.name]


@pytest.mark.parametrize("name", [None, "mine"], ids=["numbered", "named"])
@pytest.mark.parametrize("fails", ["write", "replace"])
def test_a_hunt_whose_file_could_not_be_written_leaves_no_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                 name: str | None, fails: str) -> None:
    open_new(root(tmp_path), name="before")
    with monkeypatch.context() as patched:
        if fails == "write":
            patched.setattr(Path, "write_text", _no_room)
        else:
            patched.setattr(os, "replace", _no_room)
        with pytest.raises(OSError, match="No space left"):
            open_new(root(tmp_path), name=name)
    assert hunts_in(root(tmp_path)) == ["before"]
    made = open_new(root(tmp_path), name=name)
    assert made.name == (name or "refund-agent-1")


def test_an_interrupt_while_the_file_is_written_leaves_no_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as patched:
        patched.setattr(os, "replace", lambda *_: _interrupt())
        with pytest.raises(KeyboardInterrupt):
            open_new(root(tmp_path), name="mine")
    assert hunts_in(root(tmp_path)) == []


def test_a_failed_write_of_a_hunt_that_is_there_leaves_its_file_and_nothing_else(tmp_path: Path,
                                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """The first run of an arm writes the arm into `hunt.json`. When that write fails the file is as it was, no
    temporary file is left beside it, and nothing was run."""
    target = desk()
    h = open_new(root(tmp_path), target=target)
    before = (h.folder / "hunt.json").read_bytes()
    with monkeypatch.context() as patched:
        patched.setattr(os, "replace", _no_room)
        with pytest.raises(OSError, match="No space left"):
            hunt().control(h)
    assert (h.folder / "hunt.json").read_bytes() == before
    assert sorted(p.name for p in h.folder.iterdir()) == ["hunt.json"]
    assert target.runs == 0
    assert hunt().control(h).runs == 6


def test_the_file_is_written_through_a_temporary_file_of_its_own(tmp_path: Path) -> None:
    """Two writers of one hunt do not share a temporary file: one left by another writer is not taken for this
    writer's, and is not moved into place."""
    h = open_new(root(tmp_path))
    other = h.folder / "hunt.json.tmp"
    other.write_text("half of another writer's file", encoding="utf-8")
    hunt().control(h)
    assert other.read_text(encoding="utf-8") == "half of another writer's file"
    assert list(hunt_json(h)["arms"]) == [f"{h.name}-control"]
    assert sorted(p.name for p in h.folder.iterdir()) == ["hunt.json", "hunt.json.tmp", "store"]


def test_a_folder_left_half_made_is_still_not_opened_and_its_name_still_taken(tmp_path: Path) -> None:
    """What an earlier version, or a killed process, left: a folder with no file. It is no hunt, and nothing here
    removes a folder it did not make."""
    (root(tmp_path) / "refund-agent-1").mkdir(parents=True)
    with pytest.raises(hunt().HuntError, match="holds no hunt.json"):
        hunt().open_hunt(settings_for(root(tmp_path)), target=desk(), cases=some_cases(), name="refund-agent-1",
                         existing=True)
    with pytest.raises(hunt().HuntError, match="already in"):
        open_new(root(tmp_path), name="refund-agent-1")
    assert open_new(root(tmp_path), name=None).name == "refund-agent-2"


# ---------------------------------------------------------------------------
# the hunt's own order of cases
# ---------------------------------------------------------------------------


ORDERS = [("c3", "c2", "c1"), ("c2", "c3", "c1"), ("c1", "c3", "c2")]


@pytest.mark.parametrize("order", ORDERS, ids=["-".join(o) for o in ORDERS])
def test_a_hunt_opened_again_with_its_cases_in_another_order_goes_on_in_its_own(tmp_path: Path,
                                                                                order: tuple[str, ...]) -> None:
    cases = {one["id"]: one for one in some_cases()}
    h = open_new(root(tmp_path))
    first = hunt().control(h)
    before = (h.folder / "hunt.json").read_bytes()
    target = desk()
    again = reopen(h, cases=[cases[ident] for ident in order], target=target)
    assert [one["id"] for one in again.cases] == ["c1", "c2", "c3"]
    assert again.cases == h.cases
    assert hunt().control(again) == first
    assert target.runs == 0
    assert (h.folder / "hunt.json").read_bytes() == before
    assert hunt_json(h)["cases"] == ["c1", "c2", "c3"]


def test_a_stopped_control_taken_up_in_another_order_runs_what_is_missing_on_its_own_seeds(tmp_path: Path) -> None:
    """The arm stopped after its first case. Taken up with the cases the other way round, it is the arm an unstopped
    hunt gives: the same rows on the same seeds, and only the missing runs made."""
    whole = open_new(tmp_path / "whole")
    expected = [(row.case, row.seed, row.outcome) for row in hunt().control(whole).rows]
    h = open_new(root(tmp_path))

    def stop_after_the_first_case(done: int, total: int) -> None:
        if done == 2:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        hunt().control(h, on_progress=stop_after_the_first_case)
    assert dict(h.stored()) == {"control": 2}
    target = desk()
    again = reopen(h, cases=tuple(reversed(h.cases)), target=target)
    summary = hunt().control(again)
    assert [(row.case, row.seed, row.outcome) for row in summary.rows] == expected
    assert target.runs == 4


def test_other_cases_are_still_refused_whatever_their_order(tmp_path: Path) -> None:
    h = open_new(root(tmp_path))
    for cases in ((case("c3"), case("c2")), (case("c3"), case("c2"), case("c1"), case("c4")),
                  (case("c3"), case("c2"), case("other"))):
        with pytest.raises(hunt().HuntError, match="other cases"):
            reopen(h, cases=cases)


# ---------------------------------------------------------------------------
# a value taken out of [vary.env]
# ---------------------------------------------------------------------------


ENV = {"inventory": ["full", "empty"], "step_limit": [3, 8]}
NARROWED: list[dict[str, list[Any]] | None] = [{"inventory": ["full"], "step_limit": [3]}, {"inventory": ["full"]}, None]


def _env_hunt(tmp_path: Path) -> Any:
    settings = settings_for(root(tmp_path), env=ENV)
    one = {"id": "a", "input": "Where is order 7? Please refund it."}
    return hunt().open_hunt(settings, target=rollout(settings), cases=(one,), name="kept")


@pytest.mark.parametrize("env", NARROWED, ids=["a value of each", "a setting", "the table"])
def test_a_condition_stored_under_a_value_since_removed_is_still_read(tmp_path: Path, env: Any) -> None:
    """The arm ran under `env:step_limit=8`. With 8 taken out of the settings, the same call by the condition's name
    hands back the stored rows and runs nothing."""
    h = _env_hunt(tmp_path)
    first = hunt().run_arm(h, "confirm-1", ["a"], "env:step_limit=8", repeats=2)
    targets().reset()
    narrowed = settings_for(root(tmp_path), env=env)
    again = hunt().open_hunt(narrowed, target=rollout(narrowed), cases=h.cases, name="kept", existing=True)
    assert hunt().run_arm(again, "confirm-1", ["a"], "env:step_limit=8", repeats=2) == first
    assert targets().ROLLOUTS == []


@pytest.mark.parametrize("env", NARROWED, ids=["a value of each", "a setting", "the table"])
def test_a_removed_value_the_hunt_recorded_is_passed_with_its_own_type(tmp_path: Path, env: Any) -> None:
    """A later arm of the same condition, such as a recheck of a finding: the target is handed the number 8, as it
    was when the hunt ran under it, and the record says the change applied."""
    h = _env_hunt(tmp_path)
    hunt().run_arm(h, "confirm-1", ["a"], "env:step_limit=8", repeats=1)
    targets().reset()
    narrowed = settings_for(root(tmp_path), env=env)
    again = hunt().open_hunt(narrowed, target=rollout(narrowed), cases=h.cases, name="kept", existing=True)
    hunt().run_arm(again, "recheck-1-1", ["a"], "env:step_limit=8 + env:inventory=empty", repeats=1)
    cfg, _seed = targets().ROLLOUTS[0]
    assert (cfg["step_limit"], type(cfg["step_limit"]), cfg["inventory"]) == (8, int, "empty")
    (stored,) = rows(again, "recheck-1-1")
    assert [c["applied"] for c in stored["meta"]["poisson_break"]["condition"]["changes"]] == [True, True]


def test_a_value_only_a_later_opening_listed_is_remembered_too(tmp_path: Path) -> None:
    """The hunt was made with 3 and 8, opened again with 5 added and run under it, and opened a third time with 5
    gone: what `later_settings` recorded is read as the hunt's own."""
    h = _env_hunt(tmp_path)
    hunt().run_arm(h, "control", ["a"], condition(""), repeats=1)
    wider = settings_for(root(tmp_path), env={**ENV, "step_limit": [3, 8, 5]})
    second = hunt().open_hunt(wider, target=rollout(wider), cases=h.cases, name="kept", existing=True)
    first = hunt().run_arm(second, "confirm-1", ["a"], "env:step_limit=5", repeats=1)
    assert len(hunt_json(h)["later_settings"]) == 1
    targets().reset()
    third = hunt().open_hunt(h.settings, target=rollout(h.settings), cases=h.cases, name="kept", existing=True)
    assert hunt().run_arm(third, "confirm-1", ["a"], "env:step_limit=5", repeats=1) == first
    assert targets().ROLLOUTS == []


def test_a_value_no_opening_of_the_hunt_listed_is_still_refused(tmp_path: Path) -> None:
    h = _env_hunt(tmp_path)
    narrowed = settings_for(root(tmp_path), env={"inventory": ["full"]})
    again = hunt().open_hunt(narrowed, target=rollout(narrowed), cases=h.cases, name="kept", existing=True)
    for text in ("env:step_limit=9", "env:region=eu"):
        with pytest.raises(changes().ChangeError):
            hunt().run_arm(again, "confirm-1", ["a"], text, repeats=1)


def test_the_settings_own_values_come_first_and_a_new_hunt_knows_only_its_settings(tmp_path: Path) -> None:
    """A value the settings list now is passed as they list it now. The settings handed in apply from then on."""
    h = _env_hunt(tmp_path)
    as_text = settings_for(root(tmp_path), env={"step_limit": ["8"]})
    again = hunt().open_hunt(as_text, target=rollout(as_text), cases=h.cases, name="kept", existing=True)
    hunt().run_arm(again, "confirm-1", ["a"], "env:step_limit=8", repeats=1)
    cfg, _seed = targets().ROLLOUTS[0]
    assert cfg["step_limit"] == "8"
    fresh = hunt().open_hunt(as_text, target=rollout(as_text), cases=h.cases, name="fresh")
    with pytest.raises(changes().ChangeError):
        hunt().run_arm(fresh, "confirm-1", ["a"], "env:step_limit=3", repeats=1)


def test_candidates_written_under_a_removed_value_are_read_by_confirm(tmp_path: Path) -> None:
    from tests.confirm_support import confirm_module

    h = _env_hunt(tmp_path)
    hunt().run_arm(h, "control", ["a"], condition(""), repeats=1)
    wanted = [changes().parse("env:step_limit=8", env=ENV), changes().parse("env:inventory=empty", env=ENV)]
    confirm_module().write_candidates(h, wanted)
    again = hunt().open_hunt(settings_for(root(tmp_path)), target=rollout(h.settings), cases=h.cases, name="kept",
                             existing=True)
    assert list(confirm_module().read_candidates(again)) == wanted


# ---------------------------------------------------------------------------
# an arm's cases
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cases", [[], (), ["c1", "c1"], ["c1", "c2", "c1"]], ids=["empty list", "empty tuple", "twice",
                                                                               "twice, apart"])
def test_an_arm_of_no_cases_or_of_a_case_twice_is_refused_before_anything_is_stored(tmp_path: Path, cases: Any) -> None:
    """An arm is one condition on its cases, each once: with none there is no arm, and a case named twice would be
    stored once and handed back twice."""
    target = desk()
    h = open_new(root(tmp_path), target=target)
    before = (h.folder / "hunt.json").read_bytes()
    seen: list[tuple[int, int]] = []
    with pytest.raises(hunt().HuntError) as refused:
        hunt().run_arm(h, "confirm-1", cases, condition(""), repeats=1, on_progress=lambda a, b: seen.append((a, b)))
    assert one_line(refused.value)
    assert target.runs == 0 and seen == []
    assert (h.folder / "hunt.json").read_bytes() == before and dict(h.stored()) == {}


def test_an_arm_of_each_case_once_tells_its_progress_to_the_end(tmp_path: Path) -> None:
    h = open_new(root(tmp_path))
    seen: list[tuple[int, int]] = []
    made = hunt().run_arm(h, "confirm-1", ["c2", "c1"], condition(""), repeats=1,
                          on_progress=lambda a, b: seen.append((a, b)))
    assert [row.case for row in made] == ["c2", "c1"] and seen == [(1, 2), (2, 2)]


# ---------------------------------------------------------------------------
# a store that cannot be read
# ---------------------------------------------------------------------------


def _part(h: Any) -> Path:
    return sorted((h.store / f"{h.name}-control" / "episodes").glob("*.parquet"))[0]


def _cut(h: Any) -> None:
    _part(h).write_bytes(_part(h).read_bytes()[:40])


def _not_rows(h: Any) -> None:
    _part(h).write_bytes(b"not rows at all")


def _bad_manifest(h: Any) -> None:
    (h.store / f"{h.name}-control" / "manifest.json").write_text("{nope", encoding="utf-8")


DAMAGE = [_cut, _not_rows, _bad_manifest]


@pytest.mark.parametrize("damage", DAMAGE, ids=[d.__name__.strip("_") for d in DAMAGE])
@pytest.mark.parametrize("ask", ["stored", "budget", "control", "arm", "search"])
def test_a_store_that_cannot_be_read_is_one_refusal_of_the_hunts_own(tmp_path: Path, damage: Any, ask: str) -> None:
    target = desk()
    h = open_new(root(tmp_path), target=target)
    hunt().control(h)
    damage(h)
    again = reopen(h, target=target)
    ran = target.runs
    calls = {
        "stored": again.stored,
        "budget": again.budget,
        "control": lambda: hunt().control(again),
        "arm": lambda: hunt().run_arm(again, "confirm-1", ["c1"], condition(""), repeats=1),
        "search": lambda: hunt().run_search(again, [_entry()]),
    }
    with pytest.raises(hunt().HuntError) as refused:
        calls[ask]()
    assert one_line(refused.value) and "store" in str(refused.value)
    assert type(refused.value) is hunt().HuntError
    assert target.runs == ran, "nothing is run on a store that cannot be read"


def _entry() -> Any:
    from tests.hunt_support import entry

    return entry("tool:lookup_order#1=error", ["c1"])


def test_a_finished_arm_that_lost_its_rows_is_a_refusal_and_not_the_stores_own_error(tmp_path: Path) -> None:
    """The arm is marked complete and its rows are gone, so the store refuses the runs made again. That is the
    hunt's refusal, naming the run."""
    h = open_new(root(tmp_path))
    hunt().control(h)
    for part in (h.store / f"{h.name}-control" / "episodes").glob("*.parquet"):
        part.unlink()
    again = reopen(h)
    with pytest.raises(hunt().HuntError, match="-control") as refused:
        hunt().control(again)
    assert one_line(refused.value)


@pytest.mark.parametrize("field, value", [("replicate_index", "first"), ("seed", "not a seed"), ("wall_time", "slow")])
def test_a_stored_row_with_a_field_this_cannot_read_is_a_refusal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                 field: str, value: Any) -> None:
    from poisson_prove.store import Store

    h = open_new(root(tmp_path))
    hunt().control(h)
    read = Store.read

    def damaged(self: Any, run_id: str, *more: Any, **named: Any) -> Any:
        frame = read(self, run_id, *more, **named)
        frame[field] = frame[field].astype(object)
        frame.at[0, field] = value
        return frame

    monkeypatch.setattr(Store, "read", damaged)
    again = reopen(h)
    for ask in (again.budget, lambda: hunt().control(again)):
        with pytest.raises(hunt().HuntError, match="-control") as refused:
            ask()
        assert one_line(refused.value)


def test_a_stored_row_with_no_token_counts_reads_as_a_row_nobody_counted_tokens_for(tmp_path: Path,
                                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """The token counts are beside the row and may be missing whole: the row is still a row, at a cost nobody knows."""
    from poisson_prove.store import Store

    h = open_new(root(tmp_path), cases=some_cases(3, tokens=[1000, 500]),
                 limits={"input_per_million": 1.0, "output_per_million": 1.0})
    hunt().control(h)
    read = Store.read

    def without(self: Any, run_id: str, *more: Any, **named: Any) -> Any:
        frame = read(self, run_id, *more, **named)
        frame["backend_meta"] = None
        return frame

    monkeypatch.setattr(Store, "read", without)
    budget = reopen(h).budget()
    assert (budget.runs_spent, budget.dollars_spent, budget.no_token_count) == (6, None, 6)


def test_a_store_that_reads_is_read_as_before(tmp_path: Path) -> None:
    h = open_new(root(tmp_path))
    hunt().control(h)
    again = reopen(h)
    assert dict(again.stored()) == {"control": 6} and again.budget().runs_spent == 6
    assert store_of(again).count(f"{h.name}-control") == 6


# ---------------------------------------------------------------------------
# an arm asked for again as it was not made
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cases, text, repeats, said", [
    (["c1", "c2"], "tool:lookup_order#1=timeout", 2,
     'under "tool:lookup_order#1=error" and is asked for under "tool:lookup_order#1=timeout": an arm is one condition '
     "on its cases"),
    (["c1", "c2"], "", 2,
     'under "tool:lookup_order#1=error" and is asked for with no change: an arm is one condition on its cases'),
    (["c1", "c3"], "tool:lookup_order#1=error", 2,
     'on other cases than these: "c2" is missing, and "c3" is new. An arm is one condition on its cases'),
    (["c2", "c1"], "tool:lookup_order#1=error", 2,
     "on other cases than these: they are in another order. An arm is one condition on its cases"),
    (["c1", "c2"], "tool:lookup_order#1=error", 5,
     "with 2 repeats of each case and is asked for with 5: an arm keeps the repeats it was made with"),
], ids=["condition", "no condition", "cases", "order", "repeats"])
def test_an_arm_asked_for_again_says_what_changed(tmp_path: Path, cases: list[str], text: str, repeats: int,
                                                  said: str) -> None:
    target = desk()
    h = open_new(root(tmp_path), target=target)
    hunt().run_arm(h, "confirm-1", ["c1", "c2"], condition("tool:lookup_order#1=error"), repeats=2)
    ran = target.runs
    with pytest.raises(hunt().NotAsMade) as refused:
        hunt().run_arm(h, "confirm-1", cases, condition(text), repeats=repeats)
    assert str(refused.value) == f'the arm "confirm-1" was made {said}'
    assert target.runs == ran


def test_a_control_asked_for_from_python_with_repeats_the_settings_do_not_give_names_no_setting(tmp_path: Path) -> None:
    h = open_new(root(tmp_path))
    hunt().control(h)
    ids = [c["id"] for c in h.cases]
    with pytest.raises(hunt().NotAsMade) as refused:
        hunt().run_arm(h, "control", ids, condition(""), repeats=7)
    assert "search.control_repeats" not in str(refused.value) and "is asked for with 7" in str(refused.value)


def test_an_arm_whose_line_in_the_file_cannot_be_read_is_a_refusal(tmp_path: Path) -> None:
    h = open_new(root(tmp_path))
    hunt().control(h)
    path = h.folder / "hunt.json"
    held = json.loads(path.read_text(encoding="utf-8"))
    held["arms"][f"{h.name}-control"]["repeats"] = None
    path.write_text(json.dumps(held), encoding="utf-8")
    with pytest.raises(hunt().HuntError) as refused:
        hunt().control(h)
    assert type(refused.value) is hunt().HuntError and "hunt.json" in str(refused.value)
