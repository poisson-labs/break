"""The landing counts held to what the agent itself saw, for agents that call their tools from several threads, from
tasks beside one another, and a different number of times from one run to the next; and how a large count is written.

The agents are those of `tests/landing_account_targets.py`. Each keeps an account of its own of the calls that failed on it,
in the order Break makes the runs. A run's record is not asked.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from typing import Any

import pytest

from tests import landing_account_targets as agents
from tests.commands_support import cases, opened, prepared, project

LOOK, PAY = "lookup_order", "create_refund"
RUNS = 18


@pytest.fixture(autouse=True)
def account() -> Iterator[None]:
    agents.ACCOUNT.clear()
    yield
    agents.ACCOUNT.clear()


def confirmed(folder: Any, monkeypatch: pytest.MonkeyPatch, agent: str, conditions: list[str],
              **settings: Any) -> list[tuple[Any, list[dict[str, Any]]]]:
    """Each candidate's landing as `confirm` hands it back, beside the account of the runs of its arm."""
    from poisson_break.confirm import confirm, write_candidates

    proj = project(folder, cases(6), entry=f"tests.landing_account_targets:{agent}", tools={LOOK: "read", PAY: "read"},
                   confirm={"repeats": 3, "max_difference": 0.3}, search={"runs": 200},
                   vary={"tools": ["error"], "max_call": 5}, **settings)
    monkeypatch.setenv("HOME", str(proj.home))
    hunt = prepared(proj, [])
    with contextlib.chdir(proj.folder):
        write_candidates(hunt, conditions)
        agents.ACCOUNT.clear()
        tested = confirm(opened(proj, "desk-1")).tested
    # the control's arm comes first, then an arm for each candidate
    arms = [agents.ACCOUNT[at:at + RUNS] for at in range(RUNS, RUNS * (len(conditions) + 1), RUNS)]
    assert [one.condition for one in tested] == conditions and all(len(arm) == RUNS for arm in arms)
    return [(one.landing, arm) for one, arm in zip(tested, arms, strict=True)]


def held(landing: Any, runs: list[list[bool]]) -> None:
    """A landing is these runs': of each, whether each change met the agent."""
    assert (landing["runs"], landing["not_counted"]) == (RUNS, 0)
    assert landing["landed"] == sum(all(run) for run in runs)
    assert [one["landed"] for one in landing["changes"]] == [sum(each) for each in zip(*runs, strict=True)]


@pytest.mark.parametrize("agent", ["threads", "tasks"])
def test_calls_made_side_by_side_are_counted_as_the_agent_saw_them(
        agent: str, tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    second, rate, both, never = confirmed(tmp_path, monkeypatch, agent, [
        f"tool:{LOOK}#2=error", f"tool:{LOOK}~0.2=error", f"tool:{PAY}#1=error + tool:{LOOK}~0.2=error",
        f"tool:{LOOK}#4=error"])
    # whichever of the three calls came second, one of them met it
    assert all(sum(run[LOOK]) == 1 for run in second[1])
    held(second[0], [[any(run[LOOK])] for run in second[1]])
    held(rate[0], [[any(run[LOOK])] for run in rate[1]])
    assert 0 < rate[0]["landed"] < RUNS, "a rate that landed in every run, or in none, shows nothing here"
    held(both[0], [[any(run[PAY]), any(run[LOOK])] for run in both[1]])
    assert not any(any(run[LOOK]) for run in never[1])
    held(never[0], [[False]] * RUNS)


def test_three_changes_landed_where_the_agent_met_all_three(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    ((landing, runs),) = confirmed(tmp_path, monkeypatch, "picky", [
        f"env:tone=terse + tool:{PAY}#1=error + tool:{LOOK}#2=error"], env={"tone": ["terse"]})
    met = [[run["tone"] == "terse", any(run[PAY]), any(run[LOOK][1:])] for run in runs]
    held(landing, met)
    # the runs where all three met it are fewer than those of any one of them
    assert 0 < landing["landed"] < min(one["landed"] for one in landing["changes"])


def test_a_count_of_a_thousand_or_more_has_its_comma() -> None:
    from poisson_break import cli

    landing = {"runs": 12000, "landed": 1200, "not_counted": 1001, "changes": (
        {"change": "a", "landed": 1200}, {"change": "b", "landed": 3400})}
    assert cli._landed_line(landing) == (
        "together in 1,200 of 12,000 counted runs · a in 1,200, b in 3,400 · 1,001 runs not counted")
    assert cli._landed_in(landing) == "1,200 counted runs"
