"""A search the command did not go through counts only where it is whole.

`hunt.json` says of a search no number of runs, since it grows as it goes. Its log does: it lists each run before it is
made. A hunt that holds a run under `shrink` has ended its search, so `hunt` taken up again passes it over; and one run
stored there by a program is enough for that, though the search was cut. So the log is held against the store: every run
it lists is there, or is one the settings no longer allow, and every run there is one it lists. Else no command answers
for the search, and the reader says `not recorded`.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.ended_support import COMMAND, FILE, HUNT, Desk, Starts, answer, held, said, start
from tests.test_ended_from_python import OPEN

__all__ = ["start"]

SEARCH, AGAIN = f"{HUNT}-search", ("hunt", "--hunt", HUNT, "--yes")
UNKNOWN = ("not recorded", [SEARCH])
#: A program that runs these cases of one condition in a stage of the search, and stops after the first it stores.
RUN = OPEN + """\
from types import SimpleNamespace
from poisson_break.records import Selection
def tell(done, total):
    raise KeyboardInterrupt
one = SimpleNamespace(condition="{condition}", cases={cases}, selection=Selection(strategy="mine", probability=1))
try:
    hunt.run_search(h, [one], stage="{stage}", on_progress=tell)
except KeyboardInterrupt:
    pass
"""


def program(made: Desk, stage: str, condition: str = "tool:lookup_order#1=error", cases: tuple[str, ...] = ("k1", "k2")) -> None:
    before = sum(held(made.folder).values())
    made.python(RUN.format(stage=stage, condition=condition, cases=list(cases)))
    assert sum(held(made.folder).values()) == before + 1


def logged(made: Desk, condition: str, *cases: str) -> None:
    """One more run in the log than the store holds, as a hunt cut there leaves it."""
    entry = {"strategy": "random", "condition": condition, "reason": "drawn", "probability": 0.1, "state": "run", "cases": cases}
    with open(made.folder / "proposals.jsonl", "a", encoding="utf-8") as log:
        log.write(json.dumps(entry) + "\n")


def in_its_shrink(start: Starts, into: Path) -> Desk:
    """A hunt killed inside its shrink, with its search whole."""
    made = start("shrinks", into)
    writes = start.writes("hunt")
    made.cut(*COMMAND["hunt"].words.split(), at=writes.arms[2] + 6)
    assert set(held(made.folder)) == {f"{HUNT}-control", SEARCH, f"{HUNT}-shrink"} and answer(made.folder)[0] == "cut"
    return made


@pytest.mark.parametrize("stored", [1, 9], ids=["one run stored", "nine runs stored"])
@pytest.mark.parametrize("on", ["shrinks", "new"])
def test_a_search_that_was_cut_is_not_made_whole_by_a_program_s_shrink_run(on: str, stored: int, start: Starts,
                                                                          tmp_path: Path) -> None:
    made = start(on, tmp_path / "desk")
    made.cut("hunt", "--yes", stored=6 + (stored if on == "shrinks" else min(stored, 5)))
    program(made, "shrink")
    for _ in range(2):
        made.run(*AGAIN)
        assert answer(made.folder) == UNKNOWN
        assert SEARCH not in said(made.folder)["hunt"]["rows"]


@pytest.mark.parametrize("file", [True, False], ids=["by this Break", "by an older Break"])
def test_a_hunt_cut_in_its_shrink_is_finished_and_reads_as_ended(file: bool, start: Starts, tmp_path: Path) -> None:
    made = in_its_shrink(start, tmp_path / "desk")
    if not file:
        (made.folder / FILE).unlink()
    made.run(*AGAIN)
    assert answer(made.folder) == ("ended", {"hunt": "done"})


@pytest.mark.parametrize("cut", ["a run of it missing", "a log that is gone", "a run of it that no line lists"])
def test_a_search_that_cannot_be_shown_whole_is_not_answered_for(cut: str, start: Starts, tmp_path: Path) -> None:
    made = in_its_shrink(start, tmp_path / "desk")
    if cut == "a run of it missing":
        logged(made, "tool:lookup_order#1=error", "k1", "k2", "k3")
    elif cut == "a log that is gone":
        (made.folder / "proposals.jsonl").unlink()
    else:
        program(made, "search", cases=("k3", "k1"))
    made.run(*AGAIN)
    assert answer(made.folder) == UNKNOWN


def test_a_run_the_settings_no_longer_allow_is_not_owed(start: Starts, tmp_path: Path) -> None:
    made = in_its_shrink(start, tmp_path / "desk")
    logged(made, "tool:lookup_order#1=malformed", "k1", "k2")
    made.run(*AGAIN)
    assert answer(made.folder) == ("ended", {"hunt": "done"})


def test_a_hunt_with_its_candidates_does_not_take_in_a_run_a_program_added(start: Starts, tmp_path: Path) -> None:
    """Its end was not written, and `hunt` run again writes it with no run made: of what the hunt made, and no more."""
    for added in (False, True):
        made = start("shrinks", tmp_path / f"desk-{added}")
        made.cut(*COMMAND["hunt"].words.split(), at=start.writes("hunt").end)
        if added:
            program(made, "search", cases=("k3", "k1"))
        runs = made.runs
        made.run(*AGAIN)
        assert made.runs == runs and said(made.folder)["hunt"]["how"] == "done"
        assert answer(made.folder) == (UNKNOWN if added else ("ended", {"hunt": "done"}))
