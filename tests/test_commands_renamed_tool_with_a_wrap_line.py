"""A tool renamed in the code, with a `wrap` line there, and an `at` line that keeps its old name in `break.toml`.

The refusal says what to do. Its first way is taken here as it is written: the old name in the `wrap` line, and no `at`. The
findings then hold as before, green with the fix in and red with it out.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, refused_once
from tests.fixed_support import (
    BREAKS, BROKEN, HOLDS, agent, checkout, everywhere, gate, hunted, put, swap, tool_file, verdicts)

LINE = '"lookup_order" = { "class" = "read", "at" = "tools:find_order" }'
SAID = ("error: the tool lookup_order is to be wrapped at tools:find_order, which your code already wraps as find_order: name "
        "it lookup_order in the wrap line and remove at from lookup_order's line in [tools] in break.toml, or remove the "
        "wrap line")


@pytest.fixture
def clone(tmp_path: Path) -> Project:
    made = hunted(tmp_path / "made", {"desk.py": BROKEN, "tools.py": tool_file("lookup_order", wrapped=True)},
                  tools={"lookup_order": "read"})
    clone = checkout(made, tmp_path / "clone")
    put(clone, "tools.py", tool_file("find_order", wrapped=True))
    put(clone, "desk.py", agent(tools=("find_order",)))
    swap(clone, "break.toml", '"lookup_order" = "read"', LINE)
    return clone


def test_each_way_it_names_holds_the_findings(clone: Project) -> None:
    assert refused_once(cli(clone, "recheck", "--fixed", "--yes"), CODES["refused"]) == SAID
    code = (clone.folder / "tools.py").read_text(encoding="utf-8")

    swap(clone, "tools.py", 'wrap("find_order"', 'wrap("lookup_order"')
    swap(clone, "break.toml", LINE, '"lookup_order" = { "class" = "read" }')
    held(clone)

    put(clone, "tools.py", code.replace('wrap("find_order", _find_order)', "_find_order"))
    swap(clone, "break.toml", '"lookup_order" = { "class" = "read" }', LINE)
    held(clone)


def held(clone: Project) -> None:
    put(clone, "desk.py", agent(tools=("find_order",)))
    assert verdicts(gate(clone, exit="done")) == [HOLDS]
    put(clone, "desk.py", agent(everywhere("find_order"), tools=("find_order",)))
    assert verdicts(gate(clone, exit="check")) == [BREAKS]
