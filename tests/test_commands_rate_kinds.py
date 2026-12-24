"""A folder of hunts holds two kinds, and each command keeps to its own.

- BD.42  `hunt`, `confirm`, `findings`, `replay` and `recheck` take the latest hunt that is not a rate, and refuse a rate
  by name; `rate` refuses a hunt; the kind and the number are read from the files, never from the folder's name
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.commands_support import (cases, cli, files_under, hunt_names, json_document, nexts, opened, prepared,
                                    refused_once)
from tests.hunt_commit_support import CONFIRMED_CASES, CONFIRMED_SETTINGS, with_a_finding
from tests.rate_support import RATE, Project, about, drawn, expected, hunt_file, measured, project, rate, rows
from tests.rate_support import settings as rate_settings

#: Each of the five commands on hunts, as it runs with nobody to ask.
ON_HUNTS = {"hunt": ("hunt", "--yes"), "confirm": ("confirm", "--yes"), "findings": ("findings",),
            "findings 1": ("findings", "1"), "replay": ("replay", "1"), "recheck": ("recheck", "--yes")}


@pytest.fixture(scope="module")
def both(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """A hunt with one finding, and a rate made after it."""
    p = project(tmp_path_factory.mktemp("both"), CONFIRMED_CASES, entry="tests.commands_targets:desk",
                **CONFIRMED_SETTINGS)
    with_a_finding(p)
    measured(p)
    assert hunt_names(p) == ["desk-1", RATE]
    return p


@pytest.mark.parametrize("words", ON_HUNTS.values(), ids=ON_HUNTS.keys())
def test_bd42_a_command_on_hunts_refuses_a_rate_by_name(both: Project, words: tuple[str, ...]) -> None:
    """BD.42. One line and the command that does show it, exit 1, nothing touched."""
    left, made = files_under(both.hunts), len(both.runs())
    ran = cli(both, *words, "--hunt", RATE)
    assert refused_once(ran, 1) == f'error: "{RATE}" holds a rate only: it has no candidates or findings'
    assert nexts(ran) == [f"poisson-break rate --hunt {RATE}"]
    assert files_under(both.hunts) == left and len(both.runs()) == made


def _cases_gone(p: Project) -> None:
    (p.folder / "cases.jsonl").unlink()


#: What else would refuse a command on hunts, each put in its way after the rate was made.
IN_THE_WAY: dict[str, Callable[[Project], None]] = {
    "too few runs for a hunt's plan": lambda p: p.write(rate_settings(search={"runs": 3})),
    "an agent that does not load": lambda p: p.write(rate_settings(entry="tests.no_such_module:desk")),
    "a strategy that does not load": lambda p: p.write(rate_settings(search={"strategy": "tests.no_such_module:Any"})),
    "no case file": _cases_gone,
    "other cases": lambda p: p.write(case_list=cases(3, first=7)),
}


@pytest.fixture(scope="module", params=IN_THE_WAY.values(), ids=IN_THE_WAY.keys())
def in_the_way(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Project:
    """A rate, and then settings or files under which no hunt could be opened."""
    p = project(tmp_path_factory.mktemp("rate"))
    measured(p)
    request.param(p)
    return p


@pytest.mark.parametrize("words", ON_HUNTS.values(), ids=ON_HUNTS.keys())
def test_a_command_on_hunts_says_a_rate_is_a_rate_before_anything_else(in_the_way: Project,
                                                                      words: tuple[str, ...]) -> None:
    left, made = files_under(in_the_way.hunts), len(in_the_way.runs())
    ran = cli(in_the_way, *words, "--hunt", RATE)
    assert refused_once(ran, 1) == f'error: "{RATE}" holds a rate only: it has no candidates or findings'
    assert nexts(ran) == [f"poisson-break rate --hunt {RATE}"]
    assert files_under(in_the_way.hunts) == left and len(in_the_way.runs()) == made


@pytest.mark.parametrize("words", [words for word, words in ON_HUNTS.items() if word != "hunt"],
                         ids=[word for word in ON_HUNTS if word != "hunt"])
def test_bd42_the_latest_hunt_is_not_the_rate_made_after_it(both: Project, words: tuple[str, ...]) -> None:
    """BD.42. With no name, a command works on the hunt, not on the rate made last."""
    ran = cli(both, *words, "--json")
    assert ran.exit == 0, ran
    assert json_document(ran)["hunt"] == "desk-1"


def test_bd42_a_new_hunt_is_numbered_past_the_hunts_and_not_the_rates(tmp_path: Path) -> None:
    """BD.42. `hunt` beside a rate makes `desk-1`, and the next rate is still numbered from the rates."""
    p = project(tmp_path)
    measured(p)
    ran = cli(p, "hunt", "--yes")
    assert ran.exit == 0, ran
    assert hunt_names(p) == ["desk-1", RATE] and hunt_file(p, "desk-1")["kind"] == "hunt"
    assert json_document(rate(p, "--json"))["hunt"] == RATE, "the latest rate is not the hunt made after it"
    measured(p, "--again", "--yes")
    assert hunt_names(p) == ["desk-1", RATE, "desk-rate-2"]


def test_bd42_a_hunt_by_name_is_not_a_rate(tmp_path: Path) -> None:
    """BD.42. `rate --hunt` on a hunt is refused, with nothing run or written."""
    p = project(tmp_path)
    prepared(p, [])
    left = files_under(p.hunts)
    line = refused_once(rate(p, "--hunt", "desk-1", "--yes"), 1)
    assert "desk-1" in line
    assert files_under(p.hunts) == left
    assert "desk-rate-9" in refused_once(rate(p, "--hunt", "desk-rate-9", "--yes"), 1)


def test_bd42_a_hunt_named_like_a_rate_is_a_hunt(tmp_path: Path) -> None:
    """BD.42. A hunt that somebody named `desk-rate-1`: it is the latest hunt, and the first rate passes the name over.
    Its number is 2, in its name, in `rate.json` and in its draws."""
    p = project(tmp_path)
    prepared(p, ["tool:lookup_order#1=error"], name=RATE)
    assert hunt_file(p, RATE)["kind"] == "hunt"
    measured(p)
    assert hunt_names(p) == [RATE, "desk-rate-2"]
    assert about(p, "desk-rate-2")["number"] == 2 and {one["rate"] for one in rows(p, "desk-rate-2")} == {2}
    assert drawn(p, "desk-rate-2") == expected(p, "desk-rate-2")
    assert json_document(rate(p, "--json"))["earlier"] == []
    assert json_document(cli(p, "findings", "--json"))["hunt"] == RATE
    assert opened(p, RATE).name == RATE


def test_bd42_a_file_with_no_kind_is_a_hunt(tmp_path: Path) -> None:
    """BD.42. A hunt an older Break made says no kind."""
    p = project(tmp_path)
    prepared(p, [])
    path = p.hunt("desk-1") / "hunt.json"
    held = json.loads(path.read_text(encoding="utf-8"))
    for key in ("kind", "distribution"):
        del held[key]
    path.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
    measured(p)
    assert json_document(cli(p, "findings", "--json"))["hunt"] == "desk-1"
    assert "desk-1" in refused_once(rate(p, "--hunt", "desk-1", "--yes"), 1)
