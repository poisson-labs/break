"""Where a hunt that has not finished is best left: none of its control runs was counted, so finishing it stops there again.

`confirm` on it says what `hunt` says, and its `next:` is the one `hunt` gives, a new hunt. While the control still has
runs to make, going on can count them, and the line is that of any hunt with work left. The words for the other ends are
in `tests/test_ended_said.py`. The page and the changelog say the same, and what a finished stage of an older Break is.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.commands_support import CODES, cases, nexts, out_lines, refused_once
from tests.conftest import REPO
from tests.ended_support import HUNT, answer, desk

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
# the page and the changelog
# ---------------------------------------------------------------------------


def _part(name: str, begins: str, ends: str) -> str:
    text = (REPO / name).read_text(encoding="utf-8")
    assert text.count(begins) == 1, (name, begins)
    return " ".join(text.split(begins)[1].split(ends)[0].split())


@pytest.mark.parametrize("says", [
    "A finished stage that an older Break made gets no entry when it is asked for again",
    "none of the runs of its control was counted",
    "An arm that your own program makes is no command's",
])
def test_the_page_says_what_the_file_does_not_answer_for(says: str) -> None:
    assert says in _part("docs/reference.md", "To tell from it whether a folder is whole", "\n**A row in a Prove store.**")


@pytest.mark.parametrize("says", [
    "until a command writes on it: a run, or what a stop left to be written",
    "Ctrl-C while `hunt` writes its candidates says how many runs are kept",
])
def test_the_changelog_says_when_the_file_is_made_and_what_ctrl_c_answers(says: str) -> None:
    assert says in _part("CHANGELOG.md", "### For a tool that reads a hunt", "\n### ")
