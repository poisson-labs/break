"""A hunt of an agent that fails with nothing changed does not open as one that looked and found nothing.

- Where every case fails every run with nothing changed there is none to search. The first line says how many of those runs
  failed and that there was nothing to compare, with what they cost where there are prices, and `next:` is
  `poisson-break doctor --run`, which says what the agent does on its first case. The same hunt shown again says it again.
- The same where some cases fail so and nothing can be changed in the others. Where those ended "failed", and the settings do
  not list the word, the line says of how many runs.
- A hunt that searched opens as it did, and ends with how many cases were set aside, and so does one that had something to search and
  whose strategy proposed nothing, and one of a sound agent with nothing to change.
- The verdict word, the exit code and the rest of the document are what they were.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cli, json_document, nexts, project, result_of, stored
from tests.look_support import Ran

DESK = '''
import contextlib

from poisson_prove import Episode

from poisson_break.changes import InstrumentError

ran = {}


def look_up(order):
    return order


def desk(cfg, seed):
    ran[cfg["id"]] = ran.get(cfg["id"], 0) + 1
    if ran[cfg["id"]] == cfg.get("lost"):
        raise InstrumentError("the stand-in was not there")
    if cfg.get("does") == "crashes":
        raise KeyError("SHOP_MODEL_KEY")
    if cfg.get("does") != "calls nothing":
        with contextlib.suppress(Exception):  # it answers without the order
            look_up(cfg["id"])
    ended = "unresolved" if cfg.get("does") == "gives up" else cfg.get("ends", "done")
    return Episode(outcome=ended, t=0.0, horizon=1.0, meta={"reply": "done", "tokens_in": 1000, "tokens_out": 0})


class Quiet:
    """A strategy that has nothing to propose."""

    def propose(self, seen, budget, *, rng):
        return []
'''
AS_IT_WAS = re.compile(r"nothing found  no condition failed more than the control in \d+ runs"
                       r"(, and 1 of \d cases was set aside for failing every run with nothing changed)?")
AGAIN = ["poisson-break doctor --run"]


def desk(tmp_path: Path, does: Sequence[str | Mapping[str, Any]], **settings: Any) -> Project:
    """A desk with one case for each of `does`, run twice each with nothing changed."""
    listed = [{"id": f"k{n}", "input": f"Order {n}", **({"does": one} if isinstance(one, str) else one)}
              for n, one in enumerate(does, start=1)]
    proj = project(tmp_path, listed, entry="desk:desk", tools={"look_up": {"class": "read", "at": "desk:look_up"}}, **settings)
    (proj.folder / "desk.py").write_text(DESK, encoding="utf-8")
    return proj


def hunt(proj: Project, *words: str) -> Ran:
    ran = cli(proj, "hunt", *words, "--yes")
    assert ran.exit == CODES["done"], ran
    return ran


def opened(proj: Project) -> tuple[str, list[str]]:
    """The first line of a hunt and its `next:` commands, which the same hunt shown again and its document say too."""
    ran = hunt(proj)
    first, then = result_of(ran, "nothing found")[0], nexts(ran)
    again = hunt(proj, "--hunt", "desk-1")
    assert (result_of(again, "nothing found")[0], nexts(again)) == (first, then), again
    document = json_document(hunt(proj, "--hunt", "desk-1", "--json"))
    assert (f"{document['verdict']}  {document['sentence']}", document.get("next", [])) == (first, then)
    return first, then


@pytest.mark.parametrize("does", ["crashes", "gives up"])
def test_an_agent_that_fails_every_case_with_nothing_changed(tmp_path: Path, does: str) -> None:
    proj = desk(tmp_path, [does] * 3)
    assert opened(proj) == (
        "nothing found  the agent failed 6 of 6 runs with nothing changed, so there was nothing to compare", AGAIN)
    document = json_document(hunt(proj, "--hunt", "desk-1", "--json"))
    assert document["control"] == {"runs": 6, "failed": 6, "rate": 1.0, "set_aside": ["k1", "k2", "k3"]}
    assert document["search"] == {"runs": 0, "conditions": 0} and document["candidates"] == []


def test_the_next_command_says_what_the_agent_raised(tmp_path: Path) -> None:
    proj = desk(tmp_path, ["crashes"] * 2)
    (command,) = nexts(hunt(proj))
    ran = cli(proj, *command.split()[1:], "--yes")
    assert ran.exit == CODES["check"] and "KeyError: 'SHOP_MODEL_KEY' (desk.py:" in ran.out, ran


def test_what_the_runs_cost_is_still_in_the_line(tmp_path: Path) -> None:
    proj = desk(tmp_path, ["gives up"] * 3, limits={"dollars": 1.0, "input_per_million": 5.0, "output_per_million": 5.0})
    assert opened(proj)[0] == ("nothing found  the agent failed 6 of 6 runs ($0.030) with nothing changed, so there was nothing "
                               "to compare")


def test_a_run_that_was_not_counted_is_not_said_to_have_failed(tmp_path: Path) -> None:
    proj = desk(tmp_path, ["crashes", {"does": "crashes", "lost": 2}])
    first = result_of(hunt(proj), "nothing found")[0]
    assert [one["outcome"] for one in stored(proj, "desk-1", "control")].count("failed") == 3
    assert first == ("nothing found  the agent failed 3 of 4 runs, 1 of them not counted, with nothing changed, so there was "
                     "nothing to compare")


def test_some_cases_fail_so_and_nothing_can_be_changed_in_the_others(tmp_path: Path) -> None:
    """The third case calls no tool, and the settings allow no other change."""
    assert opened(desk(tmp_path, ["crashes", "gives up", "calls nothing"])) == (
        "nothing found  the agent failed 4 of 6 runs with nothing changed, and no other case had anything to change, so there "
        "was nothing to compare", AGAIN)


def test_the_others_ended_failed_and_were_not_counted(tmp_path: Path) -> None:
    """One crash does not hide it: both are said."""
    proj = desk(tmp_path, ["crashes", *[{"does": "calls nothing", "ends": "failed"}] * 5])
    assert opened(proj) == (
        'nothing found  the agent failed 2 of 12 runs with nothing changed, with 10 that ended "failed" not counted as failures, and '
        "no other case had anything to change, so there was nothing to compare", AGAIN)
    assert json_document(hunt(proj, "--hunt", "desk-1", "--json"))["outcomes_counted_ok"] == [{"outcome": "failed", "runs": 10}]


@pytest.mark.parametrize(("does", "settings"), [
    pytest.param(["crashes", "answers", "answers"], {}, id="one case set aside and the rest searched"),
    pytest.param(["crashes", "calls nothing"], {"vary": {"inputs": ["typos"]}}, id="the input can be changed"),
    pytest.param(["answers", "answers"], {}, id="a sound agent"),
    pytest.param(["calls nothing", "calls nothing"], {}, id="a sound agent with nothing to change"),
    pytest.param(["crashes", "answers", "answers"], {"search": {"strategy": "desk:Quiet", "runs": 100}},
                 id="a strategy that proposed nothing"),
])
def test_any_other_hunt_that_found_nothing_opens_as_it_did(tmp_path: Path, does: list[str], settings: dict[str, Any]) -> None:
    first, then = opened(desk(tmp_path, does, **settings))
    assert AS_IT_WAS.fullmatch(first) and then == [], first


def test_the_page_quotes_the_line() -> None:
    page = " ".join((Path(__file__).parents[1] / "docs" / "claims.md").read_text(encoding="utf-8").split())
    assert "`the agent failed 60 of 60 runs with nothing changed, so there was nothing to compare`" in page
