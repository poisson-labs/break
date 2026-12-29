"""`screen` on a setting of one's own that holds a line break, as most prompts do.

A proposal's reason is one line, whoever wrote the strategy, and `screen` names the setting and its value in it. Held here:

- a line break of every kind Python splits a text on, in a setting's value and in its name, is a space in the reason, and
  the condition keeps the text as it was listed;
- the stage tries each such value, and its log reads back as what was proposed;
- a long prompt is in the reason whole; two values that differ only in a line break are two conditions;
- the reason for a text of one line is the text as it is: a log written before is made again word for word when its hunt is
  taken up;
- `random` draws such a value alone and in a pair, with every line break kept.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from tests.search_support import catalogue, changes, rng, search, seen

BREAKS = {
    "line feed": "\n",
    "carriage return": "\r",
    "carriage return and line feed": "\r\n",
    "vertical tab": "\v",
    "form feed": "\f",
    "file separator": "\x1c",
    "group separator": "\x1d",
    "record separator": "\x1e",
    "next line": "\x85",
    "line separator": "\u2028",
    "paragraph separator": "\u2029",
}
each_break = pytest.mark.parametrize("mark", BREAKS.values(), ids=BREAKS.keys())
WHY = "every listed value of every setting once: "


def _start(env: Mapping[str, Sequence[str]], **over: Any) -> Any:
    return seen(control={"c1": {"a": 1}}, cat=catalogue(("error",), env=env), cases_per_condition=1, **over)


def _of_settings(entries: Any) -> list[tuple[str, str, str]]:
    """The setting, its value and the reason of each proposal of one setting."""
    return [(change.tool, change.fault, entry.reason) for entry in entries for change in entry.condition.changes
            if change.surface == "env"]


def _proposed(env: Mapping[str, Sequence[str]]) -> list[tuple[str, str, str]]:
    return _of_settings(search().Screen().propose(_start(env), 400, rng=rng()))


def test_the_kinds_of_line_break_here_are_all_there_are() -> None:
    splits = {chr(code) for code in range(0x110000) if len(f"a{chr(code)}b".splitlines()) == 2}
    assert splits == set(BREAKS.values()) - {"\r\n"}


@each_break
def test_a_line_break_in_a_value_is_a_space_in_the_reason_and_stays_in_the_condition(mark: str) -> None:
    prompt = f"Be brief.{mark}Be polite.{mark}Look it up."
    assert _proposed({"prompt": [prompt]}) == [("prompt", prompt, WHY + "prompt as Be brief. Be polite. Look it up.")]


@each_break
def test_a_line_break_in_a_setting_s_name_is_a_space_in_the_reason_and_stays_in_the_condition(mark: str) -> None:
    name = f"system{mark}prompt"
    assert _proposed({name: ["short"]}) == [(name, "short", WHY + "system prompt as short")]


@pytest.mark.parametrize("value, shown", [
    ("Be brief.\n", "Be brief."), ("\nBe brief.", " Be brief."), ("Be brief.\n\nBe polite.", "Be brief.  Be polite."),
    ("\n", ""),
], ids=["at the end", "at the start", "an empty line", "nothing else"])
def test_a_line_break_anywhere_in_a_value_leaves_one_line(value: str, shown: str) -> None:
    assert _proposed({"prompt": [value]}) == [("prompt", value, f"{WHY}prompt as {shown}")]


def test_a_long_prompt_is_in_the_reason_whole() -> None:
    lines = [f"Rule {n}: answer from the order's own record and from nothing else." for n in range(500)]
    prompt = "\n".join(lines)
    assert _proposed({"prompt": [prompt]}) == [("prompt", prompt, f"{WHY}prompt as {' '.join(lines)}")]


@pytest.mark.parametrize("value", ["short", "", "two  spaces ", "a\ttab", "3", "concise + polite"])
def test_the_reason_for_a_value_of_one_line_is_the_value_as_it_is(value: str) -> None:
    assert _proposed({"prompt": [value]}) == [("prompt", value, f"{WHY}prompt as {value}")]


@each_break
def test_a_stage_tries_each_value_and_its_log_reads_back_the_same(mark: str, tmp_path: Path) -> None:
    """Two of the values are one text on one line: they are two conditions all the same."""
    values = [f"Be brief.{mark}Be polite.", "Be brief. Be polite.", f"Guess.{mark}"]
    env = {"prompt": values, f"system{mark}prompt": ["short"]}
    ran: list[Any] = []

    def run(entries: Sequence[Any]) -> list[Any]:
        ran.extend(change.fault for entry in entries for change in entry.condition.changes if change.surface == "env")
        return [search().SeenRun(condition=entry.condition, case=case, seed=1, outcome="ok")
                for entry in entries for case in entry.cases]

    log = tmp_path / "proposals.jsonl"
    result = search().search_stage(search().Screen(), name="screen", seen=_start(env), rng=rng(), run=run, log=log)
    assert result.stopped is None
    assert ran == [*values, "short"]
    assert search().read_log(log, env=env) == result.log


@each_break
def test_random_draws_the_value_alone_and_in_a_pair(mark: str) -> None:
    prompt = f"Be brief.{mark}Be polite."
    drawn = search().Random().propose(_start({"prompt": [prompt]}), 400, rng=rng())
    names = {changes().name(one.condition) for one in drawn}
    assert names == {"tool:a#1=error", f"env:prompt={prompt}", f"env:prompt={prompt} + tool:a#1=error"}
