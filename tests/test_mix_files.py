"""Mix files nobody means to write: bytes that are not text, numbers of thousands of digits, names past any use, ten
thousand conditions. Each is read, or refused in one line that names what is wrong; none ends in an error of Python's
own. With them, the few things a mix does where the file leaves it a choice."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.distribution_support import SCHEMA, mix_text, module, settings_allow, wide

NINES = "9" * 5_000
TOP = f'schema = "{SCHEMA}"\n'
ONE = '"input:typos" = 1'


def read(text: str, *, file: str = "mix.toml", allowed: Any = None) -> dict[str, Any]:
    document: dict[str, Any] = module().loads(text, file=file, allowed=wide() if allowed is None else allowed)
    return document


def refusal(text: str, **how: Any) -> str:
    with pytest.raises(module().MixError) as caught:
        read(text, **how)
    return one_line(str(caught.value))


def one_line(said: str) -> str:
    assert said and said.splitlines() == [said], said
    assert len(said) < 700, f"{len(said)} characters is not a line anyone reads"
    return said


def weighing(weight: str) -> str:
    return mix_text({"input:typos": weight}, name="a mix")


def traces(**changed: str) -> str:
    keys = {"kind": '"traces"', "tool": '"poisson_trace"', "version": '"0.6.0"', "document": '"ab12"', "inputs": "100",
            "rule": '"share_when_called"', **changed}
    return "\n[source]\n" + "\n".join(f"{key} = {value}" for key, value in keys.items())


# ---- the file on disk


@pytest.mark.parametrize(("raw", "says"), [
    (f"{TOP}[weights]\n{ONE}\n# caf".encode() + b"\xe9\n", "line 4 of mix.toml is not text in UTF-8"),
    (f"{TOP}[weights]\n{ONE}\n".encode("utf-16"), "line 1 of mix.toml is not text in UTF-8"),
    (b"\x89PNG\r\n\x1a\n\x00\x00", "line 1 of mix.toml is not text in UTF-8"),
    (b"", "schema is missing"),
], ids=["latin_1", "utf_16", "a_picture", "empty"])
def test_a_file_whose_bytes_are_no_mix_is_refused_in_one_line(tmp_path: Path, raw: bytes, says: str) -> None:
    path = tmp_path / "mix.toml"
    path.write_bytes(raw)
    with pytest.raises(module().MixError) as caught:
        module().load(path, allowed=wide())
    assert says in one_line(str(caught.value))


def test_a_path_with_no_mix_at_it_is_refused_in_one_line(tmp_path: Path) -> None:
    for path, says in ((tmp_path / "none.toml", "there is no mix file at"), (tmp_path, "could not be read"),
                       ("a\0b.toml", "is not a path a file can have")):
        with pytest.raises(module().MixError) as caught:
            module().load(path, allowed=wide())
        assert says in one_line(str(caught.value))


def test_a_file_with_a_byte_order_mark_or_windows_line_ends_is_the_same_mix(tmp_path: Path) -> None:
    text = mix_text({"no change": "94.0", "input:typos": "0.4"})
    path = tmp_path / "mix.toml"
    path.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode())
    assert module().load(path, allowed=wide(), file="mix.toml") == read(text)


# ---- numbers


@pytest.mark.parametrize(("weight", "why"), [
    (NINES, "too many digits to be read"),
    ("9_" * 4_999 + "9", "too many digits to be read"),
    ("0x" + "f" * 5_000, "is above 1000000000000000"),
    ("0." + "3" * 5_000, "more than 12 decimal places"),
    ("1." + "0" * 5_000 + "1", "more than 12 decimal places"),
    ("1000000000000000.000000000001", "is above 1000000000000000"),
    ("1e999999999", "is above 1000000000000000"),
    ("1e-999999999", "more than 12 decimal places"),
    ("1e99999999999999999999", "not a number Break can read"),
    ("2026-12-23", "is not a number"),
], ids=["whole", "underscored", "hexadecimal", "places", "one_far_place", "just_past_the_most", "large", "small",
        "past_any_exponent", "a_date"])
def test_a_weight_of_any_length_is_refused_by_its_key(weight: str, why: str) -> None:
    said = refusal(weighing(weight))
    assert "input:typos" in said and why in said


def test_a_whole_number_too_long_to_read_is_found_on_its_line() -> None:
    assert "on line 5 " in refusal(mix_text({"no change": "1", "input:typos": NINES}))
    assert "inputs on line 12 " in refusal(mix_text(ONE, name="a mix", source=traces(inputs=NINES)))
    assert "too many digits" in refusal(f"{TOP}x = [\n{NINES},\n]\n[weights]\n{ONE}\n")


def test_a_long_number_under_a_string_that_looks_like_deep_nesting_is_refused_in_one_line() -> None:
    """Looking for the line of the number that is too long, each line is read alone; a line of a string above it that
    reads alone as lists nested a thousand deep must not end the search in an error of Python's own."""
    deep = 'name = """\nx = ' + "[" * 1000 + "]" * 1000 + '\n"""\n'
    assert "too many digits to be read" in refusal(f"{TOP}{deep}[weights]\n{ONE}\n\"input:padded\" = {NINES}\n")


def test_a_long_number_is_found_on_its_own_line_and_not_on_a_line_of_a_string_above_it() -> None:
    """A line of a string that reads alone as a key with a number too long is text, and is not the line named."""
    inside = f'name = """\ny = {NINES}\n"""\n'
    said = refusal(f"{TOP}{inside}[weights]\n{ONE}\n\"input:padded\" = {NINES}\n")
    assert '"input:padded" on line 7 is a whole number of too many digits' in said and "y on line" not in said


def test_a_string_of_many_lines_that_read_alone_as_long_numbers_is_still_refused_in_one_line() -> None:
    inside = 'name = """\n' + f"y = {NINES}\n" * 300 + '"""\n'
    said = refusal(f"{TOP}{inside}[weights]\n{ONE}\n\"input:padded\" = {NINES}\n")
    assert "is a whole number of too many digits to be read" in said and "y on line" not in said


def test_noughts_at_the_end_of_a_weight_are_not_decimal_places() -> None:
    plain = read(mix_text({"no change": "3", "input:typos": "1"}))
    for one in ("1.0000000000000000", "1." + "0" * 5_000, "0.1e1", "10000000000000000e-16"):
        assert read(mix_text({"no change": "3", "input:typos": one})) == plain
    assert "more than 12 decimal places" in refusal(weighing("1.0000000000001"))


# ---- names


@pytest.mark.parametrize(("key", "says"), [
    ("tool:" + "a" * 100_000 + "#1=error", "is outside what the settings allow"),
    ("tool:" + "a" * 100_000 + "#1=eror", "the catalogue cannot read it"),
    (" + ".join(f"tool:a#{call}=eror" for call in range(1, 5_001)), "the catalogue cannot read it"),
    (f"tool:a#{NINES}=error", "too many digits to be read"),
    (f"user:repeats@{NINES}", "too many digits to be read"),
    (f"tool:a#{'9' * 4_000}=error", "past the settings' max_call of 3"),
    ("input:ty\npos", "is not an input operator"),
    ("input:\x1b[31m\0", "is not an input operator"),
], ids=["a_tool", "a_slip", "changes_joined", "a_call_unread", "a_turn_unread", "a_call_read", "two_lines", "escapes"])
def test_a_condition_no_one_means_to_write_is_refused_in_one_short_line(key: str, says: str) -> None:
    said = refusal(mix_text({key: "1"}))
    assert says in said
    assert key[:5] in said


def test_a_key_or_a_label_of_any_length_is_refused_in_one_short_line() -> None:
    assert "is not a key of a mix file" in refusal(TOP + "b" * 100_000 + " = 1\n")
    assert "name is 100000 characters long, and 80 is the most" in refusal(mix_text(ONE, name="x" * 100_000))
    assert "a newer version of Break" in refusal(f'schema = "poisson_break.distribution/{NINES}"\n')


@pytest.mark.parametrize("deep", ["x = " + "[" * 50_000, "x = " + "{a = " * 50_000], ids=["lists", "tables"])
def test_a_file_nested_past_reading_is_refused(deep: str) -> None:
    assert "too deeply" in refusal(TOP + deep)


def test_with_no_name_the_label_is_the_last_part_of_the_path_and_the_path_is_kept() -> None:
    document = read(mix_text(ONE), file="mixes/november.toml")
    assert (document["name"], document["file"]) == ("november.toml", "mixes/november.toml")
    assert "give the mix a name" in refusal(mix_text(ONE), file='the "real" one.toml')
    assert read(mix_text(ONE, name="real"), file='the "real" one.toml')["name"] == "real"


def test_a_source_that_could_not_be_stored_as_written_is_refused() -> None:
    assert "source.document is not text" in refusal(mix_text(ONE, source=traces(document="2026-12-23")))
    assert "source.version is not text" in refusal(mix_text(ONE, source=traces(version="0.6")))
    assert "source.inputs" in refusal(mix_text(ONE, source=traces(inputs="0x" + "f" * 5_000)))


# ---- many conditions


def test_ten_thousand_conditions_are_read_drawn_and_one_more_is_refused() -> None:
    on = settings_allow(tools={"a": "read"}, max_call=20_000)
    weights = {f"tool:a#{call}=error": f"{call % 97 + 1}.{call % 89:03d}" for call in range(1, 10_001)}
    document = read(mix_text(weights), allowed=on)
    assert len(document["entries"]) == 10_000
    assert json.loads(json.dumps(document)) == document
    assert len(module().plan(document, seed=1, number=1, draws=500, cases=12)) == 500
    slip = mix_text({**weights, "tool:a#10000=error": "0"})
    assert '"tool:a#10000=error"' in refusal(slip, allowed=on)
    assert "10001 conditions, and 10000 is the most" in refusal(mix_text({**weights, "no change": "1"}), allowed=on)


# ---- what a caller cannot ask for


def test_a_draw_and_a_statement_refuse_what_no_rate_has() -> None:
    document = read(mix_text(ONE))
    for wrong in ({"number": 0}, {"k": 0}, {"cases": 0}):
        with pytest.raises(ValueError, match="counted from 1"):
            module().draw(document, **{"seed": 1, "number": 1, "k": 1, "cases": 1, **wrong})
    for counts in ((11, 10, 0, 10), (-1, 10, 0, 10), (5, 10, -1, 10), (5, 10, 1, 10)):
        with pytest.raises(ValueError, match="no rate of"):
            module().statement(*counts)
    with pytest.raises(ValueError, match="is not finished"):
        module().statement(5, 50, 0, 100)
    with pytest.raises(ValueError, match="too small to state either end"):
        module().statement(4, 8, 0, 8)


def test_a_stress_mix_of_one_change_is_said_in_the_singular() -> None:
    document = module().default(settings_allow(tools={}, inputs=("typos",)))
    said = module().sentence(module().statement(50, 100, 0, 100), document, cases=1)
    assert said.startswith("Under Break's stress mix of 1 change (") and ", on 1 case, the agent failed in 50" in said
