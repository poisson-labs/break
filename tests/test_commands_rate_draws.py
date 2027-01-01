"""The runs a rate makes: exactly the draws its written design gives, each run once and counted, on every case.

- BD.12  a case that fails with nothing changed is drawn like any other, and a rate needs no control stage
- BD.13  a repeated pair of condition and case is run and stored again, as a draw of its own
- BD.14  a condition that cannot land on the case it was drawn with is run, and counts
- BD.17  a rate stopped and finished later holds the rows of one never stopped
- BD.19  the second rate under one seed makes its own draws
- BD.20  a rate has its own cap in dollars and in hours, and the search's cap on runs is not its
- BD.30  the runs are the pure draw's, in its order
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from tests.distribution_support import SHOP_TOOLS, SHOP_WEIGHTS
from tests.rate_support import (
    AGAIN,
    RATE,
    about,
    cases,
    drawn,
    expected,
    hunt_file,
    measured,
    nexts,
    project,
    rate,
    rows,
    said,
    script,
    write_mix,
)


def test_bd30_a_rates_runs_are_the_drawn_ones_in_order(tmp_path: Path) -> None:
    """BD.30. For one seed, the rate's rows by condition and case, in draw order, are the list the pure draw gives."""
    p = project(tmp_path, cases(5), draws=60)
    measured(p)
    assert drawn(p) == expected(p)
    assert len(set(drawn(p))) > 5, "the draws are not all of one pair"
    assert [one["draw"] for one in rows(p)] == list(range(1, 61))
    assert [run["case"] for run in p.runs()] == [case for _, case in expected(p)], "run in draw order"


def test_bd12_a_case_that_always_fails_is_drawn_like_any_other_and_there_is_no_control(tmp_path: Path) -> None:
    """BD.12. A control would set the first case aside; a rate runs no control and draws it as often as the others."""
    p = project(tmp_path, cases(1, crash=True) + cases(2, first=2), entry="tests.commands_targets:desk")
    measured(p)
    assert drawn(p) == expected(p)
    failing = [one for one in rows(p) if one["case"] == "k1"]
    assert len(failing) > 8 and all(one["outcome"] == "failed" for one in failing)
    assert hunt_file(p)["stages"] == ["rate"] and set(hunt_file(p)["arms"]) == {f"{RATE}-rate"}
    assert about(p)["result"]["failed"] == len(failing)


def test_bd13_a_pair_drawn_again_is_run_again_and_stored_as_its_own_row(tmp_path: Path) -> None:
    """BD.13. Two conditions on two cases make at most four pairs, so 50 draws repeat them: 50 rows are stored, one for
    each draw from 1 to 50, on 50 different run seeds."""
    p = project(tmp_path, cases(2), weights={"no change": "1", "tool:lookup_order#1=error": "1"})
    measured(p)
    held = rows(p)
    assert [one["draw"] for one in held] == list(range(1, 51))
    assert len({one["seed"] for one in held}) == 50
    assert len(p.runs()) == 50 and [run["seed"] for run in p.runs()] == [one["seed"] for one in held]
    pairs = Counter((one["condition"], one["case"]) for one in held)
    assert len(pairs) == 4 and pairs == Counter(expected(p)) and min(pairs.values()) > 1
    assert about(p)["result"]["counted"] == 50


def test_bd14_a_change_that_cannot_land_on_its_case_is_run_and_counts(tmp_path: Path) -> None:
    """BD.14. The agent looks up once on the first case and three times on the second, so a fault on the third look-up
    lands on one of them only. Both are drawn, run and counted."""
    p = project(tmp_path, [*cases(1), *cases(1, first=2, lookups=3)], weights={"tool:lookup_order#3=error": "1"},
                vary={"max_call": 3})
    measured(p)
    assert drawn(p) == expected(p)
    landed = {(one["case"], one["record"]["condition"]["changes"][0]["applied"]) for one in rows(p)}
    assert landed == {("k1", False), ("k2", True)}
    changed = about(p)["result"]["counts"]["changed"]
    assert changed["runs"] == about(p)["result"]["counted"] == 50
    assert changed["landed"] == sum(one["case"] == "k2" for one in rows(p))


def test_bd17_a_rate_stopped_and_finished_holds_the_rows_of_one_never_stopped(tmp_path: Path) -> None:
    """BD.17. Stopped at two places and finished, a rate's rows equal an unstopped one's by draw, case, condition and
    run seed, and its result is the same."""
    whole, broken = project(tmp_path / "whole", cases(3)), project(tmp_path / "broken", cases(3))
    script(whole, failed=[2, 9, 14, 30, 31, 44, 50])
    script(broken, failed=[2, 9, 14, 30, 31, 44, 50], stop=[1, 13, 38])
    measured(whole)
    for held in (0, 12, 37):
        measured(broken, code=130)
        stored = len(rows(broken)) if held else 0
        assert stored == held
    measured(broken)
    assert rows(broken) == rows(whole) and len(rows(whole)) == 50
    assert about(broken) == about(whole)
    assert len(broken.runs()) == 50, "no run was made twice"


def test_bd19_the_second_rate_under_one_seed_makes_its_own_draws(tmp_path: Path) -> None:
    """BD.19. The shop's mix on 12 cases, one seed, two rates. The first 20 draws of each, as the pure draw's published
    ones: the number of the rate is part of every draw."""
    p = project(tmp_path, cases(12), weights={name: weight for name, weight in SHOP_WEIGHTS.items()}, tools=SHOP_TOOLS,
                vary={"tools": ["error", "timeout", "lost_reply"], "inputs": ["typos"]}, search={"seed": 20261005})
    measured(p)
    measured(p, "--again", "--yes")
    places = {RATE: [7, 9, 3, 5, 9, 0, 1, 5, 6, 4, 3, 5, 11, 6, 9, 10, 11, 5, 5, 4],
              "desk-rate-2": [9, 6, 0, 9, 5, 7, 7, 1, 9, 4, 2, 10, 0, 9, 8, 11, 6, 0, 11, 9]}
    changed = {RATE: {8: "input:typos"}, "desk-rate-2": {4: "tool:lookup_order#1=timeout"}}
    for name in places:
        first = drawn(p, name)[:20]
        assert [case for _, case in first] == [f"k{place + 1}" for place in places[name]]
        assert {k: condition for k, (condition, _) in enumerate(first, 1) if condition} == changed[name]
        assert drawn(p, name) == expected(p, name)
    assert {one["seed"] for one in rows(p)}.isdisjoint(one["seed"] for one in rows(p, "desk-rate-2"))


def test_bd20_the_searchs_cap_on_runs_is_not_a_rates(tmp_path: Path) -> None:
    """BD.20. A rate of 50 draws finishes under a cap of 20 runs on the search."""
    p = project(tmp_path, search={"runs": 20, "control_repeats": 1, "cases_per_condition": 1})
    measured(p)
    assert len(rows(p)) == 50


def test_bd20_each_rate_spends_from_its_own_cap_in_dollars(tmp_path: Path) -> None:
    """BD.20. 50 runs cost $0.05. Under a cap of $0.06 one rate fits and a second made after it fits too; under $0.03
    a rate stops before it passes the cap and goes on when the cap is raised."""
    prices = {"input_per_million": 1.0, "output_per_million": 0.0}
    p = project(tmp_path / "fits", cases(2, tokens=[1000, 0]), limits={"dollars": 0.06, **prices})
    measured(p)
    measured(p, "--again", "--yes")
    assert len(rows(p)) == len(rows(p, "desk-rate-2")) == 50

    small = project(tmp_path / "small", cases(2, tokens=[1000, 0]), limits={"dollars": 0.03, **prices})
    ran = rate(small, "--yes")
    kept = len(rows(small))
    assert ran.exit == 3 and 28 <= kept <= 30, ran
    assert said(ran)[0].startswith(f"stopped  {RATE} stopped at {kept} of 50 draws (")
    assert nexts(ran)[-1] == f"poisson-break rate --hunt {RATE} --yes"
    raised = small.settings.read_text(encoding="utf-8").replace('"dollars" = 0.03', '"dollars" = 0.06')
    small.write(raised)
    measured(small)
    assert len(rows(small)) == 50


def test_bd20_a_rate_stops_at_its_cap_in_hours(tmp_path: Path) -> None:
    """BD.20. Runs of a twentieth of a second under a cap of half a second in all."""
    p = project(tmp_path, cases(2, nap=0.05), limits={"hours": 0.5 / 3600})
    ran = rate(p, "--yes")
    assert ran.exit == 3 and 1 <= len(rows(p)) < 50, ran
    assert about(p)["state"] == "unfinished"


@pytest.mark.parametrize("words", [("--yes",), ("--again", "--yes")], ids=["rate", "again"])
def test_bd41_the_first_rate_is_numbered_one(tmp_path: Path, words: tuple[str, ...]) -> None:
    """BD.41's last clause: with no rate on disk, asking for a new one makes the first."""
    p = project(tmp_path)
    write_mix(p, {"no change": "1"})
    ran = measured(p, *words)
    assert about(p)["number"] == 1 and AGAIN not in nexts(ran)
