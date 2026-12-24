"""A setting of one's own whose value holds the join, or whose name holds `=`.

`[vary.env]` takes any name and any text as a value, and a condition's name is `env:<name>=<value>`, joined to the
others by ` + `. So `prompt = ["concise + polite"]` gives a name with the join inside one change, and `"a=b" = ["c"]`
a name with two `=`. Held here:

- every such line reads back, through `parse` with the settings' table, as the one change it was made from, alone and
  joined to other changes, and its name is written as it always was;
- a name that read before reads as it did, and a bad name is refused in the words it was;
- the proposals log reads such a name back as that change when it is given the table;
- a table where one name would stand for two conditions is refused when the settings are read: a value or a setting's
  name that holds the join followed by the start of a change, and two lines that give the same name.
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path

import pytest

from tests.changes_support import changes
from tests.search_support import search
from tests.settings_support import doc, refused, settings

ODD = {
    "prompt": ["concise + polite", "plain"],
    "tone": ["a +", " + b", "x + y + z", "+", " "],
    "a=b": ["c", "d=e"],
    "k": ["v=w", "=", "v"],
    "x + y": ["v"],
    "=": ["1"],
    "level": [3, 2.5, True],
}
OTHERS = ["tool:lookup#1=error", "input:typos", "tool:lookup~0.5=timeout"]


def odd_changes() -> list[tuple[str, str]]:
    return [(setting, str(value)) for setting, values in ODD.items() for value in values]


@pytest.mark.parametrize("setting, value", odd_changes())
def test_a_listed_setting_reads_back_as_the_one_change_it_was_made_from(setting: str, value: str) -> None:
    c = changes()
    change = c.Change(surface="env", tool=setting, fault=value, call=None)
    text = c.name(change)
    assert text == f"env:{setting}={value}", "its name is written as it always was"
    assert c.parse(text, env=ODD) == c.Condition(changes=(change,))


@pytest.mark.parametrize("setting, value", odd_changes())
def test_joined_to_other_changes_it_is_still_that_one_change(setting: str, value: str) -> None:
    c = changes()
    change = c.Change(surface="env", tool=setting, fault=value, call=None)
    for others in itertools.chain.from_iterable(itertools.combinations(OTHERS, n) for n in (1, 2, 3)):
        whole = c.Condition(changes=tuple(sorted([change, *c.parse(" + ".join(others)).changes], key=c.name)))
        assert c.parse(c.name(whole), env=ODD) == whole, c.name(whole)


def test_two_odd_settings_in_one_condition_read_back() -> None:
    c = changes()
    for (s1, v1), (s2, v2) in itertools.combinations(odd_changes(), 2):
        if s1 == s2:
            continue
        pair = [c.Change(surface="env", tool=s, fault=v, call=None) for s, v in ((s1, v1), (s2, v2))]
        whole = c.Condition(changes=tuple(sorted(pair, key=c.name)))
        assert c.parse(c.name(whole), env=ODD) == whole, c.name(whole)


@pytest.mark.parametrize("text, setting, value", [
    ("env:a=b=c", "a", "b=c"),
    ("env:note=x=y=z", "note", "x=y=z"),
])
def test_a_name_that_read_before_reads_as_it_did(text: str, setting: str, value: str) -> None:
    """The name ends at the first `=` wherever the settings list that reading."""
    c = changes()
    env = {setting: [value], "other": ["1"]}
    (change,) = c.parse(text, env=env).changes
    assert (change.tool, change.fault) == (setting, value)


@pytest.mark.parametrize("text, env", [
    ("tool:lookup#1=error + bogus", None),
    ("env:prompt=plain + inptu:typos", ODD),
    ("env:prompt=concise + rude", ODD),
    ("env:prompt=concise", ODD),
    ("env:a=x", ODD),
    ("env:a=b", ODD),
    ("input:typos +  + input:padded", None),
])
def test_a_bad_name_is_refused_in_the_words_it_was(text: str, env: dict[str, list[object]] | None) -> None:
    """Splitting at every join and reading each piece is how a name was read, and is still what a bad one is told."""
    c = changes()
    try:
        for piece in text.split(" + "):
            c._parse_one(piece, env)
    except c.ChangeError as wrong:
        first = str(wrong)
    else:
        raise AssertionError(f"{text!r} is not a bad name")
    with pytest.raises(c.ChangeError) as caught:
        c.parse(text, env=env)
    assert str(caught.value).startswith(first)


def test_the_setting_a_name_gives_is_the_one_the_table_lists() -> None:
    """`env:a=b=c` is `a=b` set to `c` where that is what the settings list."""
    c = changes()
    (change,) = c.parse("env:a=b=c", env={"a=b": ["c"]}).changes
    assert (change.tool, change.fault) == ("a=b", "c")


def test_a_table_never_read_from_settings_that_gives_one_name_twice_is_refused() -> None:
    c = changes()
    with pytest.raises(c.ChangeError):
        c.parse("env:a=b=c=d", env={"a=b": ["c=d"], "a=b=c": ["d"]})


# ---------------------------------------------------------------------------
# the proposals log
# ---------------------------------------------------------------------------


def _log(tmp_path: Path, names: list[str]) -> Path:
    path = tmp_path / "proposals.jsonl"
    path.write_text("".join(json.dumps({"strategy": "screen", "condition": name, "reason": "r", "probability": 0.5,
                                        "state": "run", "cases": ["c1"]}) + "\n" for name in names), encoding="utf-8")
    return path


def test_the_log_reads_an_odd_name_back_as_its_one_change_when_given_the_table(tmp_path: Path) -> None:
    c = changes()
    wanted = [c.Condition(changes=(c.Change(surface="env", tool=setting, fault=value, call=None),))
              for setting, value in odd_changes()]
    wanted.append(c.parse("env:a=b=c + env:prompt=concise + polite + tool:lookup#1=error", env=ODD))
    path = _log(tmp_path, [c.name(one) for one in wanted])
    assert [entry.condition for entry in search().read_log(path, env=ODD)] == wanted


def test_a_stage_taken_up_reads_its_log_with_the_settings_table(tmp_path: Path) -> None:
    """What a stage hands its strategy as proposed before is the change each name was made from."""
    c = changes()
    wanted = [c.Condition(changes=(c.Change(surface="env", tool=setting, fault=value, call=None),))
              for setting, value in odd_changes()]
    path = _log(tmp_path, [c.name(one) for one in wanted])
    assert [entry.condition for entry in search()._logged_before(path, ODD)] == wanted


def test_the_log_given_the_path_alone_reads_by_form_as_it_did(tmp_path: Path) -> None:
    path = _log(tmp_path, ["env:prompt=concise + polite", "env:a=b=c", "env:k=v + input:typos"])
    read = [[(change.surface, change.tool, change.fault) for change in entry.condition.changes]
            for entry in search().read_log(path)]
    assert read == [[("env", "prompt", "concise + polite")], [("env", "a", "b=c")],
                    [("env", "k", "v"), ("input", None, "typos")]]


# ---------------------------------------------------------------------------
# a table where one name would stand for two conditions
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("line, held", [
    ('z = ["1", "1 + input:typos"]', "1 + input:typos"),
    ('z = ["1", "1 + env:z=1"]', "1 + env:z=1"),
    ('z = ["1", "1 + env:z=1 + input:typos"]', "1 + env:z=1 + input:typos"),
    ('note = ["v1 + tool:x"]', "v1 + tool:x"),
    ('note = ["v1 + user:bob"]', "v1 + user:bob"),
    ('note = ["v1 + model:"]', "v1 + model:"),
    ('"x + tool:y" = ["v"]', "x + tool:y"),
])
def test_a_value_or_a_name_that_holds_the_join_and_the_start_of_a_change_is_refused(line: str, held: str) -> None:
    error = refused(doc(vary__env=line))
    assert error.key.startswith("vary.env") and held in str(error)


@pytest.mark.parametrize("lines", [
    '"a=b" = ["c"]\na = ["b=c"]',
    'a = ["b=c"]\n"a=b" = ["c"]',
    '"a=b" = ["x", "c=d"]\n"a=b=c" = ["d"]',
])
def test_two_lines_that_give_one_name_are_refused(lines: str) -> None:
    error = refused(doc(vary__env=lines))
    assert error.key.startswith("vary.env") and "env:a=b=c" in str(error)


@pytest.mark.parametrize("lines", [
    'prompt = ["concise + polite"]',
    '"a=b" = ["c"]',
    'a = ["b=c"]',
    'note = ["+ tool:x", "tool:x + y", "a +tool:x", "a + tool", "a + tools:x"]',
    '"x + y" = ["v"]',
])
def test_every_other_line_is_read_as_it_was(lines: str) -> None:
    settings().loads(doc(vary__env=lines))
