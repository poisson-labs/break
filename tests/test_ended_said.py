"""What is said of `commands.json`: one line of `confirm`, and the page another tool is written from.

`confirm` on a hunt with no candidates says which of two things it met. A hunt that has not finished, cut, stopped or
ended on an error, has none yet: the line says so, and points to finishing that hunt rather than to a new one that pays
for every run again. A hunt that has finished, or that nothing is said of, has the line it always had. Those lines and
their `next:` are held here, and no other part of a screen.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.commands_support import CODES, cases, nexts, refused_once
from tests.conftest import REPO
from tests.ended_support import (
    BETWEEN, COMMAND, FILE, HUNT, KEYS, SCHEMA, STAGES, WORDS, Desk, Starts, answer, at, desk, said, start)

__all__ = ["start"]

NOT_YET = f'error: the hunt "{HUNT}" has not finished, so it has no candidates yet: '
UNFINISHED = f"{NOT_YET}it was cut, or it still runs in another terminal"
SAYS = {"cut": UNFINISHED, "stopped": f"{NOT_YET}it stopped with work left", "failed": f"{NOT_YET}it ended on an error"}
NONE_FOUND = f'error: the hunt "{HUNT}" has no candidates to confirm: a hunt writes them to its candidates.json'
FINISH, ANOTHER = f"poisson-break hunt --hunt {HUNT}", "poisson-break hunt"


def confirm_says(made: Desk, line: str, then: str) -> None:
    """`confirm` is refused with this line and this one `next:`, on stderr and with nothing on stdout, whether or not a
    document was asked for; and it leaves every file as it was."""
    before = made.files()
    for words in (["confirm", "--yes"], ["confirm", "--yes", "--json"]):
        ran = made.did(*words)
        assert refused_once(ran, CODES["refused"]) == line
        assert nexts(ran) == [then]
    assert made.files() == before


@pytest.mark.parametrize("ending", ["cut", "stopped", "failed"])
def test_confirm_on_a_hunt_that_has_not_finished_points_to_finishing_it(ending: str, start: Starts,
                                                                        tmp_path: Path) -> None:
    one = COMMAND["hunt"]
    made = start(one.start, tmp_path / "desk")
    place = at(start.writes("hunt"), BETWEEN)
    if ending == "cut":
        made.cut(*one.words.split(), at=place)
    elif ending == "stopped":
        made.run(*one.words.split(), exit=CODES["interrupted"], do=[{"what": "interrupt", "at": place}])
    else:
        made.run(*one.words.split(), exit=CODES["stopped"], do=[{"what": "fault", "at": place}])
    confirm_says(made, SAYS[ending], FINISH)
    made.run(*FINISH.split()[1:], "--yes")
    made.run("confirm", "--yes")
    assert answer(made.folder) == ("ended", {"hunt": "done", "confirm": "done"})


def test_confirm_on_a_hunt_that_still_runs_says_the_same(start: Starts, tmp_path: Path) -> None:
    made = start("new", tmp_path / "desk")
    running = made.start("hunt", "--yes", do=[{"what": "hold", "stored": 2}])
    running.until_held()
    confirm_says(made, UNFINISHED, FINISH)
    assert running.let_go().exit == 0
    made.run("confirm", "--yes")


def test_confirm_on_a_hunt_that_found_nothing_says_what_it_said(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3))
    made.run("hunt", "--yes")
    assert answer(made.folder) == ("ended", {"hunt": "done"})
    confirm_says(made, NONE_FOUND, ANOTHER)


def test_a_hunt_that_was_cut_and_then_found_nothing_has_finished(tmp_path: Path) -> None:
    made = desk(tmp_path, cases(3))
    made.run("hunt", "--yes", exit=CODES["interrupted"], do=[{"what": "interrupt", "stored": 4}])
    confirm_says(made, SAYS["stopped"], FINISH)
    made.run("hunt", "--hunt", HUNT, "--yes")
    confirm_says(made, NONE_FOUND, ANOTHER)


@pytest.mark.parametrize("text", [None, "", '{"schema": "poisson_break.commands/1", "comm'],
                         ids=["no file", "an empty file", "half a file"])
def test_confirm_on_a_cut_hunt_that_nothing_is_said_of_says_what_it_said(text: str | None, start: Starts,
                                                                       tmp_path: Path) -> None:
    """A hunt an older Break made: nothing tells whether it finished."""
    one = COMMAND["hunt"]
    made = start(one.start, tmp_path / "desk")
    made.cut(*one.words.split(), at=at(start.writes("hunt"), BETWEEN))
    assert answer(made.folder) == ("cut", ["hunt"])
    if text is None:
        (made.folder / FILE).unlink()
    else:
        (made.folder / FILE).write_text(text, encoding="utf-8")
    confirm_says(made, NONE_FOUND, ANOTHER)


# ---------------------------------------------------------------------------
# the page
# ---------------------------------------------------------------------------


def _paragraph() -> str:
    page = (REPO / "docs/reference.md").read_text(encoding="utf-8")
    part = page.split("\n## What another tool may read\n")[1].split("\n## ")[0]
    found = [one for one in part.split("\n\n") if FILE in one]
    assert found, f"the page does not say what {FILE} promises"
    return " ".join("\n".join(found).split())


def test_the_page_names_what_the_file_holds_and_nothing_else(start: Starts) -> None:
    """Every name the page gives is one the file has: the page has no word the code does not write, and leaves none
    out. The files of every test here are held to the same names."""
    text = _paragraph()
    stages = {stage for names in STAGES.values() for stage in names}
    named = set(re.findall(r"`([^`]+)`", text))
    allowed = {FILE, SCHEMA, "schema", "commands", "null", *KEYS, *WORDS, *STAGES, *stages, "[search] runs",
               "desk-1-search"}
    must = {FILE, SCHEMA, "schema", "commands", "null", *KEYS, *WORDS, *STAGES, *stages}
    assert must <= named, f"not on the page: {sorted(must - named)}"
    assert named <= allowed, f"on the page and not in the file: {sorted(named - allowed)}"
    assert "that list is closed" in text and "never goes down" in text

    made: dict[str, set[str]] = {}
    for command in ("hunt", "recheck", "rate"):
        folder = start.untouched(command)[0].folder
        for name, one in said(folder).items():
            made.setdefault(name, set()).update(run.removeprefix(f"{folder.name}-").split("-")[0] for run in one["rows"])
    assert made == STAGES, "each entry the page names is made, with each of its stages"


def test_the_page_lists_the_file_with_the_others_of_a_hunt() -> None:
    page = (REPO / "docs/reference.md").read_text(encoding="utf-8")
    (listed,) = [block for block in re.findall(r"```text\n(.*?)```", page, re.S) if "candidates.json" in block]
    lines = [line for line in listed.splitlines() if line.split()[:1] == [FILE]]
    assert [" ".join(line.split()) for line in lines] == [
        f"{FILE} the last hunt, confirm and recheck: when each began and ended, how, and the rows stored"]
