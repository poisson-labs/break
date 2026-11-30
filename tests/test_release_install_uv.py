"""The uv install line, wherever a page a user reads says how Break installs.

Invariant held here (Break — Plan, release compatibility):
- BK17.14  uv installs Break with no flag. Break requires Prove and Trace as floors, and Trace 0.1.0
           is a final release, so `uv pip install poisson-break` installs Break as `pip install
           poisson-break` does. The README and the reference's "What it depends on" give that line, and
           no page a user reads shows `--prerelease=allow`, which uv needed only while Break pinned a
           pre-release of Trace.
"""

from __future__ import annotations

import re
from pathlib import Path

from tests.conftest import REPO

UV_LINE = "uv pip install poisson-break"


def _section(text: str, heading: str) -> str:
    """The text of the `## heading` section, up to the next `## `."""
    found = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert found, f"no ## {heading}"
    return found.group(1)


def _pages() -> list[Path]:
    return [REPO / "README.md", *sorted((REPO / "docs").rglob("*.md")), *sorted((REPO / "examples").rglob("*.md"))]


def _code(text: str) -> list[str]:
    """Each code span and each line of each fenced block, with its whitespace made single spaces."""
    spans = re.findall(r"`([^`\n]+)`", re.sub(r"```.*?```", "", text, flags=re.S))
    blocks = [line for block in re.findall(r"```[^\n]*\n(.*?)```", text, flags=re.S) for line in block.split("\n")]
    return [" ".join(s.split()) for s in (*spans, *blocks)]


def test_the_readme_gives_the_uv_line_with_no_flag() -> None:
    assert UV_LINE in _code((REPO / "README.md").read_text(encoding="utf-8"))


def test_the_reference_gives_the_uv_line_where_it_says_what_break_depends_on() -> None:
    depends = _section((REPO / "docs" / "reference.md").read_text(encoding="utf-8"), "What it depends on")
    assert UV_LINE in _code(depends), depends


def test_no_page_a_user_reads_shows_the_prerelease_flag() -> None:
    found = [f"{p.relative_to(REPO)}:{n}" for p in _pages()
             for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if "--prerelease" in line]
    assert found == [], found


def test_no_page_shows_uv_installing_break_with_a_flag() -> None:
    """Every uv line a page shows for Break is the plain one."""
    flagged = re.compile(r"^uv (?:pip install|add) (?:\S+ )*--\S+(?: \S+)* poisson-break\b|"
                         r"^uv (?:pip install|add) (?:\S+ )*poisson-break(?: \S+)* --\S+")
    found = [f"{p.relative_to(REPO)}:{c}" for p in _pages() for c in _code(p.read_text(encoding="utf-8"))
             if flagged.search(c)]
    assert found == [], found
