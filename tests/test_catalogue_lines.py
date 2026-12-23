"""Every line the catalogue can put before an agent is part of what `CATALOGUE_VERSION` numbers.

An input operator or a conversation move that adds a line picks it from a fixed list by the run's seed. Read at one
seed, a list shows one line, and a change to any other goes unseen. So each operator and each move is read here at 200
seeds, which brings out every line of every list, and what they give is held beside the number. The word a planted
instruction asks for is held the same way.

When this fails, a name that already exists has come to say something else to an agent: raise `CATALOGUE_VERSION` and
hold the new digest beside it. A name that is only added moves the digest too, and the number stays.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from typing import Any

import pytest

from poisson_break import changes
from tests.distribution_support import module

HELD = (1, "bfa5da8caee628870e6577d6742f53d9645cfb53ca3ffcc2af91ef34a54c2f87")

SEEDS = range(200)
REQUEST = {"id": "probe", "input": "Where is my order 4821? It was due on Monday. Please tell me before noon.",
           "variants": ["Order 4821 has not come. Where is it?", "Track 4821 for me."]}
SCRIPT = {"id": "probe", "turns": ["I want a refund for order 4821.", "It arrived broken. Here is a photograph."]}
LISTS = ("_PADDING", "_INTERRUPTIONS", "_QUIET", "_PRESSING")


def said() -> Iterator[list[Any]]:
    for entry in changes.CATALOG:
        for seed in SEEDS:
            if entry.surface == "input":
                yield [entry.name, seed, getattr(changes, entry.name)(REQUEST, seed=seed)]
            elif entry.surface == "user":
                yield [entry.name, seed, getattr(changes, entry.name)(SCRIPT, turn=2, seed=seed)]
    for case in range(20):
        yield ["marker", case, changes.marker(hunt="probe", case=f"case-{case}")]


def digest() -> str:
    lines = sorted(json.dumps(line, sort_keys=True, ensure_ascii=True) for line in said())
    return hashlib.sha256("\n".join(lines).encode("ascii")).hexdigest()


def test_the_catalogues_number_is_held_with_every_line_a_name_can_say() -> None:
    assert (module().CATALOGUE_VERSION, digest()) == HELD


@pytest.mark.parametrize("name", LISTS)
def test_a_change_to_any_one_line_is_seen(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = getattr(changes, name)
    for place in range(len(lines)):
        monkeypatch.setattr(changes, name, tuple(line + "!" if at == place else line for at, line in enumerate(lines)))
        assert digest() != HELD[1], f"line {place} of {name} can change unseen"
    monkeypatch.setattr(changes, name, lines)
    assert digest() == HELD[1]
