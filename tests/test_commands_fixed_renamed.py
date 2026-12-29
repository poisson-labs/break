"""A pull request that renames a tool, in the code and in `break.toml`, and how its findings are kept.

`recheck --fixed` is red, since the finding names a tool `[tools]` has no line for, and a row under the table gives the way
out: keep the old name, and change where the tool is. Each way out it gives is taken here, and the findings hold by it: the
build is green with the fix in, and red with it out. The row is said once for a tool, and only where it is true: for a tool
with no line of its own that this hunt reached, and for a finding that is held.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli
from tests.conftest import REPO
from tests.fixed_support import (
    BREAKS, BROKEN, HOLDS, UNCHECKED, agent, checkout, everywhere, finding, gate, hunted, put, result_block, screen, swap,
    tool_file, verdicts)
from tests.look_support import Ran

LINE = '"lookup_order" = { "class" = "read", "at" = "tools:lookup_order" }'
AT = "renamed? if lookup_order only has a new name in your code, keep the name lookup_order in [tools] and change its at"
WRAP = ("renamed? if lookup_order only has a new name in your code, keep the name lookup_order in [tools] and in its wrap "
        "line")
WHY = 'names "lookup_order", which the settings do not class as read, write or off'
FIXED_THERE = agent(tools=("find_order",))
BROKEN_THERE = agent(everywhere("find_order"), tools=("find_order",))


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """Two findings on one tool that `break.toml` finds by `at`."""
    return hunted(tmp_path_factory.mktemp("two"), findings=2, vary={"tools": ["error", "timeout"]})


@pytest.fixture
def clone(two: Project, tmp_path: Path) -> Project:
    """The pull request: the function is `find_order` in the code, and so is its line in the settings."""
    clone = checkout(two, tmp_path / "clone")
    put(clone, "tools.py", tool_file("find_order"))
    put(clone, "desk.py", FIXED_THERE)
    swap(clone, "break.toml", LINE, '"find_order" = { "class" = "read", "at" = "tools:find_order" }')
    return clone


def rows(ran: Ran) -> list[str]:
    """The lines of the result, each with one space where a column is made up."""
    return [" ".join(line.split()) for line in result_block(ran)]


def renamed(proj: Project, *words: str, exit: str = "check") -> list[str]:
    return [row for row in rows(screen(proj, *words, exit=exit)) if row.startswith("renamed?")]


def test_the_way_out_is_said_once_and_holds_the_findings(clone: Project) -> None:
    assert renamed(clone) == [AT], "one tool, two findings, one row"
    assert rows(screen(clone, exit="check"))[-1] == AT, "the last thing the refusal says"
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [UNCHECKED] * 2 and all(one["why"].endswith(WHY) for one in doc["findings"]), doc

    swap(clone, "break.toml", '"find_order" = {', '"lookup_order" = {')
    assert verdicts(gate(clone, exit="done")) == [HOLDS] * 2 and renamed(clone, exit="done") == []
    put(clone, "desk.py", BROKEN_THERE)
    assert verdicts(gate(clone, exit="check")) == [BREAKS] * 2 and renamed(clone) == []


def test_the_page_s_line_is_the_way_out(clone: Project) -> None:
    """With the page's own line for the example's tool, and the function where that line says it is."""
    line = 'lookup_order = { class = "read", at = "agent:find_order" }'
    page = " ".join((REPO / "docs" / "recheck.md").read_text(encoding="utf-8").split())
    assert f"`{line}`" in page and "right only where the tool still does the same job" in page
    put(clone, "agent.py", tool_file("find_order"))
    put(clone, "desk.py", FIXED_THERE.replace("import tools\n", "import agent as tools\n"))
    swap(clone, "break.toml", '"find_order" = { "class" = "read", "at" = "tools:find_order" }', line)
    assert verdicts(gate(clone, exit="done")) == [HOLDS] * 2


def test_a_tool_with_a_wrap_line(tmp_path: Path) -> None:
    made = hunted(tmp_path / "made", {"desk.py": BROKEN, "tools.py": tool_file("lookup_order", wrapped=True)},
                  tools={"lookup_order": "read"})
    clone = checkout(made, tmp_path / "clone")
    put(clone, "tools.py", tool_file("find_order", wrapped=True))
    put(clone, "desk.py", FIXED_THERE)
    swap(clone, "break.toml", '"lookup_order" = "read"', '"find_order" = "read"')
    assert renamed(clone) == [WRAP]
    swap(clone, "break.toml", '"find_order" = "read"', '"lookup_order" = "read"')
    swap(clone, "tools.py", 'wrap("find_order"', 'wrap("lookup_order"')
    assert verdicts(gate(clone, exit="done")) == [HOLDS]
    put(clone, "desk.py", BROKEN_THERE)
    assert verdicts(gate(clone, exit="check")) == [BREAKS]


def test_it_is_not_said_where_it_may_not_be_true(clone: Project) -> None:
    assert renamed(clone, "--except", "1,2", exit="done") == [], "nobody is asked to keep an excepted one"
    assert renamed(clone, "--except", "1") == [AT], "and the other is"

    there = clone.hunt("desk-1") / "hunt.json"
    whole = there.read_text(encoding="utf-8")
    held = json.loads(whole)
    assert held.pop("reached")
    there.write_text(json.dumps(held), encoding="utf-8")
    assert renamed(clone) == [], "a hunt that does not say how it reached the tool"
    there.write_text(whole, encoding="utf-8")

    swap(clone, "break.toml", '"find_order" = { "class" = "read", "at" = "tools:find_order" }', f'{LINE}\n"find_order" = "off"')
    swap(clone, "break.toml", LINE, '"lookup_order" = "off"')
    assert "which is off" in finding(gate(clone, exit="check"), 1)["why"] and renamed(clone) == [], "it has its line, and is off"


def test_the_other_commands_say_what_they_said(two: Project, tmp_path: Path) -> None:
    clone = checkout(two, tmp_path / "clone")
    swap(clone, "break.toml", LINE, '"find_order" = "read"')
    ran = cli(clone, "replay", "1")
    assert ran.exit == CODES["refused"] and WHY in ran.err and "renamed" not in ran.err + ran.out, ran
