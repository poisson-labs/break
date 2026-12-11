"""The commit in `hunt.json` is part of what Break promises, and the reference says it.

Another tool reading a hunt (the pinned test built from a finding, for one) needs the commit the hunt ran on. The
reference's section "What another tool may read" names it, and this file holds the page to the code and the code to
the page; it also holds the reference's account of the hunt's folder and the changelog's entry.

Invariants held here:
- BK19.20  The page to the code: the part "The commit in `hunt.json`." of "What another tool may read" names
           `commit`, `sha`, `clean`, `why_not`, `later_commits` and `at`; the quoted words it lists are exactly
           `poisson_break.hunt.COMMIT_WHY_NOT`, in order, and that tuple is the four words; it says the list is closed,
           that a hunt without the key was made before 0.3.4, and that the schema is `poisson_break.hunt/1`. The code
           to the page: the `commit` written in a repository, in a folder in none, before a first commit, with no git
           and under a git whose status fails, that answers no commit id or that sleeps past the limit holds exactly
           the page's three keys and, where `why_not` is not null, one of the page's words; a `later_commits` entry
           holds exactly the page's four keys.
- BK19.21  "A hunt's runs, stored on Prove" holds the part "The commit a hunt ran on." and its line for `hunt.json`
           names the commit; the changelog's section for 0.3.4 stands above 0.3.3's, is the first while it is undated,
           and names `commit`, `later_commits` and `poisson_break.hunt/1`; none of the added text holds a word the
           repository's text may not say; the release tests' changelog test passes as it is.
"""

from __future__ import annotations

import importlib
import inspect
import re
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import REPO
from tests.hunt_commit_support import (
    COMMIT_KEYS,
    LATER_KEYS,
    WHY_NOT,
    Shim,
    commit_of,
    control,
    desk_plain,
    desk_repo,
    hunt_file,
    make,
    no_git_path,
    reopen,
    run_some,
    shut_out,
)
from tests.hunt_support import hunt
from tests.test_release_words import hits

PAGE = REPO / "docs" / "reference.md"
CHANGELOG = REPO / "CHANGELOG.md"
READ_BY_OTHERS = "What another tool may read"
STORED = "A hunt's runs, stored on Prove"
PROMISE = "The commit in `hunt.json`."
ACCOUNT = "The commit a hunt ran on."


@pytest.fixture(autouse=True)
def _quiet_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    shut_out(monkeypatch, tmp_path)


def _section(text: str, heading: str) -> str:
    found = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    assert found is not None, f"the reference has no section {heading!r}"
    return found.group(1)


def _part(heading: str, lead: str) -> str:
    """The paragraph of the section that opens with the bold lead, up to the next bold lead, on one line."""
    section = _section(PAGE.read_text(encoding="utf-8"), heading)
    found = re.search(rf"\*\*{re.escape(lead)}\*\*(.*?)(?=\n\*\*|\n```|\Z)", section, re.DOTALL)
    assert found is not None, f"the section {heading!r} has no part {lead!r}"
    return re.sub(r"\s+", " ", found.group(1))


def _quoted(part: str) -> list[str]:
    """The words the part puts in double quotes, in order."""
    return re.findall(r'"([^"]+)"', part)


def _named(part: str) -> set[str]:
    """Every name the part puts in backticks."""
    return set(re.findall(r"`([^`]+)`", part))


# ---------------------------------------------------------------------------
# BK19.20: the page to the code
# ---------------------------------------------------------------------------


def test_bk19_20_the_module_holds_the_four_words_in_order() -> None:
    words = hunt().COMMIT_WHY_NOT
    assert isinstance(words, tuple)
    assert words == WHY_NOT


def test_bk19_20_the_page_names_the_keys() -> None:
    part = _part(READ_BY_OTHERS, PROMISE)
    assert {"commit", "sha", "clean", "why_not", "later_commits", "at"} <= _named(part), part


def test_bk19_20_the_page_s_words_are_the_module_s_in_order_and_the_list_is_closed() -> None:
    part = _part(READ_BY_OTHERS, PROMISE)
    assert _quoted(part) == list(hunt().COMMIT_WHY_NOT), part
    assert "closed" in part, part


def test_bk19_20_the_page_says_a_hunt_without_the_key_came_before_0_3_4_and_the_schema() -> None:
    part = _part(READ_BY_OTHERS, PROMISE)
    assert re.search(r"before (?:Break )?0\.3\.4", part), part
    assert "`poisson_break.hunt/1`" in part, part


# ---------------------------------------------------------------------------
# BK19.20: the code to the page
# ---------------------------------------------------------------------------


def _page_keys() -> tuple[set[str], list[str]]:
    part = _part(READ_BY_OTHERS, PROMISE)
    return _named(part), _quoted(part)


def _held_to_the_page(commit: Any) -> None:
    named, words = _page_keys()
    assert isinstance(commit, dict) and set(commit) == COMMIT_KEYS, commit
    assert COMMIT_KEYS <= named
    if commit["why_not"] is not None:
        assert commit["why_not"] in words, (commit, words)


def _in_a_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    _, proj = desk_repo(tmp_path)
    make(proj)
    return commit_of(proj)


def _in_no_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    proj = desk_plain(tmp_path)
    make(proj)
    return commit_of(proj)


def _before_a_first_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    _, proj = desk_repo(tmp_path, commit=False)
    make(proj)
    return commit_of(proj)


def _with_no_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    _, proj = desk_repo(tmp_path)
    monkeypatch.setenv("PATH", no_git_path(tmp_path))
    make(proj)
    return commit_of(proj)


def _under_a_failing_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    _, proj = desk_repo(tmp_path)
    Shim(tmp_path / "shim", "status_fails").put_first(monkeypatch)
    make(proj)
    return commit_of(proj)


def _under_a_git_that_answers_no_id(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    _, proj = desk_repo(tmp_path)
    Shim(tmp_path / "shim", "no_id").put_first(monkeypatch)
    make(proj)
    return commit_of(proj)


def _under_a_git_that_sleeps(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    _, proj = desk_repo(tmp_path)
    monkeypatch.setattr(hunt(), "_GIT_SECONDS", 1)
    Shim(tmp_path / "shim", "sleep").put_first(monkeypatch)
    make(proj)
    return commit_of(proj)


WRITTEN = {
    "in a repository": (_in_a_repository, None),
    "in no repository": (_in_no_repository, "not a git repository"),
    "before a first commit": (_before_a_first_commit, "no commit yet"),
    "with no git": (_with_no_git, "git not found"),
    "under a git whose status fails": (_under_a_failing_git, "git failed"),
    "under a git that answers no commit id": (_under_a_git_that_answers_no_id, "git failed"),
    "under a git that sleeps past the limit": (_under_a_git_that_sleeps, "git failed"),
}


@pytest.mark.parametrize("where", list(WRITTEN))
def test_bk19_20_each_commit_written_holds_the_page_s_keys_and_words(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: str) -> None:
    build, why_not = WRITTEN[where]
    commit = build(tmp_path, monkeypatch)
    _held_to_the_page(commit)
    assert commit["why_not"] == why_not, commit


def test_bk19_20_a_later_commits_entry_holds_the_page_s_four_keys(tmp_path: Path) -> None:
    repo, proj = desk_repo(tmp_path)
    control(proj, make(proj))
    repo.edit()
    run_some(proj, reopen(proj), "confirm-1")
    (entry,) = hunt_file(proj)["later_commits"]
    named, _ = _page_keys()
    assert set(entry) == LATER_KEYS and LATER_KEYS <= named, entry


# ---------------------------------------------------------------------------
# BK19.21
# ---------------------------------------------------------------------------


def test_bk19_21_the_hunt_s_folder_names_the_commit_and_has_its_part() -> None:
    section = _section(PAGE.read_text(encoding="utf-8"), STORED)
    (line,) = [line for line in section.splitlines() if line.strip().startswith("hunt.json ")]
    assert "the commit it ran on" in line, line
    part = _part(STORED, ACCOUNT)
    for name in ("commit", "sha", "clean", "why_not", "later_commits", "at", "poisson_break.hunt/1"):
        assert name in _named(part), (name, part)
    assert _quoted(part) == list(WHY_NOT), part
    for word in ("untracked", "ignored", "optional"):
        assert word in part.lower(), (word, part)


def _sections() -> list[tuple[str, str]]:
    text = CHANGELOG.read_text(encoding="utf-8")
    found = re.findall(r"^(## [^\n]*)\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return [(heading, body) for heading, body in found]


def test_bk19_21_the_changelog_s_entry_for_0_3_4_names_the_two_keys_and_the_schema() -> None:
    sections = _sections()
    headings = [heading for heading, _ in sections]
    (place,) = [n for n, heading in enumerate(headings) if re.match(r"## 0\.3\.4(?:\s|$)", heading)]
    assert re.match(r"## 0\.3\.3(?:\s|$)", headings[place + 1]), headings[:3]
    heading, body = sections[place]
    if not re.search(r"\d{4}-\d{2}-\d{2}", heading):
        assert place == 0, f"the undated 0.3.4 section is not the first: {headings[:3]}"
    for name in ("`commit`", "`later_commits`", "`poisson_break.hunt/1`"):
        assert name in body, (name, body)


def test_bk19_21_the_added_text_says_nothing_the_repository_s_text_may_not() -> None:
    (body,) = [body for heading, body in _sections() if re.match(r"## 0\.3\.4(?:\s|$)", heading)]
    for text in (body, _part(STORED, ACCOUNT), _part(READ_BY_OTHERS, PROMISE)):
        assert hits(text) == [], (hits(text), text)


def test_bk19_21_the_release_tests_changelog_test_passes_as_it_is() -> None:
    module = importlib.import_module("tests.test_release_wheel")
    found = [function for name, function in inspect.getmembers(module, inspect.isfunction)
             if name.startswith("test_the_changelog_s_first_dated_section_is_")]
    assert len(found) == 1, [name for name, _ in inspect.getmembers(module, inspect.isfunction)]
    (check,) = found
    assert not inspect.signature(check).parameters, "the changelog test now takes a fixture"
    check()
