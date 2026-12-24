"""The draw: which condition and which case the k-th run of a rate is made on.

Invariants held here:
- BD.9   Draw k, from 1, of rate n under a seed is one fixed condition and one fixed case. The first 20 draws of one mix
         are held for rate 1 and for rate 2.
- BD.10  A draw depends on nothing but the seed, the rate's number, its own number, the mix and the number of cases.
- BD.11  Over 1,000,000 draws every condition's share is within four standard errors of its weight over the total, and
         every case's of one twelfth. The seed is fixed, so the test cannot fail by chance: the largest of the 17
         distances is 1.77.
"""

from __future__ import annotations

import math
import random
from collections import Counter

import pytest

from tests.distribution_support import CASES, SEED, SHOP_REDUCED, SHOP_WEIGHTS, document, draws, module, planned, shop

FIRST_20 = {
    1: ([7, 9, 3, 5, 9, 0, 1, 5, 6, 4, 3, 5, 11, 6, 9, 10, 11, 5, 5, 4], {8: "input:typos"}),
    2: ([9, 6, 0, 9, 5, 7, 7, 1, 9, 4, 2, 10, 0, 9, 8, 11, 6, 0, 11, 9], {4: "tool:lookup_order#1=timeout"}),
}


@pytest.mark.parametrize("number", [1, 2])
def test_bd9_the_first_twenty_draws_are_held(number: int) -> None:
    places, changed = FIRST_20[number]
    held = [(changed.get(k, ""), place) for k, place in enumerate(places, start=1)]
    assert draws(shop(), 20, number=number) == held
    assert planned(shop(), 20, number=number) == held, "the runs a rate plans start at draw 1"


def test_bd10_a_draw_is_the_same_whatever_was_drawn_before_it() -> None:
    held, one = shop(), module().draw
    straight = draws(held, 200)
    order = list(range(1, 201))
    random.Random(3).shuffle(order)
    state = random.getstate()
    alone = {k: tuple(one(held, seed=SEED, number=1, k=k, cases=CASES)) for k in order}
    assert [alone[k] for k in range(1, 201)] == straight
    assert draws(held, 20) == straight[:20] and draws(held, 50, first=151) == straight[150:]
    assert random.getstate() == state


@pytest.mark.parametrize("count", [50, 51, 200, 1000])
def test_bd10_a_rate_makes_the_same_first_draws_however_many_it_plans(count: int) -> None:
    held = shop()
    assert planned(held, count) == draws(held, count)
    assert planned(held, count, number=2) == draws(held, count, number=2)


def test_bd10_a_draw_does_not_move_with_the_label_or_the_scale_of_the_weights() -> None:
    scaled = document({name: f"{float(weight) * 100:.0f}" for name, weight in SHOP_WEIGHTS.items()}, name="another")
    assert draws(scaled, 200) == draws(shop(), 200)


def test_bd11_a_million_draws_hold_to_the_weights_and_to_every_case_alike() -> None:
    made = 1_000_000
    conditions: Counter[str] = Counter()
    cases: Counter[int] = Counter()
    held, one = shop(), module().draw
    for k in range(1, made + 1):
        condition, case = one(held, seed=SEED, number=1, k=k, cases=CASES)
        conditions[condition] += 1
        cases[case] += 1
    total = sum(SHOP_REDUCED.values())
    shares = [(conditions[name], weight / total) for name, weight in SHOP_REDUCED.items()]
    shares += [(cases[place], 1 / CASES) for place in range(CASES)]
    away = [abs(count - made * p) / math.sqrt(made * p * (1 - p)) for count, p in shares]
    assert len(away) == 17 and set(conditions) == set(SHOP_REDUCED) and set(cases) == set(range(CASES))
    assert max(away) < 4
    assert round(max(away), 2) == 1.77
