"""The `cap` row of a plan names the limits the command is held to, and no other.

A hunt stops at its runs (`[search] runs`), its dollars and its hours, and its plan names all three. `confirm` and
`recheck` are stopped by the dollars and the hours only: a confirm stage may take more runs than the hunt was allowed,
and so may a recheck. Their `cap` row names the dollars, where the settings price a run, and the hours, and never the
hunt's runs. Held on a hunt allowed 40 runs, whose confirm stage plans 308 and whose recheck plans 44: each plan's
row, and that the command then makes every run it planned and ends as done.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from tests import commands_hunts as hunts
from tests.commands_support import CODES, MIXED, MIXED_CANDIDATES, Project, cli, prepared, project, result_of, row

RUNS = 40
SETTINGS: dict[str, Any] = {"confirm": {"repeats": 4}, "search": {"control_repeats": 3, "runs": RUNS}}
PRICED: dict[str, Any] = {"limits": {"dollars": 100.0, **hunts.PRICES}}
CAPS = {"plain": "2 hours", "priced": "$100.00, 2 hours"}


def cap_of(ran: Any) -> str:
    assert ran.exit == CODES["done"], ran
    line = row(result_of(ran, "plan"), "cap")
    return re.sub(r"^\s*cap\s+", "", line).rstrip()


@pytest.fixture(scope="module", params=sorted(CAPS))
def road(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> tuple[str, Project, dict[str, Any]]:
    """The control and three candidates written under a hunt allowed 40 runs; then confirm's plan, confirm, recheck's
    plan and recheck, each as the command prints it, with the rows the store holds after each."""
    priced = request.param == "priced"
    proj = project(tmp_path_factory.mktemp(request.param), hunts.PRICED if priced else MIXED,
                   **SETTINGS, **(PRICED if priced else {}))
    prepared(proj, MIXED_CANDIDATES)
    seen: dict[str, Any] = {"confirm plan": cli(proj, "confirm", "--dry-run")}
    seen["confirm"] = cli(proj, "confirm", "--yes")
    seen["after confirm"] = hunts.stored_counts(proj)
    seen["recheck plan"] = cli(proj, "recheck", "--dry-run")
    seen["recheck"] = cli(proj, "recheck", "--yes")
    seen["after recheck"] = hunts.stored_counts(proj)
    return request.param, proj, seen


@pytest.mark.parametrize("verb", ["confirm", "recheck"])
def test_the_cap_row_names_the_dollars_and_the_hours_and_no_runs(road: Any, verb: str) -> None:
    which, _, seen = road
    for printed in (seen[f"{verb} plan"], seen[verb]):
        assert cap_of(printed) == CAPS[which], printed


@pytest.mark.parametrize("verb", ["confirm", "recheck"])
def test_no_row_of_the_plan_says_the_hunts_runs(road: Any, verb: str) -> None:
    _, _, seen = road
    plan = result_of(seen[f"{verb} plan"], "plan")
    assert not [line for line in plan if re.search(rf"(?<![\d.,$]){RUNS} runs\b", line)], plan


def test_confirm_makes_more_runs_than_the_hunt_was_allowed_and_is_done(road: Any) -> None:
    """The control: the hunt's runs do not stop a confirm stage, which is why its plan does not name them."""
    _, _, seen = road
    assert seen["confirm"].exit == CODES["done"], seen["confirm"]
    made = sum(rows for arm, rows in seen["after confirm"].items() if arm.startswith(("confirm-", "reference-")))
    assert made == 4 * 44 + 44 and made > RUNS, seen["after confirm"]


def test_recheck_makes_more_runs_than_the_hunt_was_allowed_and_is_done(road: Any) -> None:
    _, _, seen = road
    assert seen["recheck"].exit == CODES["done"], seen["recheck"]
    assert seen["after recheck"]["recheck-1-1"] == 44 > RUNS, seen["after recheck"]


@pytest.mark.parametrize("which", sorted(CAPS))
def test_a_hunts_cap_row_still_names_its_runs(tmp_path: Path, which: str) -> None:
    """A hunt is held to its runs, and says so."""
    proj = project(tmp_path, MIXED, **SETTINGS, **(PRICED if which == "priced" else {}))
    wanted = {"plain": f"{RUNS} runs, 2 hours", "priced": f"$100.00, {RUNS} runs, 2 hours"}[which]
    assert cap_of(cli(proj, "hunt", "--dry-run")) == wanted
