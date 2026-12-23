"""A hunt taken up after something it was made with has changed says what changed.

`hunt --hunt`, `confirm`, `recheck` and `replay` refuse a hunt whose cases are not the ones it was made with. The line names the
cases, three at most on each side, and the next step is a new hunt, not `doctor`, which has nothing to say.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import WEAK_TO_ERROR, Project, cases, cli, nexts, project, refused_once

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


def test_a_hunt_whose_file_lists_no_cases_says_that(tmp_path: Path) -> None:
    proj = project(tmp_path, WEAK_TO_ERROR)
    assert cli(proj, "hunt", "--yes").exit == 0
    path = proj.hunt("desk-1") / "hunt.json"
    held = json.loads(path.read_text(encoding="utf-8"))
    held["cases"] = None
    path.write_text(json.dumps(held), encoding="utf-8")
    ran = cli(proj, "hunt", "--hunt", "desk-1", "--yes")
    assert refused_once(ran, 1) == 'error: the hunt "desk-1" has no list of the cases it was made with in its hunt.json'
