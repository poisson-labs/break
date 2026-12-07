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
- the record's schema there is `poisson_break.run/1`, and the page states the additive rule.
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


def test_every_kind_a_failure_record_takes_is_one_the_page_lists() -> None:
    part = _part(ROWS)
    failure, signals = records().Failure, records().Signals
    zero = signals(gave_up=0, retry_storm=0, over_budget=0)
    for kind in (*records().KINDS, *records().SIGNALS):
        assert failure(kind=kind, signals=zero).to_dict()["kind"] == kind
        assert f"`{kind}`" in part, kind
    with pytest.raises(records().RecordError):
        failure(kind="not_a_kind", signals=zero)
