"""Where a hunt that has not finished is best left: none of the runs of its control was counted, or none of a search that
is over, so finishing it stops there again.

`confirm` on it says what `hunt` says, and its `next:` is the one `hunt` gives, a new hunt. While the control or the
search still has runs to make, going on can count them, and the line is that of any hunt with work left. The words for
the other ends are in `tests/test_ended_said.py`. The page and the changelog say the same, and what a finished stage of an
older Break is.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from poisson_break.search import Screen
from tests.commands_support import CODES, cases, nexts, out_lines, refused_once
from tests.conftest import REPO
from tests.ended_support import HUNT, Desk, Did, answer, desk, held

BROKEN = {"BREAK_TEST_BROKEN": "1"}
CONFIRM, FINISH = ("confirm", "--yes"), f"poisson-break hunt --hunt {HUNT}"


def test_confirm_on_a_hunt_with_no_control_run_counted_says_what_hunt_says(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3))
    made.run("hunt", "--yes", exit=CODES["stopped"], **BROKEN)
    assert answer(made.folder) == ("ended", {"hunt": "stopped"})
    again = made.run("hunt", "--hunt", HUNT, "--yes", exit=CODES["stopped"])  # the agent is mended by now
    (line,) = [one.split("  ", 1)[1] for one in out_lines(again) if one.startswith("stopped  ")]
    assert f"{HUNT}-control could not be counted" in line and nexts(again) == ["poisson-break hunt"]
    before = made.files()
    for words in (CONFIRM, (*CONFIRM, "--json")):
        ran = made.did(*words)
        assert refused_once(ran, CODES["refused"]) == f"error: {line}"
        assert nexts(ran) == ["poisson-break hunt"], "and not back to the hunt that stops there"
    assert made.files() == before


def test_a_control_with_runs_left_is_gone_on_with_though_none_was_counted_yet(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3))
    made.run("hunt", "--yes", exit=CODES["interrupted"], do=[{"what": "interrupt", "stored": 3}], **BROKEN)
    ran = made.did(*CONFIRM)
    assert refused_once(ran, CODES["refused"]).endswith("so it has no candidates yet: it stopped with work left")
    assert nexts(ran) == [FINISH]


# ---------------------------------------------------------------------------
# none of the search's runs counted
# ---------------------------------------------------------------------------

SEARCH_BROKEN = {"BREAK_TEST_BROKEN_RUNS": "7-400"}  # the control's six runs count, and none of the search's does
LEFT = "so it has no candidates yet: it stopped with work left"
#: Six conditions of two runs each, handed over one at a time: the tenth run ends the fifth, with the sixth not proposed.
ONE_AT_A_TIME: dict[str, Any] = {
    "vary": {}, "search": {"strategy": "tests.test_ended_next:OneAtATime", "runs": 200}}


class OneAtATime(Screen):
    """`screen`, handing over one condition each time it is asked."""

    def propose(self, seen: Any, budget: int, *, rng: Any) -> list[Any]:
        return super().propose(seen, budget, rng=rng)[:1]


def _verdict(ran: Did) -> str:
    (line,) = [one.split("  ", 1)[1] for one in out_lines(ran) if one.startswith("stopped  ")]
    return line


def _to_a_new_hunt(made: Desk, runs: int) -> None:
    """`hunt` taken up makes no run and stops in one line, and `confirm` gives that line and its `next:`, and writes
    nothing: with `--json`, and as a dry run."""
    ran = made.runs
    again = made.run("hunt", "--hunt", HUNT, "--yes", exit=CODES["stopped"])  # the agent is mended by now
    line = _verdict(again)
    assert line == f"{runs} of the {runs} runs of {HUNT}-search could not be counted: they are kept"
    assert made.runs == ran and nexts(again) == ["poisson-break hunt"]
    before = made.files()
    for words in (CONFIRM, (*CONFIRM, "--json"), ("confirm", "--dry-run")):
        said = made.did(*words)
        assert refused_once(said, CODES["refused"]) == f"error: {line}"
        assert nexts(said) == ["poisson-break hunt"], "and not back to the hunt that stops there"
    assert made.files() == before and made.runs == ran


def _to_finishing_it(made: Desk) -> None:
    """`confirm` points to the hunt as it stands and writes nothing, and that hunt, followed, makes its runs and ends."""
    before, ran = made.files(), made.runs
    said = made.did(*CONFIRM)
    assert refused_once(said, CODES["refused"]).endswith(LEFT) and nexts(said) == [FINISH]
    assert made.files() == before and made.runs == ran
    made.run("hunt", "--hunt", HUNT, "--yes")  # the agent is mended by now
    assert made.runs > ran and answer(made.folder) == ("ended", {"hunt": "done"})


def test_confirm_on_a_hunt_with_no_search_run_counted_says_what_hunt_says(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3))
    first = made.run("hunt", "--yes", exit=CODES["stopped"], **SEARCH_BROKEN)
    assert f"8 of the 8 runs of {HUNT}-search could not be counted" in _verdict(first)
    assert nexts(first) == ["poisson-break hunt"] and answer(made.folder) == ("ended", {"hunt": "stopped"})
    _to_a_new_hunt(made, 8)


def test_a_search_ended_by_ctrl_c_is_gone_on_with_though_none_was_counted_yet(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3))
    made.run("hunt", "--yes", exit=CODES["interrupted"], do=[{"what": "interrupt", "stored": 9}], **SEARCH_BROKEN)
    assert held(made.folder) == {f"{HUNT}-control": 6, f"{HUNT}-search": 3}
    _to_finishing_it(made)


def test_a_search_stopped_at_a_tenth_with_more_to_propose_is_gone_on_with(tmp_path: Path) -> None:
    """Every run its log lists is made, and what is left is only the strategy's to say."""
    made = desk(tmp_path, cases(3), **ONE_AT_A_TIME)
    first = made.run("hunt", "--yes", exit=CODES["stopped"], **SEARCH_BROKEN)
    listed = [json.loads(line) for line in (made.folder / "proposals.jsonl").read_text(encoding="utf-8").splitlines()]
    assert sum(len(one["cases"]) for one in listed) == held(made.folder)[f"{HUNT}-search"] == 10
    assert nexts(first) == [FINISH]
    _to_finishing_it(made)


def test_a_search_stopped_at_a_tenth_and_then_over_is_gone_on_from_by_a_new_hunt(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3), **ONE_AT_A_TIME)
    for words in (("hunt", "--yes"), ("hunt", "--hunt", HUNT, "--yes")):
        made.run(*words, exit=CODES["stopped"], **SEARCH_BROKEN)
    _to_a_new_hunt(made, 12)


def test_a_search_that_was_cut_is_said_to_be_cut_though_all_its_runs_are_made(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3))
    made.cut("hunt", "--yes", stored=14, **SEARCH_BROKEN)
    assert held(made.folder)[f"{HUNT}-search"] == 8 and answer(made.folder)[0] == "cut"
    ran = made.did(*CONFIRM)
    assert refused_once(ran, CODES["refused"]).endswith("it was cut, or it still runs in another terminal")
    assert nexts(ran) == [FINISH]


def test_a_hunt_that_lacks_a_run_of_its_control_has_work_left_whatever_its_search_came_to(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3))
    made.run("hunt", "--yes", exit=CODES["stopped"], **SEARCH_BROKEN)
    sorted((made.folder / "store" / f"{HUNT}-control" / "episodes").glob("part-*"))[0].unlink()
    ran = made.did(*CONFIRM)
    assert refused_once(ran, CODES["refused"]).endswith(LEFT) and nexts(ran) == [FINISH]


@pytest.mark.parametrize("strategy", ["tests.strategies:Raises", "tests.strategies:NotThere"])
def test_a_strategy_that_cannot_be_asked_leaves_the_line_of_a_hunt_with_work_left(tmp_path: Path,
                                                                                  strategy: str) -> None:
    """Whether the search is over cannot be told, and `hunt` taken up is what says why."""
    made = desk(tmp_path, cases(3))
    made.run("hunt", "--yes", exit=CODES["stopped"], **SEARCH_BROKEN)
    made.settings('"strategy" = "screen"', f'"strategy" = "{strategy}"')
    before = made.files()
    ran = made.did(*CONFIRM)
    assert refused_once(ran, CODES["refused"]).endswith(LEFT) and nexts(ran) == [FINISH]
    assert made.files() == before


# ---------------------------------------------------------------------------
# the page and the changelog
# ---------------------------------------------------------------------------


def _part(name: str, begins: str, ends: str) -> str:
    text = (REPO / name).read_text(encoding="utf-8")
    assert text.count(begins) == 1, (name, begins)
    return " ".join(text.split(begins)[1].split(ends)[0].split())


@pytest.mark.parametrize("says", [
    "A finished stage that an older Break made gets no entry when it is asked for again",
    "none of the runs of its control was counted",
    "or none of its search once that is over, stops there each time",
    "An arm that your own program makes is no command's",
])
def test_the_page_says_what_the_file_does_not_answer_for(says: str) -> None:
    assert says in _part("docs/reference.md", "To tell from it whether a folder is whole", "\n**A row in a Prove store.**")


@pytest.mark.parametrize("says", [
    "until a command writes on it: a run, or what a stop left to be written",
    "Ctrl-C while `hunt` writes its candidates says how many runs are kept",
    "Where none of its control runs was counted, or none of its search runs once the search is over, a new hunt is still what goes on",
])
def test_the_changelog_says_when_the_file_is_made_and_what_ctrl_c_answers(says: str) -> None:
    assert says in _part("CHANGELOG.md", "### For a tool that reads a hunt", "\n### ")
