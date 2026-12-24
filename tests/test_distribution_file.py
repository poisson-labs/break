"""A mix file, read and checked before any run.

Invariants held here:
- BD.1   A file is refused in one line naming the key for: no `schema` or another one; an unknown key; a `name` that is
         empty, over 80 characters, of two lines, or holds `"` or a control character; a weight that is nought,
         negative, infinite, not a number, text, true or false, above 10^15 or of more than 12 decimal places; no
         condition; more than 10,000. `1e-3` is 0.001 exactly.
- BD.2   A condition the catalogue cannot read is refused with its suggestion; two keys that are one condition are
         refused, both named; so are "no change" and "" together, and two by-rate changes on one tool in one
         condition. Two conditions that act alike under different names are two entries.
- BD.3   A condition the settings do not allow is refused in the words a search's proposal is.
- BD.8   Each entry says where its weight came from. A `[source]` table is held to its six keys, a whole number of
         inputs and its one rule, takes no by-rate change, and is carried unchanged.
"""

from __future__ import annotations

import json
import random

import pytest

from tests.distribution_support import (
    SCHEMA,
    SHOP_WEIGHTS,
    SOURCE,
    document,
    mix_text,
    module,
    read,
    refusal,
    settings_allow,
    shop,
    source,
    wide,
)

ONE = {"input:typos": "1"}


# --- the file's keys ---


@pytest.mark.parametrize("line", ["", 'schema = "poisson_break.run/1"\n', 'schema = "poisson_break.distribution"\n',
                                  "schema = 1\n"], ids=["none", "another", "no-number", "a-number"])
def test_bd1_a_file_with_no_schema_or_another_is_refused(line: str) -> None:
    said = refusal(line + '[weights]\n"input:typos" = 1\n')
    assert "schema" in said and SCHEMA in said


def test_bd1_a_file_of_a_later_schema_is_told_it_is_from_a_newer_break() -> None:
    said = refusal('schema = "poisson_break.distribution/2"\n[weights]\n"input:typos" = 1\n')
    assert "schema" in said and "newer" in said


@pytest.mark.parametrize("text, key, nearest", [
    (f'schema = "{SCHEMA}"\nnmae = "x"\n[weights]\n"input:typos" = 1\n', "nmae", "name"),
    (f'schema = "{SCHEMA}"\n[weight]\n"input:typos" = 1\n', "weight", "weights"),
    (f'schema = "{SCHEMA}"\nowner = "x"\n[weights]\n"input:typos" = 1\n', "owner", None),
], ids=["a-slip", "a-table", "far-from-any"])
def test_bd1_a_key_a_mix_file_does_not_have_is_refused_with_the_nearest(text: str, key: str,
                                                                       nearest: str | None) -> None:
    said = refusal(text)
    assert key in said.split()[0]
    if nearest is not None:
        assert f"nearest is {nearest}" in said
    else:
        assert "nearest" not in said


@pytest.mark.parametrize("name", ["", "x" * 81, "two\nlines", 'a "quoted" word', "a\ttab", "a\x07bell", "a\x7fdelete"],
                         ids=["empty", "81-characters", "two-lines", "a-quote", "a-tab", "a-bell", "a-delete"])
def test_bd1_a_name_that_could_not_stand_in_the_sentence_is_refused(name: str) -> None:
    assert refusal(mix_text(ONE).replace("\n", f"\nname = {json.dumps(name)}\n", 1)).startswith("name")


def test_bd1_a_name_of_one_to_eighty_characters_is_held_as_written() -> None:
    for name in ("x", "x" * 80, "trafic d'août, 50% / 50%", "a\\b"):
        assert document(ONE, name=name)["name"] == name


def test_bd1_a_file_with_no_name_is_labelled_by_the_files_own_name() -> None:
    assert document(ONE, file="mix.toml")["name"] == "mix.toml"


#: Characters nobody sees that format the text or set its direction, each in a name.
UNSEEN = {"a right-to-left override": "traffic\u202e", "two isolates": "a\u2066b\u2069", "a zero-width space": "\u200b",
          "a zero-width space between spaces": " \u200b ", "a right-to-left mark": "a\u200fb",
          "a soft hyphen": "a\u00adb", "a byte-order mark": "\ufeffmix", "an Arabic letter mark": "a\u061cb",
          "a zero-width joiner": "a\u200db"}
BLANK = {"spaces": "   ", "one space": " ", "a no-break space": "\u00a0", "an ideographic space": "\u3000"}


@pytest.mark.parametrize("name", UNSEEN.values(), ids=UNSEEN.keys())
def test_a_name_with_a_character_that_formats_or_turns_the_text_is_refused(name: str) -> None:
    """Such a character is not seen, and one of them prints the rest of the rate's line backwards."""
    said = refusal(mix_text(ONE, name=name))
    (first,) = [char for char in name if not char.isprintable() or char == "\u00ad"][:1]
    assert said.startswith("name holds ") and f"U+{ord(first):04X}" in said
    assert all(char.isprintable() and char != "\u00ad" for char in said)


@pytest.mark.parametrize("name", BLANK.values(), ids=BLANK.keys())
def test_a_blank_name_is_refused(name: str) -> None:
    assert refusal(mix_text(ONE, name=name)) == "name is blank"


@pytest.mark.parametrize("file", ["traffic\u202e.toml", "\u200b", "   ", "\u00a0"],
                         ids=["a right-to-left override", "a zero-width space", "spaces", "a no-break space"])
def test_a_files_own_name_that_could_not_be_a_name_asks_for_one(file: str) -> None:
    with pytest.raises(module().MixError) as refused:
        read(mix_text(ONE), file=file)
    said = str(refused.value)
    assert said.startswith("name is missing, and the file's own name ") and said.endswith(": give the mix a name")
    assert all(char.isprintable() for char in said) and "\n" not in said
    assert read(mix_text(ONE, name="a week in November"), file=file)["name"] == "a week in November"


def test_a_name_in_any_script_with_nothing_unseen_is_held_as_written() -> None:
    for name in ("حركة المرور", "תנועה", "週の交通", "a week ↗", "x\u00a0y", " padded "):
        assert document(ONE, name=name)["name"] == name


# --- the weights ---


@pytest.mark.parametrize("weight", ["0", "0.0", "-1", "-0.5", "inf", "-inf", "nan", '"1"', "true", "false", "[1]",
                                    "1000000000000001", "1e16", "1e400", "0.0000000000001", "1e-13"])
def test_bd1_a_weight_that_is_not_a_number_above_nought_and_in_bounds_is_refused(weight: str) -> None:
    said = refusal(mix_text({"input:padded": "1", "input:typos": weight}))
    assert "input:typos" in said and "input:padded" not in said


def test_bd1_the_largest_and_the_finest_weight_are_read_exactly() -> None:
    held = document({"input:typos": "1000000000000000", "input:padded": "0.000000000001"})
    assert {one["condition"]: one["weight"] for one in held["entries"]} == {
        "input:padded": "1", "input:typos": "1" + "0" * 27}
    assert held["total"] == str(10**27 + 1)


def test_bd1_a_weight_written_with_an_exponent_is_its_exact_decimal() -> None:
    held = document({"input:typos": "1e-3", "input:padded": "0.999"})
    assert {one["condition"]: one["weight"] for one in held["entries"]} == {"input:padded": "999", "input:typos": "1"}
    assert held["id"] == document({"input:typos": "0.001", "input:padded": "0.999"})["id"]


@pytest.mark.parametrize("text", [f'schema = "{SCHEMA}"\n', f'schema = "{SCHEMA}"\n[weights]\n',
                                  f'schema = "{SCHEMA}"\nweights = 3\n'], ids=["no-table", "empty", "a-number"])
def test_bd1_a_mix_of_no_conditions_is_refused(text: str) -> None:
    assert "weights" in refusal(text)


def test_bd1_a_mix_holds_ten_thousand_conditions_and_no_more() -> None:
    on = settings_allow(tools={"a": "read"}, max_call=20_000)
    names = {f"tool:a#{call}=error": "1" for call in range(1, 10_002)}
    said = refusal(mix_text(names), on=on)
    assert "weights" in said and "10000" in said.replace(",", "")
    del names["tool:a#10001=error"]
    assert len(read(mix_text(names), on=on)["entries"]) == 10_000


# --- the conditions ---


def test_bd2_a_condition_the_catalogue_cannot_read_is_refused_with_its_suggestion() -> None:
    said = refusal(mix_text({"tool:lookup_order#1=timeuot": "1"}))
    assert "tool:lookup_order#1=timeuot" in said and "tool:lookup_order#1=timeout" in said


@pytest.mark.parametrize("first, second", [
    ("input:typos + tool:a#1=error", "tool:a#1=error + input:typos"),
    ("tool:a~0.3=error", "tool:a~0.30=error"),
    ("input:typos", "input:typos + input:typos"),
], ids=["the-other-order", "the-rate-spelt-two-ways", "a-repeat"])
def test_bd2_two_keys_that_are_one_condition_are_refused_and_both_named(first: str, second: str) -> None:
    said = refusal(mix_text({first: "1", "input:padded": "1", second: "2"}))
    assert first in said and second in said


def test_bd2_no_change_and_the_empty_key_are_one_condition() -> None:
    assert "no change" in refusal(mix_text({"no change": "1", "": "1"}))
    for key in ("no change", ""):
        assert [one["condition"] for one in document({key: "1", "input:typos": "1"})["entries"]] == ["", "input:typos"]


def test_bd2_two_by_rate_changes_on_one_tool_in_one_condition_are_refused() -> None:
    said = refusal(mix_text({"tool:search~0.03=error + tool:search~0.2=timeout": "1"}))
    assert "search" in said and "rate" in said


def test_bd2_by_rate_changes_on_two_tools_or_beside_a_call_of_another_are_read() -> None:
    names = ["tool:a#1=timeout + tool:search~0.03=error", "tool:a~0.2=timeout + tool:search~0.03=error"]
    assert [one["condition"] for one in document(dict.fromkeys(names, "1"))["entries"]] == names


def test_bd2_two_conditions_that_act_alike_are_two_entries() -> None:
    held = document({"tool:a#1-2=error": "1", "tool:a#1=error + tool:a#2=error": "3"})
    assert [(one["condition"], one["weight"]) for one in held["entries"]] == [
        ("tool:a#1-2=error", "1"), ("tool:a#1=error + tool:a#2=error", "3")]


@pytest.mark.parametrize("name, why", [
    ("tool:nobody#1=error", '"nobody" is off or has no line in the settings'),
    ("tool:check_policy#1=error", '"check_policy" is off or has no line in the settings'),
    ("tool:lookup_order#1=slow", "slow is turned off in the settings"),
    ("tool:lookup_order#1=lost_reply", 'lost_reply cannot land on "lookup_order"'),
    ("tool:lookup_order#4=error", "call 4 is past the settings' max_call of 3"),
    ("input:padded", "padded is turned off in the settings"),
    ("model:error#1", "no search can propose a change to the conversation or to the model's own calls in this "
                       "version of Break"),
], ids=["no-such-tool", "a-tool-that-is-off", "a-fault-off", "a-fault-that-cannot-land", "past-max-call",
        "an-operator-off", "a-model-call"])
def test_bd3_a_condition_the_settings_do_not_allow_is_refused_in_a_proposals_words(name: str, why: str) -> None:
    on = settings_allow(tools={"lookup_order": "read", "check_policy": "off"}, faults=("error", "timeout", "lost_reply"),
                        inputs=("typos",))
    said = refusal(mix_text({"input:typos": "1", name: "1"}), on=on)
    assert f"{json.dumps(name)}, which is outside what the settings allow: {why}" in said


# --- where the weights came from ---


def test_bd8_a_weight_the_user_wrote_is_declared() -> None:
    held = shop()
    assert held["kind"] == "declared" and held["sources"] == [{"kind": "declared"}]
    assert {one["source"] for one in held["entries"]} == {"declared"}


def test_bd8_breaks_own_weight_is_default() -> None:
    held = module().default(wide())
    assert held["kind"] == "default" and held["sources"] == [{"kind": "default"}]
    assert {one["source"] for one in held["entries"]} == {"default"}


def test_bd8_a_mix_counted_from_traces_carries_its_source_unchanged_and_is_still_declared() -> None:
    held = document(SHOP_WEIGHTS, source=source())
    assert held["kind"] == "declared"
    assert held["sources"] == [{"kind": "traces", "tool": "poisson-trace", "version": "0.6.0", "document": "0b1c",
                                "inputs": 18250, "rule": "share_when_called"}]
    assert {one["source"] for one in held["entries"]} == {"traces"}


@pytest.mark.parametrize("key", list(SOURCE))
def test_bd8_a_source_with_any_of_its_six_keys_missing_is_refused(key: str) -> None:
    assert f"source.{key}" in refusal(mix_text(ONE, source=source(**{key: None})))


@pytest.mark.parametrize("inputs", ["0", "-3", "1.0", "true", '"18250"'])
def test_bd8_a_source_counts_a_whole_number_of_inputs_above_nought(inputs: str) -> None:
    assert "source.inputs" in refusal(mix_text(ONE, source=source(inputs=inputs)))


@pytest.mark.parametrize("changed", [{"rule": '"share_of_all"'}, {"kind": '"declared"'}, {"owner": '"x"'}],
                         ids=["another-rule", "another-kind", "a-key-it-does-not-have"])
def test_bd8_a_source_of_another_rule_kind_or_key_is_refused(changed: dict[str, str]) -> None:
    assert f"source.{next(iter(changed))}" in refusal(mix_text(ONE, source=source(**changed)))


def test_bd8_a_mix_counted_from_traces_takes_no_by_rate_change() -> None:
    weights = {"input:typos": "1", "tool:search~0.03=error": "1"}
    assert "tool:search~0.03=error" in refusal(mix_text(weights, source=source()))
    assert len(document(weights)["entries"]) == 2


def test_bd1_the_entries_do_not_follow_the_files_order() -> None:
    names = list(SHOP_WEIGHTS)
    random.Random(1).shuffle(names)
    assert document({name: SHOP_WEIGHTS[name] for name in names})["entries"] == document(SHOP_WEIGHTS)["entries"]
