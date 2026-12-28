"""A confirm stage whose runs the agent ended as "failed" says so, while `[fails] outcomes` lists no such word.

An agent that crashed when it was hunted, and catches the error and ends the run "failed" by the time it is confirmed, read
as one that no longer fails: `nothing confirmed`, and nothing more.

- The first line says how many of the stage's runs, its control's and its candidates', ended "failed" and are not counted
  as failures, and an `outcomes` row under the table has the line to set. `--json` has `outcomes_counted_ok`, and no such
  key where there is none. The same stage shown again says it again.
- No verdict, no rate and no exit code is another than it was.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, detail, json_document, result_of
from tests.look_support import Ran
from tests.test_commands_recheck_outcomes_counted_ok import CAUGHT, HALF, LINE, MENDED, copied, ends, listing, searched

RUNS = 144  # the control and two candidates, twelve cases, four repeats
SAID = ', with {} of 144 runs that ended "failed" not counted as failures'
NONE = "0 of 2 candidates fail more than the control (0.000)"


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """A desk that failed under each fault when it was hunted."""
    return searched(tmp_path_factory.mktemp("searched"), {"unresolved": 1.0}, {"unresolved": 1.0})


@pytest.fixture
def desk(made: Project, tmp_path: Path) -> Project:
    return copied(made, tmp_path)


def confirm(proj: Project, *words: str) -> Ran:
    ran = cli(proj, "confirm", "--yes", *words)
    assert ran.exit == CODES["done"], ran
    return ran


def row(ran: Ran, verdict: str) -> str | None:
    """What the `outcomes` row says. It stands directly under the table."""
    lines = detail(result_of(ran, verdict))
    found = [at for at, line in enumerate(lines) if line.split()[:1] == ["outcomes"]]
    assert not found or (len(found) == 1 and lines[found[0] - 1].startswith("  2  tool:")), ran
    return lines[found[0]].split(None, 1)[1] if found else None


def test_a_stage_that_confirmed_nothing_says_which_runs_were_not_counted(desk: Project) -> None:
    ends(desk, CAUGHT, CAUGHT)
    ran = confirm(desk)
    assert result_of(ran, "nothing confirmed")[0] == f"nothing confirmed  {NONE}{SAID.format(96)}"
    assert row(ran, "nothing confirmed") == ('96 of 144 runs ended "failed", which is counted as no failure; if it is one, set '
                                             f"{LINE} under [fails] in break.toml and hunt again")
    again = confirm(desk)
    assert result_of(again, "nothing confirmed")[0].endswith(f"nothing ran: {NONE}{SAID.format(96)}"), again
    assert row(again, "nothing confirmed") == row(ran, "nothing confirmed")
    document = json_document(confirm(desk, "--json"))
    assert document["outcomes_counted_ok"] == [{"outcome": "failed", "runs": 96}] and document["already_finished"] is True
    assert [(one["verdict"], one["rate"]) for one in document["candidates"]] == [("not confirmed", 0.0)] * 2

    listing(desk)
    assert row(confirm(desk), "nothing confirmed") == (
        '96 of 144 runs ended "failed", counted as no failure when they were made; break.toml lists it now, so a new hunt counts it')


def test_so_does_one_that_confirmed_something(desk: Project) -> None:
    ends(desk, {**HALF, "failed": 0.25}, HALF)
    ran = confirm(desk)
    assert result_of(ran, "confirmed")[0] == f"confirmed  2 of 2 candidates fail more than the control (0.000){SAID.format(12)}"
    said = row(ran, "confirmed")
    assert said is not None and said.startswith('12 of 144 runs ended "failed", which is counted as no failure'), ran


@pytest.mark.parametrize("now", [MENDED, {"escalated": 1.0}], ids=["mended", "another word"])
def test_with_no_run_ended_failed_nothing_is_said(desk: Project, now: Mapping[str, float]) -> None:
    ends(desk, now, now)
    ran = confirm(desk)
    assert result_of(ran, "nothing confirmed")[0] == f"nothing confirmed  {NONE}" and row(ran, "nothing confirmed") is None, ran
    assert "outcomes_counted_ok" not in json_document(confirm(desk, "--json"))
