"""The stored document of a mix and the id that names it.

Invariants held here:
- BD.4   The id is the SHA-256 of one exact text. Three documents, their texts and their ids are held byte for byte;
         the third holds two names that sort one way as written and the other way escaped.
- BD.5   One distribution has one id: whatever its weights are multiplied by, the order of the keys, the label, the
         file's name and where the weights came from.
- BD.6   The id changes when a weight changes, a condition is added or dropped, or the catalogue's number changes. Two
         spellings that act alike have two ids.
- BD.7   With no mix declared the document is Break's own: one entry of weight 1 for each single change the settings
         allow, and no "no change". It moves with the settings, and with nothing to vary there is none.
- BD.47  The digest of a condition's changes is four held constants, read from the record's own mappings, in either
         order, landed or not; any other shape is refused.
"""

from __future__ import annotations

import pytest

from tests.distribution_support import (
    DEFAULT_ID,
    SHOP_ID,
    SHOP_NAME,
    SHOP_TOOLS,
    SHOP_WEIGHTS,
    document,
    id_of,
    module,
    settings_allow,
    shop,
    source,
    written_changes,
)

SHOP_TEXT = (
    '{"cases":"uniform","catalogue":1,"entries":[["","470"],["input:typos","2"],["tool:issue_refund#1=lost_reply","3"],'
    '["tool:lookup_order#1=error","10"],["tool:lookup_order#1=timeout","15"]],"over":"condition",'
    '"schema":"poisson_break.distribution/1"}')
NO_CHANGE = "c6fcd2fbb6b4ea984375a2b18b65ef095daef73bddb07c978696e8f8c4e68b02"
TIMEOUT = "261129102790670a485de8a2a51ce9c71b02853af7a7731c1f51da3172d31b30"
TYPOS = "7c2b6b048ef80f9d9e58937bc8f5dd2293703b00578e441029d7007da1167105"
PAIR = "f6cf3018672fe5257414467a31833f87150a6a31de155e17fa025be809341c0d"


@pytest.mark.parametrize("weights, text, held_id", [
    (SHOP_WEIGHTS, SHOP_TEXT, SHOP_ID),
    ({"tool:search~0.03=error": "0.5", "input:typos + tool:search#1=timeout": "0.125", "tool:search#*=slow": "2"},
     '{"cases":"uniform","catalogue":1,"entries":[["input:typos + tool:search#1=timeout","1"],'
     '["tool:search#*=slow","16"],["tool:search~0.03=error","4"]],"over":"condition",'
     '"schema":"poisson_break.distribution/1"}',
     "98c78a44bbe9fa601d447f9181e3ee30835efb4a1a6e8f2f64394f163ee4fe75"),
    ({"": "1", "env:region=z": "1", "env:region=ü": "2", 'env:region=a"b': "3"},
     '{"cases":"uniform","catalogue":1,"entries":[["","1"],["env:region=a\\"b","3"],["env:region=z","1"],'
     '["env:region=\\u00fc","2"]],"over":"condition","schema":"poisson_break.distribution/1"}',
     "b5c8c04fcda55376d6f96b261cd510f86ed7d0994d674d7fdf33da87ded11f37"),
], ids=["a-shops-traffic", "decimals-a-pair-and-a-rate", "names-that-sort-otherwise-once-escaped"])
def test_bd4_the_text_and_the_id_of_three_mixes_are_held_byte_for_byte(weights: dict[str, str], text: str,
                                                                       held_id: str) -> None:
    held = document(weights)
    assert module().canonical_text(held) == text
    assert id_of(held) == held_id


def test_bd4_the_stored_document_holds_the_mix_whole() -> None:
    assert shop() == {
        "schema": "poisson_break.distribution/1", "id": SHOP_ID, "catalogue": 1, "over": "condition",
        "cases": "uniform", "kind": "declared", "name": SHOP_NAME, "file": "mix.toml", "total": "500",
        "entries": [
            {"condition": "", "weight": "470", "changes": NO_CHANGE, "source": "declared"},
            {"condition": "input:typos", "weight": "2", "changes": TYPOS, "source": "declared"},
            {"condition": "tool:issue_refund#1=lost_reply", "weight": "3", "source": "declared",
             "changes": module().changes_digest(written_changes("tool:issue_refund#1=lost_reply"))},
            {"condition": "tool:lookup_order#1=error", "weight": "10", "source": "declared",
             "changes": module().changes_digest(written_changes("tool:lookup_order#1=error"))},
            {"condition": "tool:lookup_order#1=timeout", "weight": "15", "changes": TIMEOUT, "source": "declared"}],
        "sources": [{"kind": "declared"}]}


EVEN = "a68385288d4e3a27832eedb344206506a9864d6c819e7858fb039ea98f4d4f08"


@pytest.mark.parametrize("weights", [
    {"input:typos": "1", "input:padded": "1"}, {"input:typos": "0.5", "input:padded": "0.5"},
    {"input:padded": "50", "input:typos": "50"}, {"input:typos": "1.0", "input:padded": "1.00"},
    {"input:typos": "1e-3", "input:padded": "0.001"},
], ids=["1-1", "halves", "fifties-the-other-order", "1.0-1.00", "an-exponent"])
def test_bd5_the_same_shares_have_the_same_id_however_they_are_written(weights: dict[str, str]) -> None:
    held = document(weights)
    assert id_of(held) == EVEN
    assert [one["weight"] for one in held["entries"]] == ["1", "1"] and held["total"] == "2"


def test_bd5_the_label_the_files_name_and_the_source_do_not_move_the_id() -> None:
    weights = {"input:typos": "1", "input:padded": "1"}
    assert {id_of(document(weights, name="another label")), id_of(document(weights, file="other/mix-2.toml")),
            id_of(document(weights, source=source()))} == {EVEN}


@pytest.mark.parametrize("weights, held_id", [
    ({"input:typos": "2", "input:padded": "1"}, "fa34a3b534a382d54f9cb5659d1a0b7517df2b6d6ca8757ac0445b20842ae8c4"),
    ({"input:typos": "1", "input:padded": "1", "no change": "1"},
     "1da7c016fae1809f311743d756c1e0cd8ed12196e1e5433d750c34003b894d9e"),
    ({"input:typos": "1"}, "454a8e8d214318863bdc879c6754134b0a8b4eeef5d76bc7d3888cdc16388ade"),
    ({"tool:a#1-2=error": "1"}, "9e279820a64902a96f0196475bc68516921ace96f3020b6b35588b32a5595217"),
    ({"tool:a#1=error + tool:a#2=error": "1"}, "f61bf6f4b522ec1cc2504101b3d35aa7525b0b2149c6a07edb2395062086ccb7"),
], ids=["one-weight-changed", "a-condition-added", "a-condition-dropped", "one-spelling", "another-that-acts-alike"])
def test_bd6_another_distribution_has_another_id(weights: dict[str, str], held_id: str) -> None:
    assert id_of(document(weights)) == held_id != EVEN


def test_bd6_the_catalogues_number_is_in_the_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module(), "CATALOGUE_VERSION", 2)
    held = document({"input:typos": "1", "input:padded": "1"})
    assert held["catalogue"] == 2
    assert id_of(held) == "c34748858e8c8560f4c2977a9862335e60db3d1fc98507c89e878417db010089"


def test_bd7_with_no_mix_declared_it_is_one_equal_entry_for_each_single_change() -> None:
    held = module().default(settings_allow())
    names = [one["condition"] for one in held["entries"]]
    assert id_of(held) == DEFAULT_ID
    assert len(names) == 89 and names == sorted(names) and held["total"] == "89"
    assert "" not in names and not any(" + " in name for name in names)
    assert {one["weight"] for one in held["entries"]} == {"1"}
    assert (held["kind"], held["name"], held["file"]) == ("default", None, None)


def test_bd7_breaks_own_mix_moves_with_the_settings() -> None:
    more_tools = module().default(settings_allow(tools={**SHOP_TOOLS, "search": "read"}))
    more_calls = module().default(settings_allow(max_call=4))
    assert (len(more_tools["entries"]), len(more_calls["entries"])) == (116, 117)
    assert len({DEFAULT_ID, id_of(more_tools), id_of(more_calls)}) == 3


def test_bd7_a_setting_of_the_users_own_is_in_breaks_mix_and_a_tool_that_is_off_is_not() -> None:
    held = module().default(settings_allow(tools={"lookup_order": "read", "send_email": "off"}, faults=("error",),
                                           inputs=(), max_call=1, env={"inventory": ["full", "empty"]}))
    assert [one["condition"] for one in held["entries"]] == ["env:inventory=empty", "env:inventory=full",
                                                             "tool:lookup_order#1=error"]


def test_bd7_with_nothing_to_vary_there_is_no_mix_of_breaks_own() -> None:
    mixes = module()
    with pytest.raises(mixes.MixError) as refused:
        mixes.default(settings_allow(tools={"lookup_order": "off"}, inputs=()))
    assert "nothing to draw from" in str(refused.value) and "\n" not in str(refused.value)


@pytest.mark.parametrize("name, digest", [("", NO_CHANGE), ("tool:lookup_order#1=timeout", TIMEOUT),
                                          ("input:typos", TYPOS), ("input:typos + tool:lookup_order#1=timeout", PAIR)],
                         ids=["no-change", "a-fault", "an-operator", "both"])
def test_bd47_the_digest_of_a_conditions_changes_is_held(name: str, digest: str) -> None:
    digests = module().changes_digest
    landed, missed = written_changes(name), written_changes(name, applied=False)
    assert digests(landed) == digests(missed) == digests(list(reversed(landed))) == digests(tuple(landed)) == digest
    assert digests([*landed, *landed]) == digest


@pytest.mark.parametrize("shape", [
    [["tool", "lookup_order", "timeout", "#1"]], ["tool", "lookup_order", "timeout", "#1"],
    "tool:lookup_order#1=timeout", "", {"surface": "input", "tool": None, "fault": "typos", "call": None},
    [{"surface": "input", "tool": None, "fault": "typos"}],
], ids=["a-list-of-four", "four-texts", "a-name", "an-empty-name", "one-change-not-in-a-list", "no-call"])
def test_bd47_any_other_shape_is_refused(shape: object) -> None:
    digests = module().changes_digest
    with pytest.raises(TypeError):
        digests(shape)
