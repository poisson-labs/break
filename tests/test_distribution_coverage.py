"""How often the line a rate prints is true.

Invariants held here:
- BD.28  Worked out exactly, with no chance in it: over every true rate where the share can drop, the printed line is true
         at worst 0.9308 of the time at 50 draws, 0.9314 at 100 and 0.9331 at 200. And by 2,000 rates of 200 draws on an
         agent that fails 0.0049 of the time, at least 1,917 lines are true.
- BD.29  On an uneven mix, 2,000 rates of 200 draws give at least 1,823 true lines. A rate that drops a draw it has made
         before gives about 958.

The seeds are fixed, so a test gives the same count every time. Over the choice of the seeds, a right build fails BD.28's
count with chance 2.4e-62 and BD.29's with chance 6.1e-15.
"""

from __future__ import annotations

import math

import pytest

from tests.distribution_support import (
    SHOP_REDUCED,
    chance,
    planned,
    printed_ends,
    roll,
    shop,
    stated,
    true_as_printed,
    true_rate,
)

RATES, DRAWS, FIRST_SEED = 2000, 200, 20261221


def _share(first: int, last: int, draws: int, rate: float) -> float:
    """The chance that a count of failures is from `first` to `last`, by the binomial's own sum."""
    whole = math.lgamma(draws + 1)
    return math.fsum(math.exp(whole - math.lgamma(k + 1) - math.lgamma(draws - k + 1) + k * math.log(rate)
                              + (draws - k) * math.log1p(-rate)) for k in range(first, last + 1))


@pytest.mark.parametrize("draws, held", [(50, 0.9308), (100, 0.9314), (200, 0.9331)])
def test_bd28_the_line_is_true_at_worst_this_often(draws: int, held: float) -> None:
    mix = shop()
    ends = [printed_ends(stated(failed, draws, 0, draws, mix)) for failed in range(draws + 1)]
    lows, highs = [low for low, _ in ends], [high for _, high in ends]
    assert lows == sorted(lows) and highs == sorted(highs)
    # the share only drops just above a high end and just below a low one
    rates = {high + 1e-9 for high in highs if high < 1} | {low - 1e-9 for low in lows if low > 0}
    worst = min(_share(min(k for k in range(draws + 1) if highs[k] >= rate),
                       max(k for k in range(draws + 1) if lows[k] <= rate), draws, rate) for rate in rates)
    assert worst > 0.930
    assert round(worst, 4) == held


def test_bd28_the_line_is_true_for_an_agent_that_hardly_ever_fails() -> None:
    mix, truth, true = shop(), 0.0049, 0
    for seed in range(FIRST_SEED, FIRST_SEED + RATES):
        runs = planned(mix, DRAWS, seed=seed)
        failed = sum(roll(seed, k) < truth for k in range(1, len(runs) + 1))
        true += true_as_printed(printed_ends(stated(failed, len(runs), 0, len(runs), mix)), truth)
    assert true >= 1917


def test_bd29_the_line_is_true_on_an_uneven_mix_where_the_same_draw_comes_again() -> None:
    truth = true_rate(SHOP_REDUCED)
    assert round(truth, 6) == 0.134325
    mix, true = shop(), 0
    for seed in range(FIRST_SEED, FIRST_SEED + RATES):
        runs = planned(mix, DRAWS, seed=seed)
        failed = sum(roll(seed, k) < chance(condition, case) for k, (condition, case) in enumerate(runs, start=1))
        if failed < 5 and len(runs) - failed < 5:
            continue  # too few runs to state either end: not a true line
        true += true_as_printed(printed_ends(stated(failed, len(runs), 0, len(runs), mix)), truth)
    assert true >= 1823
