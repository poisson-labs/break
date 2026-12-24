"""A rate under a cap in dollars whose agent gives no token count: when it stops, and that it can be finished.

The agent is `tests/rate_targets.py`, with prices of $10 a million on both sides, so a run of 100 tokens in costs $0.001.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tests.rate_support import RATE, Project, about, cases, measured, nexts, project, rate, rows, said, script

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


__all__ = ["FINISH", "COUNTS", "nexts", "rate"]
