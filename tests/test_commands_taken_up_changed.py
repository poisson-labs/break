"""A hunt taken up after something it was made with has changed says what changed.

`hunt --hunt`, `confirm`, `recheck` and `replay` refuse a hunt whose cases are not the ones it was made with, and a control asked
for with another number of repeats. The line names the cases, three at most on each side, or the setting with both
numbers, and the next step is a new hunt: not the command just refused, and not `doctor`, which has nothing to say.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import (WEAK_TO_ERROR, Project, cases, cli, json_document, nexts, project, refused_once,
                                    settings_text, strip)

NEW_HUNT = ["poisson-break hunt"]


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """A hunt with a confirmed finding, its control made with two repeats of each of six cases."""
    proj = project(tmp_path_factory.mktemp("made"), cases(6, weak_to=["error"]))
    assert cli(proj, "hunt", "--yes").exit == 0
    assert cli(proj, "confirm", "--yes").exit == 0
    return proj


@pytest.fixture
def desk(made: Project) -> Any:
    """The same project, its settings and its cases put back after a test has edited them."""
    kept = {path: path.read_bytes() for path in (made.settings, made.folder / "cases.jsonl")}
    runs = len(made.runs())
    yield made
    for path, held in kept.items():
        path.write_bytes(held)
    assert len(made.runs()) == runs, "a refused command ran the agent"


def edited(proj: Project, **settings: Any) -> None:
    proj.settings.write_text(settings_text(**settings), encoding="utf-8")


def renamed(rows: list[dict[str, Any]], **names: str) -> list[dict[str, Any]]:
    return [{**row, "id": names.get(row["id"], row["id"])} for row in rows]


SIX = cases(6, weak_to=["error"])
CHANGED: list[Any] = [
    pytest.param(cases(7, weak_to=["error"]), '"k7" is new', id="one added"),
    pytest.param(SIX[:5], '"k6" is missing', id="one removed"),
    pytest.param(renamed(SIX, k6="k6b"), '"k6" is missing, and "k6b" is new', id="one renamed"),
    pytest.param(cases(8, weak_to=["error"]), '"k7" and "k8" are new', id="two added"),
    pytest.param(cases(9, weak_to=["error"]), '"k7", "k8" and "k9" are new', id="three added"),
    pytest.param(cases(12, first=5, weak_to=["error"]),
                 '"k1", "k2", "k3" and 1 more are missing, and "k7", "k8", "k9" and 7 more are new', id="many of both"),
]


@pytest.mark.parametrize("now, said", CHANGED)
@pytest.mark.parametrize("words", [("hunt", "--hunt", "desk-1", "--yes"), ("confirm", "--yes"), ("recheck", "--yes"),
                                   ("replay", "1")],
                         ids=lambda words: words[0])
def test_the_cases_that_changed_are_named(desk: Project, words: tuple[str, ...], now: list[dict[str, Any]],
                                          said: str) -> None:
    desk.write(case_list=now)
    ran = cli(desk, *words)
    assert refused_once(ran, 1) == (f'error: the hunt "desk-1" was made with other cases than these: {said}. Put them '
                                    "back, or start a new hunt")
    assert nexts(ran) == NEW_HUNT


@pytest.mark.parametrize("repeats", [1, 3])
@pytest.mark.parametrize("words", [("hunt", "--hunt", "desk-1", "--yes"), ("hunt", "--hunt", "desk-1", "--dry-run"),
                                   ("confirm", "--yes")], ids=" ".join)
def test_the_setting_that_changed_is_named_with_both_numbers(desk: Project, words: tuple[str, ...],
                                                             repeats: int) -> None:
    edited(desk, search={"control_repeats": repeats})
    ran = cli(desk, *words)
    assert refused_once(ran, 1) == ("error: the control was made with 2 repeats of each case, and "
                                    f"search.control_repeats is now {repeats}: put it back to 2, or start a new hunt")
    assert nexts(ran) == NEW_HUNT


@pytest.mark.parametrize("repeats", [1, 3])
def test_a_recheck_does_not_rest_on_the_control_and_goes_on(desk: Project, repeats: int) -> None:
    """It runs the finding's own cases and repeats. The control only prices it, and one made with another number of
    repeats is left out of the price."""
    edited(desk, search={"control_repeats": repeats})
    ran = cli(desk, "recheck", "--dry-run")
    assert ran.exit == 0, ran
    assert "the plan's counts" in strip(ran.out + ran.err), ran


def test_the_number_put_back_takes_the_hunt_up(desk: Project) -> None:
    edited(desk, search={"control_repeats": 3})
    assert cli(desk, "hunt", "--hunt", "desk-1", "--yes").exit == 1
    edited(desk)
    ran = cli(desk, "hunt", "--hunt", "desk-1", "--yes", "--json")
    assert ran.exit == 0, ran
    assert json_document(ran)["verdict"] == "found"


def test_a_control_made_with_one_repeat_says_so(tmp_path: Path) -> None:
    proj = project(tmp_path, WEAK_TO_ERROR, search={"control_repeats": 1})
    assert cli(proj, "hunt", "--yes").exit == 0
    edited(proj, search={"control_repeats": 2})
    line = refused_once(cli(proj, "hunt", "--hunt", "desk-1", "--yes"), 1)
    assert "was made with 1 repeat of each case, and search.control_repeats is now 2: put it back to 1" in line


def test_a_hunt_whose_file_lists_no_cases_says_that(tmp_path: Path) -> None:
    proj = project(tmp_path, WEAK_TO_ERROR)
    assert cli(proj, "hunt", "--yes").exit == 0
    path = proj.hunt("desk-1") / "hunt.json"
    held = json.loads(path.read_text(encoding="utf-8"))
    held["cases"] = None
    path.write_text(json.dumps(held), encoding="utf-8")
    ran = cli(proj, "hunt", "--hunt", "desk-1", "--yes")
    assert refused_once(ran, 1) == 'error: the hunt "desk-1" has no list of the cases it was made with in its hunt.json'
