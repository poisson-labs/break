"""A tool that is off counts as off however its line is written: `"off"`, or a table with the class in it.

`break.toml` takes `{ class = "off", repeatable = true }`, and a hunt's `hunt.json` keeps the table. Read as a tool the hunt
changed, it had `base_probability` answer `not_in_mix` for a record no run of the hunt could have made.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.commands_support import prepared
from tests.rate_support import project
from tests.test_base_probability_of_every_row import _edit, _searches
from tests.test_hunt_distribution import ERROR, module, records

TABLE = '{ class = "off", repeatable = true }'


def refusal(folder: Path, line: str) -> str:
    """What a record on a tool with this line is refused with, by a hunt made and run under it."""
    p = project(folder)
    _edit(p, ('"check_policy" = "read"', f'"check_policy" = {line}'))
    prepared(p, [], name="desk-1")
    _searches(p, ERROR)
    held = json.loads((p.hunt("desk-1") / "hunt.json").read_text(encoding="utf-8"))["settings"]["tools"]["check_policy"]
    assert held == ("off" if line == '"off"' else {"class": "off", "repeatable": True})
    (record,) = records(p, "desk-1", "search")
    assert module().base_probability(record, p.hunt("desk-1")).state == "in_mix"
    record["condition"]["changes"][0]["tool"] = "check_policy"
    with pytest.raises(ValueError) as caught:
        module().base_probability(record, p.hunt("desk-1"))
    return str(caught.value)


def test_off_in_a_table_is_refused_in_the_words_of_the_plain_one(tmp_path: Path) -> None:
    said = refusal(tmp_path / "plain", '"off"')
    assert "check_policy" in said and "have off" in said
    assert refusal(tmp_path / "table", TABLE) == said
