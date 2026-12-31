"""`confirm` on a hunt that stopped with none of its search runs counted, and that `confirm` never loads a strategy.

Nothing in the hunt's files says whether a search is over: only its strategy knows, and that can be the user's own code.
So `confirm` says that the hunt stopped with work left and points to finishing it, whatever the search came to. That makes
no run where the search is over, and `hunt` then says that a new one is what goes on. The page says both.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from poisson_break.search import Screen
from tests.commands_support import CODES, cases, nexts, refused_once
from tests.conftest import REPO
from tests.ended_support import HUNT, MIXED, MIXED_SETTINGS, Desk, Did, answer, desk, held

SEARCH_BROKEN = {"BREAK_TEST_BROKEN_RUNS": "7-400"}  # the control's six runs count, and none of the search's does
LEFT = f'error: the hunt "{HUNT}" has not finished, so it has no candidates yet: it stopped with work left'
FINISH = f"poisson-break hunt --hunt {HUNT}"
MINE = "tests.test_ended_search_none_counted:Mine"


class Mine(Screen):
    """`screen` as a user's own, which leaves a line where it is made or asked."""

    def __init__(self) -> None:
        with open(os.environ["BREAK_TEST_ASKED"], "a", encoding="utf-8") as asked:
            asked.write("made\n")

    def propose(self, seen: Any, budget: int, *, rng: Any) -> list[Any]:
        with open(os.environ["BREAK_TEST_ASKED"], "a", encoding="utf-8") as asked:
            asked.write("asked\n")
        return super().propose(seen, budget, rng=rng)


def _only_looks(made: Desk, *words: str, **env: str) -> Did:
    before, runs = made.files(), made.runs
    ran = made.did(*words, **env)
    assert made.files() == before and made.runs == runs
    return ran


def test_confirm_points_to_finishing_a_hunt_with_no_search_run_counted(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3))
    made.run("hunt", "--yes", exit=CODES["stopped"], **SEARCH_BROKEN)
    assert held(made.folder)[f"{HUNT}-search"] == 8 and answer(made.folder) == ("ended", {"hunt": "stopped"})
    for words in (("confirm", "--yes"), ("confirm", "--dry-run"), ("confirm", "--yes", "--json"),
                  ("confirm", "--dry-run", "--json")):
        ran = _only_looks(made, *words)
        assert refused_once(ran, CODES["refused"]) == LEFT and nexts(ran) == [FINISH]
    runs = made.runs
    again = made.run("hunt", "--hunt", HUNT, "--yes", exit=CODES["stopped"])  # it says what goes on
    assert made.runs == runs and nexts(again) == ["poisson-break hunt"]


def test_confirm_points_there_too_where_the_control_would_now_stop_the_hunt(tmp_path: Path) -> None:
    """A tool the control called is not classed any more: that is for `hunt` to say, in the document that is its own."""
    made = desk(tmp_path, cases(3))
    made.run("hunt", "--yes", exit=CODES["stopped"], **SEARCH_BROKEN)
    made.settings('"lookup_order" = "read"', '"other" = "read"')
    ran = _only_looks(made, "confirm", "--dry-run", "--json")
    assert refused_once(ran, CODES["refused"]) == LEFT and nexts(ran) == [FINISH]


@pytest.mark.parametrize("words", ["confirm --yes", "confirm --dry-run", "confirm --dry-run --json", "confirm --repeats 2 --dry-run"])
def test_confirm_never_loads_a_strategy(words: str, tmp_path: Path) -> None:
    """On a hunt that stopped with no search run counted, on one stopped in its search, and on a whole one."""
    asked, env = tmp_path / "asked", {"BREAK_TEST_ASKED": str(tmp_path / "asked")}
    stopped, short = (desk(tmp_path / name, cases(3), search={"strategy": MINE}) for name in ("stopped", "short"))
    stopped.run("hunt", "--yes", exit=CODES["stopped"], **SEARCH_BROKEN, **env)
    short.run("hunt", "--yes", exit=CODES["interrupted"], do=[{"what": "interrupt", "stored": 9}], **SEARCH_BROKEN, **env)
    whole = desk(tmp_path / "whole", MIXED, **{**MIXED_SETTINGS, "search": {**MIXED_SETTINGS["search"], "strategy": MINE, "runs": 200}})
    whole.run("hunt", "--yes", **env)
    if "--repeats" in words:
        whole.run("confirm", "--yes", **env)
    assert asked.read_text(encoding="utf-8").splitlines().count("made") == 3, "the hunts did"
    asked.unlink()
    for made, code in ((stopped, CODES["refused"]), (short, CODES["refused"]), (whole, 0)):
        made.run(*words.split(), exit=code, **env)
        assert not asked.exists(), made.project.folder


# ---------------------------------------------------------------------------
# the page and the changelog
# ---------------------------------------------------------------------------


def _text(name: str) -> str:
    return " ".join((REPO / name).read_text(encoding="utf-8").split())


@pytest.mark.parametrize("says", [
    "none of the runs of its control was counted stops there each time once the control is whole",
    "so does one with none of its search counted, once the search has nothing left to run",
    "`confirm` points to a new hunt for the first; for the second it points to finishing the hunt, and `hunt` then says to start a new one",
    "a search is whole where every run its log lists is stored, or is one your settings no longer allow",
])
def test_the_page_says_which_hunt_stops_for_good_and_what_confirm_prints(says: str) -> None:
    assert says in _text("docs/reference.md")


def test_the_changelog_says_it_of_a_whole_control_alone() -> None:
    text = _text("CHANGELOG.md")
    assert "Where its control has made all its runs and none was counted, a new hunt is still what goes on." in text
    assert "none of its search runs" not in text
