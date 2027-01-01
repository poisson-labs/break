"""A hunt or a rate that is refused for the name of a tool leaves what its folder says of it, byte for byte.

A tool named `orders:lookup` can have no fault put on it, and `hunt` and `rate` refuse the settings that name one before
they open anything. That is no end of the command: a hunt that had ended still reads as ended, one that was cut still
reads as cut, and a new one is not begun. With the name put right, the one that was cut goes on, and ends.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.commands_support import refused_once
from tests.ended_support import BETWEEN, COMMAND, HUNT, RATE, Desk, Starts, answer, at, start

__all__ = ["start"]

GOOD, BAD = '"check_policy" = "read"', '"check_policy" = "read"\n"orders:lookup" = "read"'
GO_ON = {"hunt": f"hunt --hunt {HUNT}", "rate": f"rate --hunt {RATE}"}
WORDS = [("hunt", GO_ON["hunt"]), ("hunt", "hunt"), ("rate", GO_ON["rate"]), ("rate", "rate")]


def _refused(made: Desk, words: str) -> None:
    """The command refused for the name, and as a dry run too, with every file as it was and no run made."""
    before, runs = made.files(), made.runs
    for more in ("--yes", "--dry-run"):
        line = refused_once(made.did(*words.split(), more), 1)
        assert '"orders:lookup"' in line and "a tool's name is" in line
    assert made.files() == before and made.runs == runs


@pytest.mark.parametrize(("command", "words"), WORDS, ids=[words for _, words in WORDS])
def test_one_that_was_cut_still_reads_as_cut(command: str, words: str, start: Starts, tmp_path: Path) -> None:
    made = start(COMMAND[command].start, tmp_path / "desk")
    made.cut(*COMMAND[command].words.split(), at=at(start.writes(command), BETWEEN))
    made.settings(GOOD, BAD)
    _refused(made, words)
    assert answer(made.folder) == ("cut", [command])
    made.settings(BAD, GOOD)
    made.run(*COMMAND[command].again.split())
    assert answer(made.folder) == ("ended", {command: "done"})


@pytest.mark.parametrize("words", [GO_ON["hunt"], "hunt"])
def test_a_hunt_that_had_ended_still_reads_as_ended(words: str, start: Starts, tmp_path: Path) -> None:
    made = start("rechecked", tmp_path / "desk")
    made.settings(GOOD, BAD)
    _refused(made, words)
    assert answer(made.folder) == ("ended", {"hunt": "done", "confirm": "done", "recheck": "done"})


def test_a_rate_that_had_ended_still_reads_as_ended(start: Starts, tmp_path: Path) -> None:
    made = start("rated", tmp_path / "desk")
    made.settings(GOOD, BAD)
    _refused(made, "rate --again")
    assert answer(made.folder) == ("ended", {"rate": "done"})


def test_a_confirm_that_was_cut_is_not_hidden_by_it(start: Starts, tmp_path: Path) -> None:
    """A confirm puts on only the faults its hunt chose, so it is not refused, and goes on to its end."""
    made = start("hunted", tmp_path / "desk")
    made.cut("confirm", "--yes", at=at(start.writes("confirm"), BETWEEN))
    made.settings(GOOD, BAD)
    _refused(made, GO_ON["hunt"])
    assert answer(made.folder) == ("cut", ["confirm"])
    made.run("confirm", "--yes")
    assert answer(made.folder) == ("ended", {"hunt": "done", "confirm": "done"})
