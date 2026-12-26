"""`base_probability` for a hunt whose settings changed after it was made.

`hunt.json` holds the settings a hunt was made with and, under `later_settings`, each it ran under since. Held here:

- every row the hunt stored is answered, one on a tool classed since or under a setting or a value added since among
  them, and one on a tool the settings have dropped since;
- a row that is not the hunt's is refused in one line: of another case, of a stage its arm is not of, with a change on a
  tool that was `off` all along, on a setting or a value no settings of the hunt held, or with a part missing;
- the word for its probability is that of the strategy that drew the row, whatever strategy the arm was begun under.
"""

from __future__ import annotations

import contextlib
import copy
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import Project
from tests.hunt_support import entry, hunt
from tests.rate_support import project
from tests.test_hunt_distribution import ERROR, module, records

OTHER = "tool:check_policy#1=error"
#: The keys of a record that one made by 0.3.8 or before does not hold.
SINCE_0_3_9 = ("agent_version", "target")
SLOW, FAST = "env:MODE=slow", "env:MODE=fast"


def _edit(p: Project, *pairs: tuple[str, str]) -> None:
    text = p.settings.read_text(encoding="utf-8")
    for old, new in pairs:
        assert text.count(old) == 1, (old, text)
        text = text.replace(old, new)
    p.settings.write_text(text, encoding="utf-8")


def _searches(p: Project, *conditions: str, strategy: str = "screen", probability: float = 1.0) -> None:
    from tests.commands_support import opened

    with contextlib.chdir(p.folder):
        hunt().run_search(opened(p, "desk-1"), [entry(text, ["k1"], strategy=strategy, probability=probability,
                                                      as_text=True)
                                                for text in conditions])


@pytest.fixture
def changed(tmp_path: Path) -> Project:
    """A hunt made with `check_policy` off and no setting to vary. Then the tool is classed and `MODE` varied over one
    value; then `lookup_order` is off and `MODE` has another value alone. One run is stored under each."""
    from tests.commands_support import prepared

    p = project(tmp_path)
    _edit(p, ('"check_policy" = "read"', '"check_policy" = "off"'))
    prepared(p, [], name="desk-1")
    _searches(p, ERROR)
    _edit(p, ('"check_policy" = "off"', '"check_policy" = "read"'), ("[search]", '[vary.env]\nMODE = ["slow"]\n\n[search]'))
    _searches(p, OTHER, SLOW)
    _edit(p, ('"lookup_order" = "read"', '"lookup_order" = "off"'), ('MODE = ["slow"]', 'MODE = ["fast"]'))
    _searches(p, FAST)
    return p


def test_every_row_the_hunt_stored_is_answered(changed: Project) -> None:
    folder = changed.hunt("desk-1")
    said = {record["condition"]["name"]: module().base_probability(record, folder).state
            for record in (*records(changed, "desk-1", "control"), *records(changed, "desk-1", "search"))}
    assert set(said) == {"", ERROR, OTHER, SLOW, FAST}
    assert said[ERROR] == said[""] == "in_mix" and said[SLOW] == said[FAST] == "not_in_mix"


def _wrong(good: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any]]]:
    def one(**over: Any) -> dict[str, Any]:
        record = copy.deepcopy(good)
        change = record["condition"]["changes"][0]
        for key, value in over.items():
            (change if key in change else record)[key] = value
        return record

    yield "another case", one(case="k99")
    yield "another stage", one(stage="confirm")
    yield "a tool nobody lists", one(tool="send_mail")
    yield "a setting nobody varied", one(surface="env", tool="REGION", fault="slow", call=None)
    yield "a value nobody listed", one(surface="env", tool="MODE", fault="medium", call=None)
    for key in good:
        if key not in ("schema", *SINCE_0_3_9):
            yield f"no {key}", {name: value for name, value in good.items() if name != key}
    for part in ("condition", "selection"):
        for key in good[part]:
            record = copy.deepcopy(good)
            del record[part][key]
            yield f"no {part}.{key}", record
        yield f"{part} is text", one(**{part: "x"})
    for key in ("surface", "tool", "fault", "call"):
        record = copy.deepcopy(good)
        del record["condition"]["changes"][0][key]
        yield f"a change with no {key}", record


def test_a_row_made_before_0_3_9_is_answered_as_one_made_since(changed: Project) -> None:
    """It holds neither the agent's version nor the function called, and the answer rests on neither."""
    folder = changed.hunt("desk-1")
    for record in records(changed, "desk-1", "search"):
        earlier = {name: value for name, value in record.items() if name not in SINCE_0_3_9}
        assert len(earlier) == len(record) - 2
        assert module().base_probability(earlier, folder) == module().base_probability(record, folder)


def test_a_row_that_is_not_the_hunts_is_refused_in_one_line(changed: Project) -> None:
    folder = changed.hunt("desk-1")
    good = next(one for one in records(changed, "desk-1", "search") if one["condition"]["name"] == ERROR)
    assert module().base_probability(good, folder).state == "in_mix"
    for what, record in _wrong(good):
        with pytest.raises(ValueError) as caught:
            module().base_probability(record, folder)
        assert str(caught.value) and "\n" not in str(caught.value), what


def test_a_tool_that_was_off_all_along_is_refused(tmp_path: Path) -> None:
    from tests.commands_support import prepared

    p = project(tmp_path)
    _edit(p, ('"check_policy" = "read"', '"check_policy" = "off"'))
    prepared(p, [], name="desk-1")
    _searches(p, ERROR)
    (record,) = records(p, "desk-1", "search")
    record["condition"]["changes"][0]["tool"] = "check_policy"
    with pytest.raises(ValueError, match="check_policy"):
        module().base_probability(record, p.hunt("desk-1"))


def test_the_word_is_that_of_the_strategy_that_drew_the_row(tmp_path: Path) -> None:
    """The arm keeps the word of the strategy it was begun under; the rows are drawn by three."""
    from tests.commands_support import prepared

    p = project(tmp_path)
    prepared(p, [], name="desk-1")
    _searches(p, ERROR)
    _searches(p, OTHER, strategy="random", probability=0.25)
    _searches(p, "tool:lookup_order#1=timeout", strategy="tests.strategies:Fixed", probability=0.5)
    folder = p.hunt("desk-1")
    said = {record["selection"]["strategy"]: module().base_probability(record, folder).probability_kind
            for record in records(p, "desk-1", "search")}
    assert said == {"screen": "fixed_order", "random": "first_draw_no_repeats", "tests.strategies:Fixed": "strategy_own"}
    assert {module().base_probability(one, folder).probability_kind
            for one in records(p, "desk-1", "control")} == {"not_drawn"}
