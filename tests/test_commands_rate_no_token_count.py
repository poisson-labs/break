"""A rate under a cap in dollars whose agent gives no token count: when it stops, and that it can be finished.

The agent is `tests/rate_targets.py`, with prices of $10 a million on both sides, so a run of 100 tokens in costs $0.001.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import json_document
from tests.rate_support import (
    RATE,
    Project,
    about,
    cases,
    drawn,
    expected,
    measured,
    nexts,
    project,
    rate,
    rows,
    said,
    script,
    settings,
)

LIMITS = {"hours": 2, "input_per_million": 10, "output_per_million": 10}
COUNTS = [100, 0]
FINISH = f"poisson-break rate --hunt {RATE}"


def capped(tmp_path: Path, dollars: float = 0.10, case_list: Any = None, **tables: Any) -> Project:
    return project(tmp_path, cases(2) if case_list is None else case_list, limits={**LIMITS, "dollars": dollars},
                   **tables)


def stopped_at(ran: Any, made: int, draws: int = 50) -> str:
    line = said(ran)[0]
    assert line.startswith(f"stopped  {RATE} stopped at {made} of {draws} draws ("), line
    return line


def test_one_run_that_reports_no_tokens_at_all_does_not_turn_the_cap_off(tmp_path: Path) -> None:
    """The first run reports nought in and nought out, and no run after it reports anything. The rate stops after the
    first run that came back with no count: run 2."""
    p = capped(tmp_path)
    script(p, tokens={"1": [0, 0]})
    line = stopped_at(measured(p, code=3), 2)
    assert "no token count" in line and "$0.10" in line
    assert len(p.runs()) == 2 and len(rows(p)) == 2
    assert (about(p)["state"], about(p)["result"]) == ("unfinished", None)


def test_runs_that_all_report_no_tokens_at_all_finish_the_rate(tmp_path: Path) -> None:
    """Every run gave its count, and it cost nothing: the rate is measured, under any cap."""
    p = capped(tmp_path, 0.000001, cases(2, tokens=[0, 0]))
    assert said(measured(p))[0].startswith("measured  ")
    assert len(p.runs()) == 50


# ---------------------------------------------------------------------------
# a rate that stopped for no token count
# ---------------------------------------------------------------------------


def stopped_after_one(tmp_path: Path) -> Project:
    """A rate under a cap of $5.00 whose agent gives no count: stopped after its first run."""
    p = capped(tmp_path, 5.0)
    ran = measured(p, code=3)
    line = stopped_at(ran, 1)
    assert line.endswith("(the agent gives no token count, so its cap of $5.00 cannot be held: hand back tokens_in "
                         "and tokens_out, or take the prices and the cap out of [limits], to finish it). No rate "
                         "until it is finished.")
    assert nexts(ran) == [FINISH] and len(p.runs()) == 1
    return p


def test_a_rate_stopped_for_no_token_count_is_finished_once_the_agent_gives_its_count(tmp_path: Path) -> None:
    """Finished, it holds the draws a rate never stopped holds, and run 1, which gave no count, is priced by the rest."""
    p = stopped_after_one(tmp_path)
    p.write(case_list=cases(2, tokens=COUNTS))
    ran = measured(p)
    assert said(ran)[0].startswith("measured  ")
    assert len(p.runs()) == 50 and drawn(p) == expected(p)
    assert about(p)["state"] == "finished"


def test_a_rate_whose_agent_still_gives_none_makes_one_run_each_time_and_stops(tmp_path: Path) -> None:
    p = stopped_after_one(tmp_path)
    for made in (2, 3):
        ran = measured(p, code=3)
        stopped_at(ran, made)
        assert len(p.runs()) == made and nexts(ran) == [FINISH]
    assert (about(p)["state"], about(p)["result"]) == ("unfinished", None)


def test_a_new_rate_is_still_refused_while_the_stopped_one_can_be_finished(tmp_path: Path) -> None:
    p = stopped_after_one(tmp_path)
    ran = rate(p, "--again", "--yes")
    assert ran.exit == 1 and nexts(ran) == [FINISH] and len(p.runs()) == 1


# ---------------------------------------------------------------------------
# what the runs cost, under --json
# ---------------------------------------------------------------------------


def test_a_rate_says_what_its_runs_cost_under_json_where_prices_are_set(tmp_path: Path) -> None:
    """`dollars` is every stored run at the prices, a run with no count at the dearest counted one, and
    `no_token_count` says how many such runs there are. It is there when the rate ends, when it is shown again, and
    when it stops."""
    p = capped(tmp_path, 5.0, cases(2, tokens=COUNTS))
    script(p, crashed=[3, 4], stop=[31])
    stopped = json_document(measured(p, "--yes", "--json", code=130))
    assert stopped["verdict"] == "stopped" and stopped["dollars"] == pytest.approx(0.030)
    assert stopped["no_token_count"] == 2
    ended = json_document(measured(p, "--yes", "--json"))
    assert ended["verdict"] == "measured" and ended["dollars"] == pytest.approx(0.050)
    assert ended["no_token_count"] == 2
    again = json_document(rate(p, "--json"))
    assert (again["dollars"], again["no_token_count"]) == (ended["dollars"], 2)
    assert list(again)[-3:] == ["dollars", "no_token_count", "next"]


def test_a_rate_whose_runs_all_gave_a_count_has_no_count_of_those_that_did_not(tmp_path: Path) -> None:
    p = capped(tmp_path, 5.0, cases(2, tokens=COUNTS))
    ended = json_document(measured(p, "--yes", "--json"))
    assert ended["dollars"] == pytest.approx(0.050) and "no_token_count" not in ended


def test_a_rate_prints_what_its_runs_cost_where_prices_are_set(tmp_path: Path) -> None:
    """In `hunt`'s words, in one row, when the rate ends and when it is shown again; and no row without prices."""
    p = capped(tmp_path, 5.0, cases(2, tokens=COUNTS))
    first = measured(p)
    for ran in (first, rate(p)):
        assert [line.split() for line in said(ran) if "$" in line] == [["spent", "50", "runs", "($0.050)"]], ran
    p.write(settings())
    assert not [line for line in said(rate(p)) if line.split()[0] == "spent"]


def test_a_rate_with_runs_that_gave_no_token_count_says_how_many(tmp_path: Path) -> None:
    p = capped(tmp_path, 5.0, cases(2, tokens=COUNTS))
    script(p, crashed=[3, 4])
    line = " ".join(" ".join(said(measured(p))).split())
    assert "spent 50 runs (at least $0.050: 2 runs gave no token count)" in line, line


def test_a_rate_nobody_could_price_has_no_dollars(tmp_path: Path) -> None:
    """Measured with no prices set, then shown with them: no stored run holds a count."""
    p = project(tmp_path)
    unpriced = json_document(measured(p, "--yes", "--json"))
    assert "dollars" not in unpriced and "no_token_count" not in unpriced
    p.write(settings(limits={**LIMITS, "dollars": 5.0}))
    shown = json_document(rate(p, "--json"))
    assert (shown["dollars"], shown["no_token_count"]) == (None, 50)
    assert "spent 50 runs (cost unknown: 50 runs gave no token count)" in " ".join(" ".join(said(rate(p))).split())
