"""What a hunt's own file says of its mix, what each arm's probability is, and the two functions that read them back.

- BD.34  every new hunt holds its kind and the whole mix in force when it was made
- BD.35  every arm says what the probability in its rows is, in one of a closed set of words
- BD.36  a row's share under the hunt's mix: found by its changes, never answered as nought, refused where the record is
  not this hunt's
- BD.37  the shape an older Break was seen to read: its own keys, unmoved, and the new ones beside them
- BD.38  the search stage is as it was: a repeat is dropped and logged, and `random` logs one over its space
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import Project, cases, opened, prepared, read_json, stored
from tests.distribution_support import mix_text, module, settings_allow
from tests.hunt_commit_support import CONFIRMED_CASES, CONFIRMED_SETTINGS, with_a_finding
from tests.hunt_support import entry, hunt
from tests.rate_support import WEIGHTS, document_of, hunt_file, project
from tests.test_commands_hunt_made_by_0_3_6 import unpacked

ERROR, TIMEOUT = "tool:lookup_order#1=error", "tool:lookup_order#1=timeout"
WORDS = {"each_draw", "first_draw_no_repeats", "fixed_order", "adaptive_step", "strategy_own", "not_drawn"}


def searched(p: Project, name: str, conditions: Mapping[str, float], *, strategy: str = "screen") -> None:
    """A hunt of the project's, its control run and one run made of each condition, as a search stores them."""
    made = prepared(p, [], name=name)
    with contextlib.chdir(p.folder):
        hunt().run_search(made, [entry(text, ["k1"], strategy=strategy, probability=probability)
                                 for text, probability in conditions.items()])


def records(p: Project, name: str, arm: str) -> list[dict[str, Any]]:
    return [row["meta"]["poisson_break"] for row in stored(p, name, arm)]


# ---------------------------------------------------------------------------
# the hunt's file
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("weights", [WEIGHTS, None], ids=["declared", "default"])
def test_bd34_a_new_hunt_holds_its_kind_and_the_whole_mix(tmp_path: Path, weights: dict[str, str] | None) -> None:
    """BD.34. Before any run, a hunt that searches says it is one, and holds the mix in force: the file `[rate]` names,
    or Break's own."""
    p = project(tmp_path, weights=weights, name="busy hours" if weights else None)
    from poisson_break.hunt import load_target, open_hunt
    from poisson_break.settings import load, read_cases

    with contextlib.chdir(p.folder):
        settings = load(p.settings)
        open_hunt(settings, target=load_target(settings), cases=read_cases(Path("cases.jsonl")), name="desk-1")
    held = hunt_file(p, "desk-1")
    assert held["kind"] == "hunt" and held["arms"] == {}
    allowed = settings_allow(tools={"lookup_order": "read", "check_policy": "read"},
                             faults=("error", "timeout", "rate_limited"), inputs=(), max_call=1)
    wanted = document_of(weights, name="busy hours") if weights else module().default(allowed)
    assert held["distribution"] == wanted and wanted["kind"] == ("declared" if weights else "default")
    assert module().distribution_of(p.hunt("desk-1")) == wanted


def test_bd34_a_hunts_mix_is_the_one_it_was_made_with(tmp_path: Path) -> None:
    """BD.34. The mix file edited later and the hunt taken up again: its file keeps the mix it was made with."""
    p = project(tmp_path)
    searched(p, "desk-1", {ERROR: 1.0})
    before = hunt_file(p, "desk-1")["distribution"]
    (p.folder / "mix.toml").write_text(mix_text({"no change": "1"}), encoding="utf-8")
    with contextlib.chdir(p.folder):
        hunt().run_search(opened(p, "desk-1"), [entry(TIMEOUT, ["k1"])])
    assert hunt_file(p, "desk-1")["distribution"] == before == document_of(WEIGHTS)


# ---------------------------------------------------------------------------
# what each arm's probability is
# ---------------------------------------------------------------------------


def _probability_kinds(p: Project, name: str = "desk-1") -> dict[str, str]:
    return {arm.removeprefix(f"{name}-"): line["probability_kind"] for arm, line in hunt_file(p, name)["arms"].items()}


def test_bd35_the_set_of_words_is_closed() -> None:
    """BD.35. The word for a strategy that is not built yet is there already."""
    assert set(module().PROBABILITY_KINDS) == WORDS and len(module().PROBABILITY_KINDS) == len(WORDS)


@pytest.mark.parametrize("strategy, word", [("screen", "fixed_order"), ("random", "first_draw_no_repeats"),
                                            ("tests.strategies:Fixed", "strategy_own")])
def test_bd35_a_search_arm_says_what_its_strategy_logs(tmp_path: Path, strategy: str, word: str) -> None:
    """BD.35. By the settings' strategy; a shrink made by the same hunt draws nothing whatever the strategy."""
    p = project(tmp_path, search={"strategy": strategy})
    searched(p, "desk-1", {ERROR: 1.0}, strategy=strategy)
    with contextlib.chdir(p.folder):
        hunt().run_search(opened(p, "desk-1"), [entry(TIMEOUT, ["k1"])], stage="shrink")
    assert _probability_kinds(p) == {"control": "not_drawn", "search": word, "shrink": "not_drawn"}


def test_bd35_an_arm_that_draws_nothing_says_so(tmp_path: Path) -> None:
    """BD.35. The control, the two arms of a confirm stage, its reference arm and a recheck's."""
    p = project(tmp_path, CONFIRMED_CASES, entry="tests.commands_targets:desk", **CONFIRMED_SETTINGS)
    with_a_finding(p)
    with contextlib.chdir(p.folder):
        hunt().run_arm(opened(p, "desk-1"), "recheck-1-1", ["k1"], ERROR, repeats=1)
    said = _probability_kinds(p)
    assert set(said.values()) == {"not_drawn"}
    assert {arm.split("-")[0] for arm in said} == {"control", "confirm", "reference", "recheck"}


# ---------------------------------------------------------------------------
# a row's share
# ---------------------------------------------------------------------------


def _answer(record: Any, folder: Path) -> tuple[Any, ...]:
    said = module().base_probability(record, folder)
    return (said.state, said.weight, said.total, said.distribution, said.kind, said.probability_kind)


def test_bd36_a_searched_row_is_in_the_mix_or_is_not_and_never_nought(tmp_path: Path) -> None:
    """BD.36. Two of the three searched conditions are in the hunt's mix, one with its changes the other way round. The
    third is in no entry: it is `not_in_mix` with no weight, which is not a share of nought."""
    pair = f"tool:check_policy#1=timeout + {ERROR}"
    p = project(tmp_path, weights={"no change": "2.5", ERROR: "1.5", pair: "1"})
    mix = document_of({"no change": "2.5", ERROR: "1.5", pair: "1"})
    searched(p, "desk-1", {ERROR: 1.0, pair: 1.0, TIMEOUT: 1.0})
    folder = p.hunt("desk-1")
    said = {}
    for record in records(p, "desk-1", "search"):
        name = record["condition"]["name"]
        blank = copy.deepcopy(record)
        blank["condition"]["name"] = ""
        blank["condition"]["changes"].reverse()
        assert _answer(blank, folder) == _answer(record, folder)
        said[name] = _answer(record, folder)
    known = (mix["id"], "declared", "fixed_order")
    assert said == {ERROR: ("in_mix", 3, 10, *known), pair: ("in_mix", 2, 10, *known),
                    TIMEOUT: ("not_in_mix", None, None, *known)}
    control = records(p, "desk-1", "control")[0]
    assert _answer(control, folder) == ("in_mix", 5, 10, mix["id"], "declared", "not_drawn")


def test_bd36_a_record_read_as_its_own_type_is_answered_the_same(tmp_path: Path) -> None:
    """BD.36. The mapping in a stored row, or the `RunRecord` read from it; the folder as a path or as text."""
    from poisson_break.records import RunRecord

    p = project(tmp_path)
    searched(p, "desk-1", {ERROR: 1.0})
    (record,) = records(p, "desk-1", "search")
    folder = p.hunt("desk-1")
    assert _answer(RunRecord.from_dict(record), folder) == _answer(record, str(folder)) == _answer(record, folder)


def test_bd36_a_hunt_an_older_break_made_has_no_mix(tmp_path: Path) -> None:
    """BD.36. The hunt 0.3.6 wrote: every row is `no_mix`, which is another answer than `not_in_mix`."""
    p = unpacked(tmp_path, "finished")
    folder = p.hunt("desk-1")
    assert module().distribution_of(folder) is None
    for arm in ("control", "search", "confirm-1"):
        assert _answer(records(p, "desk-1", arm)[0], folder) == ("no_mix", None, None, None, None, None)


def _keyed(tool: str) -> str:
    return hashlib.sha256(tool.encode()).hexdigest()


def test_bd36_a_record_that_is_not_this_hunts_is_refused(tmp_path: Path) -> None:
    """BD.36. Each in one line: a record of another hunt, one of an arm the hunt does not hold, and one whose tool's
    name has been replaced by a digest, which must never read as a condition that is not in the mix."""
    p = project(tmp_path)
    searched(p, "desk-1", {ERROR: 1.0, TIMEOUT: 1.0})
    folder = p.hunt("desk-1")
    good = records(p, "desk-1", "search")[0]
    assert _answer(good, folder)[0] == "in_mix"
    elsewhere, no_arm, keyed = (copy.deepcopy(good) for _ in range(3))
    elsewhere["hunt"] = "desk-2"
    no_arm["arm"] = "desk-1-confirm-7"
    keyed["condition"]["changes"][0]["tool"] = _keyed("lookup_order")
    keyed["condition"]["name"] = ""
    for record in (elsewhere, no_arm, keyed):
        with pytest.raises(ValueError) as caught:
            module().base_probability(record, folder)
        said = str(caught.value)
        assert said and "\n" not in said
    with pytest.raises(ValueError):
        module().base_probability(good, tmp_path)


# ---------------------------------------------------------------------------
# what an older Break reads
# ---------------------------------------------------------------------------


def _shape(value: Any) -> str:
    return "nothing" if value is None else type(value).__name__


def test_bd37_a_hunt_is_the_older_shape_with_the_new_keys_beside_it(tmp_path: Path) -> None:
    """BD.37. Break 0.3.6 reads a hunt that holds its own keys, each of its own type, with other keys beside them, and
    fails on a stage it does not know. So a hunt made here has exactly the keys 0.3.6 wrote and the two new ones, each
    arm's line has one key more, and no row of a hunt that searches says a word 0.3.6 does not know."""
    old = read_json(unpacked(tmp_path / "old", "finished").hunt("desk-1") / "hunt.json")
    p = project(tmp_path / "new", CONFIRMED_CASES, entry="tests.commands_targets:desk", **CONFIRMED_SETTINGS)
    with_a_finding(p)
    new = hunt_file(p, "desk-1")
    assert set(new) == set(old) - {"later_settings"} | {"kind", "distribution"}
    assert {key: _shape(new[key]) for key in old if key in new} == {key: _shape(old[key]) for key in old if key in new}
    assert new["schema"] == old["schema"]
    shared = set(new["arms"]) & set(old["arms"])
    assert {arm.removeprefix("desk-1-") for arm in shared} >= {"control", "confirm-1", "confirm-control", "reference-1"}
    for arm in shared:
        assert set(new["arms"][arm]) == set(old["arms"][arm]) | {"probability_kind"}
    known = {"control", "search", "shrink", "confirm", "reference", "recheck"}
    assert set(new["stages"]) <= known
    for arm in new["arms"]:
        assert {record["stage"] for record in records(p, "desk-1", arm.removeprefix("desk-1-"))} <= known


# ---------------------------------------------------------------------------
# the search
# ---------------------------------------------------------------------------


def test_bd38_the_search_still_drops_a_repeat_and_logs_one_over_its_space() -> None:
    """BD.38. A repeat proposed to the search stage is logged as dropped and not run, with a mix on file or not; and
    `random` logs one over the size of its space, on every proposal alike."""
    from tests import search_support as s

    batch = [s.proposal("tool:a#1=error"), s.proposal("tool:a#1=error"), s.proposal("tool:a#1=timeout")]
    result = s.stage(s.Fixed(batch, [s.proposal("tool:a#1=timeout"), s.proposal("tool:b#1=error")]))
    assert s.logged(result) == [("tool:a#1=error", "run"), ("tool:a#1=error", "dropped"), ("tool:a#1=timeout", "run"),
                                ("tool:a#1=timeout", "dropped"), ("tool:b#1=error", "run")]
    start = s.seen()
    left = s.search().coverage(start)
    proposed = s.stage(s.search().Random(), start).log
    assert {e.probability for e in proposed} == {1 / (left.singles_untried + left.pairs_untried)}
    assert len({s.text_of(e.condition) for e in proposed}) == len(proposed) > 5


def test_bd33_a_hunts_log_of_proposals_gains_no_key(tmp_path: Path) -> None:
    """BD.33. The lines a hunt writes to `proposals.jsonl` have the keys 0.3.6 wrote."""
    from tests.commands_support import cli

    old = (unpacked(tmp_path / "old", "finished").hunt("desk-1") / "proposals.jsonl").read_text(encoding="utf-8")
    keys = {tuple(sorted(json.loads(line))) for line in old.splitlines()}
    p = project(tmp_path / "new", cases(2, weak_to=["error"]), entry="tests.commands_targets:desk")
    assert cli(p, "hunt", "--yes").exit == 0
    new = (p.hunt("desk-1") / "proposals.jsonl").read_text(encoding="utf-8").splitlines()
    assert new and {tuple(sorted(json.loads(line))) for line in new} == keys
