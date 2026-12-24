"""What `hunt` shrinks a candidate to has failed at least once in its own runs.

The target here fails on one case, and only when both of its tools fail: a pair that fails once in its runs, whose two
changes alone never fail. One failure less one run is none, so a line of that alone would hand on a single change that
never failed, with the pair never tested by `confirm`.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest
from poisson_prove import Episode

from tests.commands_support import cases
from tests.commands_targets import FAILING, _note, check_policy, lookup_order
from tests.test_commands_none_counted import PAIR, Desk

SINGLES = tuple(PAIR.split(" + "))


def both_or_nothing(cfg: Mapping[str, Any], seed: int) -> Episode:
    """Fails on the case `k1` when both tools failed, and never otherwise."""
    _note("both_or_nothing", cfg, seed)
    failed = 0
    for tool in (lookup_order, check_policy):
        try:
            tool("q")
        except Exception:
            failed += 1
    lost = failed == 2 and cfg["id"] == "k1"
    return Episode(outcome=FAILING if lost else "done", t=0.0, horizon=1.0, meta={})


@pytest.fixture
def desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> Desk:
    return Desk(tmp_path, monkeypatch, capsys, cases(4), entry="tests.test_commands_shrink:both_or_nothing",
                search={"control_repeats": 3, "strategy": "tests.test_commands_none_counted:ProposesThePair",
                        "cases_per_condition": 4, "runs": 200})


def _document(desk: Desk, *words: str) -> dict[str, Any]:
    said = desk("hunt", *words, "--json")
    assert said.code == 0, said
    document: dict[str, Any] = json.JSONDecoder().raw_decode(said.out[said.out.rindex('{\n  "schema"'):])[0]
    return {**document, "made": said.runs}


def test_a_pair_that_failed_once_is_kept_where_neither_change_failed_alone(desk: Desk) -> None:
    document = _document(desk, "--name", "h")
    assert [(one["condition"], one["failed"]) for one in document["candidates"]] == [(PAIR, 1)], document
    written = json.loads((desk.made.hunt("h") / "candidates.json").read_text(encoding="utf-8"))
    assert [one["condition"] for one in written["candidates"]] == [PAIR], written


def test_a_hunt_that_ended_with_a_change_that_never_failed_opens_as_it_ended(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    """An earlier version kept such a change. Its hunt keeps the candidates it wrote, and the pair one was shrunk from
    is not said to have been left out."""
    from poisson_break import search

    shrink = search.shrink

    def earlier(condition: Any, *, failures: Callable[[Any], int], **rest: Any) -> Any:
        """The line of an earlier version, the count less one run however low: every count is one higher here."""
        return shrink(condition, failures=lambda smaller: failures(smaller) + 1, **rest)

    with monkeypatch.context() as was:
        was.setattr(search, "shrink", earlier)
        made = _document(desk, "--name", "h")
    (kept,) = made["candidates"]
    assert (kept["condition"] in SINGLES, kept["failed"]) == (True, 0), made
    again = _document(desk, "--hunt", "h")
    assert again["made"] == 0
    assert again["candidates"] == made["candidates"]
    assert again["left_out"] == made["left_out"] == []
