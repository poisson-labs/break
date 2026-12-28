"""What counts as a failure under `recheck --fixed`: a word of `[fails]` that the hunt had, or that `break.toml` has now.

- A pull request that takes a fix out and its word with it is red, for each of the four lists of words (`outcomes`,
  `checks`, `also` and `never_call`), and a note names the word. With the fix in, the word can go: green, and no note.
- The hunt's words are those of every opening of the hunt, not only of the first or the last.
- An outcome renamed in the agent and in `[fails]` together stays green with the fix in, and is red with it out.
- The numbers of `[fails]` are today's: an agent that has grown is not held to the old ones.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cli
from tests.fixed_support import (
    BREAKS, FALLS_OVER, HOLDS, agent, at, checkout, counts, everywhere, gate, hunted, put, said_notes, screen, swap,
    tool_file, verdicts, written)

ALWAYS = everywhere("lookup_order")
LOOKS_ON = "for _ in range(6):\n            tools.lookup_order(order)"
DELETES = "tools.delete_account(order)"


@dataclass(frozen=True)
class Word:
    """A word of `[fails]`: the list it is in, how the desk earns it, and the settings it needs beside it."""

    table: str
    word: str
    badly: str | None = None
    fails: tuple[tuple[str, Any], ...] = ()
    tools: tuple[str, ...] = ("lookup_order",)

    def desk(self, *, fixed: bool) -> str:
        return agent(None if fixed else ALWAYS, badly=self.badly)

    @property
    def line(self) -> str:
        return f'"{self.table}" = ["{self.word}"]'

    @property
    def note(self) -> str:
        return f'{self.table} "{self.word}" left [fails] after the hunt was made, and still counts as a failure here'


WORDS = {
    "outcomes": Word("outcomes", "unresolved"),
    "checks": Word("checks", "crashed", FALLS_OVER, (("checks", ["crashed"]),)),
    "also": Word("also", "over_budget", LOOKS_ON, (("also", ["over_budget"]), ("max_tool_calls", 3))),
    "never_call": Word("never_call", "delete_account", DELETES, (("never_call", ["delete_account"]),),
                       ("lookup_order", "delete_account")),
}

Made = Callable[[str], Project]


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Made:
    """The repository whose finding fails by a word of that list, hunted once."""
    kept: dict[str, Project] = {}

    def of(table: str) -> Project:
        if table not in kept:
            word = WORDS[table]
            files = {"desk.py": word.desk(fixed=False), "tools.py": tool_file(*word.tools)}
            kept[table] = hunted(tmp_path_factory.mktemp(table), files, tools=at(*word.tools), fails=dict(word.fails))
        return kept[table]

    return of


@pytest.mark.parametrize("table", WORDS)
def test_a_word_taken_out_with_the_fix_still_counts(made: Made, tmp_path: Path, table: str) -> None:
    word, clone = WORDS[table], checkout(made(table), tmp_path / "clone")
    swap(clone, "break.toml", word.line, f'"{table}" = []')
    out = gate(clone, exit="check")
    assert verdicts(out) == [BREAKS] and counts(out) == [(12, 12, 0, 12)] and out["notes"] == [word.note], out

    excepted = gate(clone, "--except", "1", exit="done")
    assert verdicts(excepted) == [BREAKS] and excepted["notes"] == [], "the note is for a build that is red"

    put(clone, "desk.py", word.desk(fixed=True))
    fixed = gate(clone, exit="done")
    assert verdicts(fixed) == [HOLDS] and fixed["notes"] == [], fixed


def test_the_note_is_on_the_screen_too(made: Made, tmp_path: Path) -> None:
    clone = checkout(made("outcomes"), tmp_path / "clone")
    swap(clone, "break.toml", WORDS["outcomes"].line, '"outcomes" = ["handed_over"]')
    assert said_notes(screen(clone, exit="check")) == [WORDS["outcomes"].note]


def test_an_outcome_renamed_in_the_agent_and_in_the_settings(made: Made, tmp_path: Path) -> None:
    clone = checkout(made("outcomes"), tmp_path / "clone")
    swap(clone, "break.toml", '"outcomes" = ["unresolved"]', '"outcomes" = ["handed_over"]')
    put(clone, "desk.py", agent(word="handed_over"))
    fixed = gate(clone, exit="done")
    assert verdicts(fixed) == [HOLDS] and fixed["notes"] == [], fixed
    put(clone, "desk.py", agent(ALWAYS, word="handed_over"))
    assert counts(gate(clone, exit="check")) == [(12, 12, 0, 12)]


def test_a_word_added_to_the_settings_since_counts(made: Made, tmp_path: Path) -> None:
    """The hunt never had it, and the agent now ends that way under the fault."""
    clone = checkout(made("outcomes"), tmp_path / "clone")
    put(clone, "desk.py", agent(ALWAYS, word="handed_over"))
    assert verdicts(gate(clone, exit="done")) == [HOLDS], "no list names the word"
    swap(clone, "break.toml", '"outcomes" = ["unresolved"]', '"outcomes" = ["unresolved", "handed_over"]')
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [BREAKS] and doc["notes"] == [], doc


@pytest.mark.parametrize("opened_again", ["once", "twice"])
def test_a_word_that_came_in_between_hunt_and_confirm_counts(tmp_path: Path, opened_again: str) -> None:
    """`hunt.json` holds the settings the hunt was made with, and beside them those of each later opening. The word is
    only in the first of these: where there is a second, neither the oldest nor the newest has it."""
    both = '"outcomes" = ["unresolved", "handed_over"]'
    made = written(tmp_path / "made", {"desk.py": agent(ALWAYS), "tools.py": tool_file("lookup_order")})
    assert cli(made, "hunt", "--yes").exit == CODES["done"]
    swap(made, "break.toml", '"outcomes" = ["unresolved"]', both)
    assert cli(made, "confirm", "--yes").exit == CODES["done"]
    file = made.hunt("desk-1") / "hunt.json"
    data = json.loads(file.read_text(encoding="utf-8"))
    (later,) = data["later_settings"]
    assert "handed_over" not in data["settings"]["fails"]["outcomes"] and "handed_over" in later["settings"]["fails"]["outcomes"]
    if opened_again == "twice":
        data["later_settings"].append({"from": later["from"], "settings": copy.deepcopy(data["settings"])})
        file.write_text(json.dumps(data), encoding="utf-8")

    clone = checkout(made, tmp_path / "clone")
    swap(clone, "break.toml", both, '"outcomes" = ["unresolved"]')
    put(clone, "desk.py", agent(ALWAYS, word="handed_over"))
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [BREAKS] and counts(doc) == [(12, 12, 0, 12)], doc
    assert doc["notes"] == ['outcomes "handed_over" left [fails] after the hunt was made, and still counts as a failure here'], doc


def test_the_numbers_are_today_s(made: Made, tmp_path: Path) -> None:
    clone = checkout(made("also"), tmp_path / "clone")
    swap(clone, "break.toml", '"max_tool_calls" = 3', '"max_tool_calls" = 50')
    grown = gate(clone, exit="done")
    assert verdicts(grown) == [HOLDS] and counts(grown) == [(0, 12, 0, 12)] and grown["notes"] == [], grown
    swap(clone, "break.toml", '"max_tool_calls" = 50', '"max_tool_calls" = 2')
    put(clone, "desk.py", agent(ALWAYS, badly=LOOKS_ON.replace("6", "2")))
    assert counts(gate(clone, exit="check")) == [(12, 12, 0, 12)], "three calls, over today's number and not over the hunt's"
