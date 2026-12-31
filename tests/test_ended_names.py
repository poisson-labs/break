"""The names Break gives its arms, and those next to them that it does not give.

It counts from 1 and writes no leading nought, and the first confirm stage has no number in its arms' names. So an arm
under `confirm-0` or `confirm-1-1` is a program's own, and no command answers for it, whole or not.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from poisson_break.hunt import COMMANDS
from tests.ended_support import HUNT, Starts, answer, held, start
from tests.test_ended_whose import SIZE, program

__all__ = ["start"]

GIVEN = {
    "confirm": ["confirm-control", "confirm-1", "confirm-10", "confirm-2-control", "confirm-2-1", "confirm-9-20",
                "confirm-10-control", "confirm-12-3", "reference-1", "reference-10"],
    "recheck": ["recheck-1-1", "recheck-1-1-old", "recheck-10-20", "recheck-10-20-old"],
}
NOT_GIVEN = {
    "confirm": ["confirm-0", "confirm-01", "confirm-1-1", "confirm-1-control", "confirm-0-1", "confirm-02-1", "confirm-2-0",
                "reference-0", "reference-01"],
    "recheck": ["recheck-0-1", "recheck-1-0", "recheck-01-1", "recheck-1-01", "recheck-1-0-old"],
}


@pytest.mark.parametrize("command", GIVEN)
def test_the_names_are_those_break_gives(command: str) -> None:
    assert [arm for arm in GIVEN[command] if not COMMANDS[command].fullmatch(arm)] == []
    assert [arm for arm in (*NOT_GIVEN[command], "confirm-\u0661") if COMMANDS[command].fullmatch(arm)] == []


@pytest.mark.parametrize("arm", ["confirm-0", "confirm-01", "confirm-1-1", "reference-0", "recheck-1-0"])
def test_a_whole_arm_of_a_name_next_to_break_s_is_no_command_s(arm: str, start: Starts, tmp_path: Path) -> None:
    on, command = ("confirmed", "recheck") if arm.startswith("recheck") else ("hunted", "confirm")
    made, run = start(on, tmp_path / "desk"), f"{HUNT}-{arm}"
    program(made, arm, cut=False)
    assert held(made.folder)[run] == SIZE
    for _ in range(2):
        made.run(command, "--yes")
        assert answer(made.folder) == ("not recorded", [run])
