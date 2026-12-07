"""The finding reader passes over a key it does not know within `poisson_break.finding/1`, and forgives nothing else.

Invariants held here:
- BK18.36  A finding file of a confirmed hunt with a key added (a string, a number, a list, a table at the file's end,
           and all four at once) reads through `read_finding` and `read_findings`, is replayed by `replay` and taken by
           `recheck`, as the finding the same file gives without the key: the `Finding` objects are equal.
- BK18.37  Nothing else is forgiven: with a key added, another schema number, `condition` missing, `repeats` as text,
           the file `2.toml` holding `number = 1`, and a finding of another hunt are each `unknown finding`; so are
           the four damaged files the findings-list tests make, with a key added.
- BK18.38  The writer is as it was: `write_finding` of a finding read from a file with a key added writes a file equal,
           byte for byte, to the one written from the file without it, holding exactly the keys a finding file
           always holds; `chosen` and `read_finding` give the same number, hunt, cases and `judged_by` for it.
- BK18.39  `docs/findings.md`, under "The file", says a reader passes over a key it does not know within
           `finding/1` and that Break before 0.3.0 does not; the changelog's next entry says the same; neither holds a
           word Break may not say.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

from tests.confirm_support import PLANTED, confirm_module, open_scenario, ready, refused, stand_in
from tests.conftest import REPO
from tests.reapply_support import reapply
from tests.test_release_words import hits

ADDED = {
    "text": 'later_note = "a key a later Break adds"',
    "number": "later_count = 3",
    "list": 'later_list = ["a", "b"]',
    "table": '[later_table]\nwhat = "a table"',
}

# The keys a finding file always holds, and those it leaves out when they are none.
ALWAYS = {"schema", "number", "hunt", "condition", "cases", "repeats", "stage", "arm", "control_arm", "q", "judged_by",
          "flagged", "reference", "replay", "trace", "kinds", "signals", "left_out"}
MAY_LEAVE_OUT = {"rate", "control_rate", "difference", "lo", "hi", "p", "adjusted_p"}


def with_added(text: str, *names: str) -> str:
    """The file's text with each named key added: a plain key above the tables, a table at the file's end."""
    plain = [ADDED[n] for n in names if not ADDED[n].startswith("[")]
    tables = [ADDED[n] for n in names if ADDED[n].startswith("[")]
    if plain:
        text = text.replace("\n[kinds]", "\n" + "\n".join(plain) + "\n\n[kinds]", 1)
    for table in tables:
        text = text.rstrip("\n") + "\n\n" + table + "\n"
    return text


CASES = [("text",), ("number",), ("list",), ("table",), ("text", "number", "list", "table")]
IDS = ["a text", "a number", "a list", "a table", "all four"]


@pytest.fixture
def trace(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    return stand_in(monkeypatch, tmp_path)


def _confirmed(folder: Path) -> tuple[Any, Any, Path]:
    h = ready(folder / "hunts", PLANTED)
    (finding,) = confirm_module().confirm(h).findings
    return h, finding, Path(h.folder) / "findings" / "1.toml"


# ---------------------------------------------------------------------------
# BK18.36
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("names", CASES, ids=IDS)
def test_bk18_36_a_key_added_is_passed_over_by_every_reader(tmp_path: Path, trace: Path, names: tuple[str, ...]) -> None:
    h, finding, path = _confirmed(tmp_path)
    clean = path.read_text(encoding="utf-8")
    replayed_clean = confirm_module().replay(h, 1)
    path.write_text(with_added(clean, *names), encoding="utf-8")
    assert tomllib.loads(path.read_text(encoding="utf-8")).keys() > tomllib.loads(clean).keys()
    assert confirm_module().read_finding(h, 1) == finding
    assert confirm_module().read_findings(h) == (finding,)
    assert confirm_module().replay(h, 1) == replayed_clean


def test_bk18_36_recheck_takes_a_finding_with_a_key_added(tmp_path: Path, trace: Path) -> None:
    _confirmed(tmp_path / "clean")
    expected = confirm_module().recheck(open_scenario(tmp_path / "clean" / "hunts", PLANTED, existing=True))
    _, _, path = _confirmed(tmp_path / "added")
    path.write_text(with_added(path.read_text(encoding="utf-8"), *ADDED), encoding="utf-8")
    got = confirm_module().recheck(open_scenario(tmp_path / "added" / "hunts", PLANTED, existing=True))
    assert [r.finding for r in got] == [1]
    kept = ("finding", "condition", "phrase", "before", "now", "rate_before", "rate_now", "difference", "p",
            "adjusted_p")
    assert [{k: getattr(r, k) for k in kept} for r in got] == [{k: getattr(r, k) for k in kept} for r in expected]


# ---------------------------------------------------------------------------
# BK18.37
# ---------------------------------------------------------------------------

STILL_REFUSED = {
    "another schema": lambda t: t.replace("poisson_break.finding/1", "poisson_break.finding/2"),
    "condition missing": lambda t: "\n".join(line for line in t.splitlines() if not line.startswith("condition = "))
    + "\n",
    "repeats as text": lambda t: re.sub(r"(?m)^repeats = \d+$", 'repeats = "five"', t),
    "another hunt": lambda t: t.replace('hunt = "planted"', 'hunt = "someone-else"').replace("planted-",
                                                                                              "someone-else-"),
    "not toml": lambda t: "this is = = not toml\n" + t,
}


@pytest.mark.parametrize("how", sorted(STILL_REFUSED))
def test_bk18_37_with_a_key_added_nothing_else_is_forgiven(tmp_path: Path, trace: Path, how: str) -> None:
    h, _, path = _confirmed(tmp_path)
    path.write_text(STILL_REFUSED[how](with_added(path.read_text(encoding="utf-8"), *ADDED)), encoding="utf-8")
    assert refused(confirm_module().read_finding, h, 1).reason == "unknown finding"
    assert refused(confirm_module().read_findings, h).reason == "unknown finding"


def test_bk18_37_a_file_holding_another_number_is_still_refused(tmp_path: Path, trace: Path) -> None:
    h, _, path = _confirmed(tmp_path)
    (path.parent / "2.toml").write_text(with_added(path.read_text(encoding="utf-8"), *ADDED), encoding="utf-8")
    assert refused(confirm_module().read_finding, h, 2).reason == "unknown finding"
    assert refused(confirm_module().read_findings, h).reason == "unknown finding"


# ---------------------------------------------------------------------------
# BK18.38
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("names", CASES, ids=IDS)
def test_bk18_38_the_writer_writes_no_key_it_did_not_know(tmp_path: Path, trace: Path, names: tuple[str, ...]) -> None:
    h, _, path = _confirmed(tmp_path)
    clean = path.read_bytes()
    path.write_text(with_added(clean.decode(), *names), encoding="utf-8")
    read = confirm_module().read_finding(h, 1)
    path.unlink()
    confirm_module().write_finding(h, read)
    assert path.read_bytes() == clean
    keys = set(tomllib.loads(clean.decode()))
    assert ALWAYS <= keys <= ALWAYS | MAY_LEAVE_OUT


def test_bk18_38_chosen_and_read_finding_agree_on_a_file_with_a_key_added(tmp_path: Path, trace: Path) -> None:
    h, _, path = _confirmed(tmp_path)
    path.write_text(with_added(path.read_text(encoding="utf-8"), *ADDED), encoding="utf-8")
    read = confirm_module().read_finding(h, 1)
    got = reapply().chosen(path)
    assert (got.finding, got.hunt, got.cases, got.judged_by) == (read.number, read.hunt, tuple(read.cases),
                                                                read.judged_by)


# ---------------------------------------------------------------------------
# BK18.39
# ---------------------------------------------------------------------------


def _section(text: str, heading: str) -> str:
    lines = text.split("\n")
    for place, line in enumerate(lines):
        mark = re.match(r"(#+) ", line)
        if mark and line[len(mark.group(1)) + 1:].startswith(heading):
            level = len(mark.group(1))
            out = []
            for later in lines[place + 1:]:
                other = re.match(r"(#+) ", later)
                if other and len(other.group(1)) <= level:
                    break
                out.append(later)
            return "\n".join(out)
    raise AssertionError(f"no section {heading!r}")


def _says_it(text: str) -> bool:
    flat = re.sub(r"\s+", " ", text.replace("`", ""))
    sentences = re.split(r"(?<=[.;])\s", flat)
    return any("finding/1" in s and "key" in s and "not know" in s for s in sentences) and any(
        "0.3.0" in s and ("key" in s or "refuse" in s or "does not" in s) for s in sentences)


def test_bk18_39_the_findings_page_says_a_reader_passes_over_a_key_it_does_not_know() -> None:
    part = _section((REPO / "docs" / "findings.md").read_text(encoding="utf-8"), "The file")
    assert _says_it(part)
    assert hits(part) == []


def test_bk18_39_the_changelog_s_next_entry_says_the_same() -> None:
    """Reads 0.3.0's section wherever it stands: the release that made the reader pass over unknown keys, so later
    sections above it leave the test's meaning unchanged."""
    text = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    mine = [s for s in re.split(r"(?m)^## ", text)[1:] if re.match(r"0\.3\.0\b", s)]
    assert len(mine) == 1, "the changelog has no section for 0.3.0"
    entry = mine[0]
    assert _says_it(entry)
    assert hits(entry) == []
