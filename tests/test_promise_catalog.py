"""The catalogue's fields that other programs read are listed on the reference, under the
additive rule, and the code has them.

A program that shows Break's catalogue (a website's page of every change, for one) reads
`poisson_break.changes.CATALOG` and `poisson-break catalog --labels --json`. The reference's
section "What another tool may read" lists what it may rely on, and this file holds the page and
the code to each other:

- each entry of `CATALOG` has `surface`, `name`, `description`, `real_runs` and `needs_adapter`;
- `poisson_break.catalog-result/1` has `changes`, each with `surface`, `name` and `labels`, and
  each label with `scheme`, `id`, `title` and `source`;
- the page says these are only added to within a schema number.
"""

from __future__ import annotations

import importlib
import json
import re
from pathlib import Path

from tests.conftest import REPO, run_command

PAGE = REPO / "docs" / "reference.md"
SECTION = "What another tool may read"
LEAD = "The catalogue."

ENTRY = ["surface", "name", "description", "real_runs", "needs_adapter"]
CHANGE = ["surface", "name", "labels"]
LABEL = ["scheme", "id", "title", "source"]


def _part() -> str:
    text = PAGE.read_text(encoding="utf-8")
    section = re.search(rf"^## {re.escape(SECTION)}\n(.*?)(?=^## )", text, re.MULTILINE | re.DOTALL)
    assert section is not None, f"the reference has no section {SECTION!r}"
    found = re.search(rf"\*\*{re.escape(LEAD)}\*\*(.*?)(?=\n\*\*|\Z)", section.group(1), re.DOTALL)
    assert found is not None, f"the section has no part {LEAD!r}"
    return re.sub(r"\s+", " ", found.group(1))


def _listed(after: str) -> list[str]:
    """The backticked names of the sentence that starts with ``after``."""
    found = re.search(rf"{re.escape(after)}(.*?)\.(?: |$)", _part())
    assert found is not None, (after, _part())
    return re.findall(r"`([a-z_]+)`", found.group(1))


def test_the_page_lists_the_catalog_entry_s_fields() -> None:
    assert _listed("Each entry of `poisson_break.changes.CATALOG` has") == ENTRY


def test_the_page_lists_the_catalog_document_s_keys() -> None:
    part = _part()
    assert "`poisson_break.catalog-result/1`" in part, part
    assert _listed("Each of its `changes` has") == CHANGE
    assert _listed("Each of a change's `labels` has") == LABEL


def test_the_page_states_the_additive_rule_for_both() -> None:
    assert "no field or key listed here is renamed or removed, and others are only added" in _part()


def test_every_catalog_entry_has_the_listed_fields() -> None:
    catalog = importlib.import_module("poisson_break.changes").CATALOG
    entries = list(catalog)
    assert len(entries) >= 24
    for entry in entries:
        for field in ENTRY:
            assert hasattr(entry, field), (entry, field)
        assert entry.surface in ("tool", "input", "user", "model", "env")
        assert isinstance(entry.name, str) and isinstance(entry.description, str)
        assert entry.real_runs in (True, False, None) and isinstance(entry.needs_adapter, bool)


def test_the_catalog_document_has_the_listed_keys(tmp_path: Path) -> None:
    ran = run_command(["catalog", "--labels", "--json"], cwd=tmp_path)
    assert ran.exit == 0, ran.stderr
    document = json.loads(ran.stdout)
    assert document["schema"] == "poisson_break.catalog-result/1"
    assert document["changes"], document
    labelled = 0
    for change in document["changes"]:
        assert set(CHANGE) <= set(change), change
        assert isinstance(change["labels"], list)
        for label in change["labels"]:
            assert set(LABEL) <= set(label), label
            labelled += 1
    assert labelled >= 1
