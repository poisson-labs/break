"""What Break writes into a Prove store is part of what Break promises, and the reference says it.

Another tool reading a hunt's store (Trace's `where`, for one) needs two things from Break: the
words a row's `outcome` takes, and where the kind of a failed run lives. The reference's section
"What another tool may read" names both, and this file holds the page to the code and the code to
the page:

- a row's `outcome` is `ok` or `failed`, and a run Break could not count has none;
- the failure kind is at `meta["poisson_break"]["failure"]["kind"]`, `None` for a run that is ok
  and for one not counted;
- the kinds the page lists are exactly Break's own (`records.KINDS`) and the promoted signals'
  (`records.SIGNALS`), with `own:<word>` for the user's check;
- the record's schema there is `poisson_break.run/1`, and the page states the additive rule;
- the target's own word is at `meta["poisson_break"]["target_outcome"]`, a string, or `None` when it
  reported none;
- the signals beside the kind keep their key, like every key of `poisson_break.run/1`, and the page
  says which counts they hold and what each counts are not promised;
- the agent's version and the function called are at `meta["poisson_break"]["agent_version"]` and
  `meta["poisson_break"]["target"]`, each with its rule, and the page says what a row with neither key is;
- the table of how Break's kinds read in Trace gives each of Break's kinds once, and no other word.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.conftest import REPO
from tests.hunt_support import case, condition, hunt, open_new, records, rows, targets

PAGE = REPO / "docs" / "reference.md"
SECTION = "What another tool may read"


def _section(text: str, heading: str) -> str:
    found = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## )", text, re.MULTILINE | re.DOTALL)
    assert found is not None, f"the reference has no section {heading!r}"
    return found.group(1)


def _part(lead: str) -> str:
    """The paragraph of the section that opens with the bold lead, up to the next bold lead."""
    section = _section(PAGE.read_text(encoding="utf-8"), SECTION)
    found = re.search(rf"\*\*{re.escape(lead)}\*\*(.*?)(?=\n\*\*|\Z)", section, re.DOTALL)
    assert found is not None, f"the section has no part {lead!r}"
    return re.sub(r"\s+", " ", found.group(1))


ROWS = "A row in a Prove store."
WORD = "The target's own word."
SIGNALS = "What the signals count is not promised."
VERSION = "The agent's version."
CALLED = "The function that was called."
IN_TRACE = "How Break's kinds read in Trace."


@pytest.fixture(autouse=True)
def _fresh() -> None:
    targets().reset()


# ---------------------------------------------------------------------------
# the page
# ---------------------------------------------------------------------------

def test_the_page_names_the_outcome_words_and_the_place_of_the_kind() -> None:
    part = _part(ROWS)
    assert "`outcome` is `ok` or `failed`" in part, part
    assert '`meta["poisson_break"]["failure"]["kind"]`' in part, part
    assert "`poisson_break.run/1`" in part, part
    assert "no key is renamed or removed, and keys are only added" in part, part


def test_the_kinds_the_page_lists_are_the_kinds_break_writes() -> None:
    part = _part(ROWS)
    listed = re.search(r"The kind is one of (.*?)\.", part)
    assert listed is not None, part
    words = re.findall(r"`([^`]+)`", listed.group(1))
    assert words == [*records().KINDS, *records().SIGNALS, f"{records().OWN_PREFIX}<word>"], words


def test_the_page_names_the_place_and_the_type_of_the_target_s_own_word() -> None:
    part = _part(WORD)
    assert '`meta["poisson_break"]["target_outcome"]` is a string' in part, part
    assert "or `None`" in part, part


def test_the_page_keeps_the_signals_key_and_says_what_it_counts_is_not_promised() -> None:
    part = _part(SIGNALS)
    assert '`meta["poisson_break"]["failure"]["signals"]`' in part, part
    assert "The key stays, like every key of `poisson_break.run/1`" in part, part
    assert "which counts it holds and what each one counts" in part, part
    assert "should read the kind instead" in part, part
    assert "does not cover" not in part and "private" not in part, part
    assert all(f"`{word}`" in part for word in records().SIGNALS), part


def test_the_page_names_the_place_and_the_rule_of_the_agent_s_version() -> None:
    part = _part(VERSION)
    assert '`meta["poisson_break"]["agent_version"]`' in part, part
    assert "`POISSON_AGENT_VERSION`" in part and "as the command began" in part, part
    assert "64 lowercase hexadecimal characters" in part and "`None`" in part, part


def test_the_page_names_the_place_and_the_rule_of_the_function_called() -> None:
    part = _part(CALLED)
    assert '`meta["poisson_break"]["target"]`' in part, part
    assert "`module:name`" in part and "`--old`" in part and "`None`" in part, part


def test_the_page_says_what_a_row_with_neither_key_is_and_which_breaks_refuse_them() -> None:
    assert "0.3.8" in _part(CALLED), _part(CALLED)
    assert "Break before 0.3.7 refuses a record or a line with a key added" in _part(ROWS), _part(ROWS)


def test_the_table_of_trace_s_kinds_gives_each_of_break_s_kinds_once() -> None:
    section = _section(PAGE.read_text(encoding="utf-8"), SECTION)
    _, _, after = section.partition(f"**{IN_TRACE}**")
    assert after, IN_TRACE
    table = after.split("\n\n")[1].splitlines()
    assert table[0] == "| Break's kind | Trace's kind |", table
    words = [word for row in table[2:] for word in re.findall(r"`([^`]+)`", row.split("|")[1])]
    assert sorted(words) == sorted([*records().KINDS, *records().SIGNALS, f"{records().OWN_PREFIX}<word>"]), words


# ---------------------------------------------------------------------------
# the store
# ---------------------------------------------------------------------------

def _kind(row: dict[str, object]) -> object:
    meta = row["meta"]
    assert isinstance(meta, dict)
    return meta["poisson_break"]["failure"]["kind"]


def test_a_stored_row_says_ok_failed_or_nothing_and_its_kind_is_where_the_page_says(tmp_path: Path) -> None:
    h = open_new(tmp_path / "break-runs", cases=[case("a"), case("b", does="crash"), case("c", does="instrument")])
    hunt().run_arm(h, "control", ["a", "b", "c"], condition(""), repeats=1)
    found = {row["case_id"]: (row["outcome"], _kind(row), row["meta"]["poisson_break"]["schema"])
             for row in rows(h, "control")}
    assert found == {"a": ("ok", None, "poisson_break.run/1"),
                     "b": ("failed", "crashed", "poisson_break.run/1"),
                     "c": (None, None, "poisson_break.run/1")}


def test_a_stored_row_keeps_the_target_s_own_word_where_the_page_says(tmp_path: Path) -> None:
    """Kept on an `ok` row and on a failed one; on a row whose kind is `failed` it is a word the settings list; and
    `None` where the target raised before it reported one."""
    h = open_new(tmp_path / "break-runs", fails={"outcomes": ["unresolved"]},
                 cases=[case("a", outcome="resolved"), case("b", outcome="unresolved"), case("c", does="crash"),
                        case("d", does="instrument")])
    hunt().run_arm(h, "control", ["a", "b", "c", "d"], condition(""), repeats=1)
    found = {row["case_id"]: (row["outcome"], _kind(row), row["meta"]["poisson_break"]["target_outcome"])
             for row in rows(h, "control")}
    assert found == {"a": ("ok", None, "resolved"), "b": ("failed", "failed", "unresolved"),
                     "c": ("failed", "crashed", None), "d": (None, None, None)}


def test_every_kind_a_failure_record_takes_is_one_the_page_lists() -> None:
    part = _part(ROWS)
    failure, signals = records().Failure, records().Signals
    zero = signals(gave_up=0, retry_storm=0, over_budget=0)
    for kind in (*records().KINDS, *records().SIGNALS):
        assert failure(kind=kind, signals=zero).to_dict()["kind"] == kind
        assert f"`{kind}`" in part, kind
    with pytest.raises(records().RecordError):
        failure(kind="not_a_kind", signals=zero)
