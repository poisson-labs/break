"""A note of `recheck --fixed` is one line in the document's `notes`, as it is on stderr, where the finding's condition holds
a line break and a tab. The condition in the document's other keys keeps the value as it is.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.commands_support import Project
from tests.fixed_support import agent, checkout, finding, gate, hunted, put, swap, tool_file

TONE = "short\nand\tplain"
SHOWN = "env:tone=short and\\tplain"
FAULT = "tool:lookup_order#1=error"


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """One finding, of a desk that gives up whenever a tone is set."""
    weak = agent().replace("if ended_badly(order, hit):", 'if cfg.get("tone"):')
    assert weak != agent()
    return hunted(tmp_path_factory.mktemp("made"), {"desk.py": weak, "tools.py": tool_file("lookup_order")},
                  vary={"tools": []}, env={"tone": [TONE]})


def test_a_note_is_one_line_in_the_document_too(made: Project, tmp_path: Path) -> None:
    clone = checkout(made, tmp_path / "clone")
    put(clone, "desk.py", agent())
    doc = gate(clone, "--except", "1", exit="done")  # which holds the document's notes to those on stderr
    assert doc["notes"] == [f"finding 1 ({SHOWN}) no longer breaks the agent: take 1 off --except"], doc
    assert finding(doc, 1)["condition"] == f"env:tone={TONE}", doc


def test_so_is_the_note_on_a_change_that_landed_in_no_run(made: Project, tmp_path: Path) -> None:
    """The finding is of a second change too, on a call the desk no longer makes."""
    clone = checkout(made, tmp_path / "clone")
    swap(clone, "break-runs/desk-1/findings/1.toml", 'condition = "env:tone=', f'condition = "{FAULT} + env:tone=')
    put(clone, "desk.py", agent(tools=()))
    (note,) = gate(clone, exit="done")["notes"]
    assert "\n" not in note and SHOWN in note and FAULT in note and ": the fault landed in no run, " in note, note
