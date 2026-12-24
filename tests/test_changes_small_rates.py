"""A rate is named the way it can be read back, however small it is.

Python writes a number under 0.0001 with an exponent, `1e-05`, and a condition's name takes no exponent. So a rate that
small, which `parse` takes, was given a name `parse` refuses, and a finding made under it could not be replayed. The
rates tried here run down to the smallest number a float holds.
"""

from __future__ import annotations

import math
import random
import sys

import pytest

from poisson_break.changes import applies, name, parse

SMALLEST = math.ulp(0.0)
EDGES = (SMALLEST, 2 * SMALLEST, sys.float_info.min, math.nextafter(sys.float_info.min, 0.0), 1e-300, 1e-05,
         math.nextafter(1e-04, 0.0), 1e-04, math.nextafter(1e-04, 1.0), 0.1, 0.3, 1 / 3, 0.5,
         math.nextafter(1.0, 0.0), 1.0)


def rates() -> list[float]:
    """The edges, and many rates of every size from the smallest up."""
    drawn = random.Random(20261223)
    spread = [math.ldexp(drawn.uniform(0.5, 1.0), drawn.randint(-1073, 0)) for _ in range(4000)]
    return [*EDGES, *spread, *(drawn.random() or 1.0 for _ in range(1000))]


def written(rate: float) -> str:
    """The rate as someone writes it into a name: every digit it has, and no exponent."""
    return format(rate, ".1100f").rstrip("0").rstrip(".")


def test_every_rate_that_is_read_is_named_in_a_form_that_is_read_back_to_the_same_change() -> None:
    for rate in rates():
        read = parse(f"tool:a~{written(rate)}=error")
        named = name(read)
        assert float(named.removeprefix("tool:a~").removesuffix("=error")) == rate
        assert parse(named) == read, named
        assert name(parse(named)) == named


@pytest.mark.parametrize(("text", "named"), [
    ("tool:a~0.00001=error", "tool:a~0.00001=error"),
    ("tool:a~0.000010=error", "tool:a~0.00001=error"),
    ("tool:a~.0000125=error", "tool:a~0.0000125=error"),
    ("tool:a~0.00000000000000000001=error", "tool:a~0.00000000000000000001=error"),
])
def test_a_small_rate_is_written_out(text: str, named: str) -> None:
    assert name(parse(text)) == named


def test_a_name_that_was_read_back_before_is_the_name_it_was() -> None:
    """Python's own shortest writing of the number, wherever that has no exponent."""
    for rate in rates():
        text = repr(rate)
        if "e" in text:
            continue
        assert name(parse(f"tool:a~{text}=error")) == f"tool:a~{text.removesuffix('.0')}=error"


def test_a_small_rate_draws_as_the_number_it_is() -> None:
    change = parse(f"tool:a~{written(SMALLEST)}=error").changes[0]
    assert not any(applies(change, seed=seed, tool="a", call=1) for seed in range(100))
    half = parse("tool:a~0.00005=error").changes[0]
    assert sum(applies(half, seed=seed, tool="a", call=1) for seed in range(200_000)) in range(1, 40)
