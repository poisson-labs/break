"""A rate that has ended is shown from what its folder holds, and a rate file that is not whole is refused.

- An ended rate is shown whatever the agent's code or `[vary]` have become since: the stored result, the same exit
  code, nothing run and nothing written. Where the settings as they are cannot be read as a mix, there is no note
  about the mix, since Break cannot tell whether it moved.
- No note names a command that would be refused: `rate --again` is named only where it would make a rate.
- A `rate.json` whose `result` is not whole is refused in one line, by `rate` and by `rate --hunt`; `rate --again`
  leaves it as it is and makes a new rate. A rate not finished holds no result at all.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import Project, Ran, files_under, hunt_names, json_document, nexts, notes, refused_once
from tests.rate_support import AGAIN, RATE, about, measured, project, rate, said, script, settings

SECOND = "desk-rate-2"


def ended(tmp_path: Path, **made: Any) -> tuple[Project, Ran]:
    """A project whose one rate has ended with a rate, and what `rate` printed as it ended."""
    p = project(tmp_path, **made)
    script(p, failed=list(range(1, 11)))
    return p, measured(p)


# ---------------------------------------------------------------------------
# shown whatever the agent or the settings have become
# ---------------------------------------------------------------------------


GONE: dict[str, Callable[[Project], None]] = {
    "the agent's module is gone": lambda p: p.write(settings(entry="tests.no_such_module:desk")),
    "the agent's function is gone": lambda p: p.write(settings(entry="tests.rate_targets:nobody")),
    "the agent is gone and the draws moved": lambda p: p.write(settings(entry="tests.no_such_module:desk", draws=80)),
}


@pytest.mark.parametrize("words", [(), ("--hunt", RATE)], ids=["the last rate", "the rate named"])
@pytest.mark.parametrize("move", GONE.values(), ids=GONE.keys())
def test_an_ended_rate_is_shown_while_the_agent_does_not_load(tmp_path: Path, move: Callable[[Project], None],
                                                             words: tuple[str, ...]) -> None:
    p, first = ended(tmp_path)
    move(p)
    left = files_under(p.hunts)
    ran = rate(p, *words)
    assert ran.exit == 0 and said(ran) == said(first), ran
    assert notes(ran) == []
    assert files_under(p.hunts) == left and len(p.runs()) == 50

    held = json_document(rate(p, *words, "--json"))
    assert (held["verdict"], held["hunt"], held["state"], held["notes"]) == ("measured", RATE, "finished", [])
    assert held["result"] == about(p)["result"]


def test_a_rate_that_ended_with_no_rate_is_shown_while_the_agent_does_not_load(tmp_path: Path) -> None:
    p = project(tmp_path)
    script(p, lost=list(range(1, 7)))
    first = measured(p, code=3)
    p.write(settings(entry="tests.no_such_module:desk"))
    ran = rate(p)
    assert ran.exit == 3 and said(ran) == said(first), ran
    assert notes(ran) == []


def test_a_new_rate_is_still_refused_while_the_agent_does_not_load(tmp_path: Path) -> None:
    """Showing is all that needs no agent: a new rate does, and says so."""
    p, _ = ended(tmp_path)
    p.write(settings(entry="tests.no_such_module:desk"))
    ran = rate(p, "--again", "--yes")
    assert "tests.no_such_module:desk" in refused_once(ran, 1)
    assert hunt_names(p) == [RATE]


# ---------------------------------------------------------------------------
# no note names a command that would be refused
# ---------------------------------------------------------------------------


def _nothing_to_vary(p: Project) -> None:
    p.write(settings(mix=None, vary={"tools": [], "inputs": []}))


def _cases_gone(p: Project) -> None:
    p.write(settings(draws=80))
    (p.folder / "cases.jsonl").unlink()


def _mix_moved_and_agent_loads(p: Project) -> None:
    p.write(settings(draws=80))


#: What moved since the rate ended, and whether `rate --again` would then make a rate.
SINCE: dict[str, tuple[Callable[[Project], None], bool]] = {
    "nothing left to vary and no mix named": (_nothing_to_vary, False),
    "the draws moved and the case file is gone": (_cases_gone, False),
    "the draws moved": (_mix_moved_and_agent_loads, True),
}


@pytest.mark.parametrize("move, works", SINCE.values(), ids=SINCE.keys())
def test_a_note_names_rate_again_only_where_it_would_make_a_rate(tmp_path: Path, move: Callable[[Project], None],
                                                                works: bool) -> None:
    p, first = ended(tmp_path)
    move(p)
    ran = rate(p)
    assert ran.exit == 0 and said(ran) == said(first), ran
    told = notes(ran)
    assert len(told) == 1 and RATE in told[0], ran
    assert (AGAIN in told[0]) == works, told
    assert nexts(ran) == ["poisson-break hunt"]
    again = rate(p, "--again", "--dry-run")
    assert (again.exit == 0) == works, again


def test_with_nothing_left_to_vary_the_note_says_so(tmp_path: Path) -> None:
    p, _ = ended(tmp_path)
    ident = about(p)["distribution"][:12]
    _nothing_to_vary(p)
    assert notes(rate(p)) == [f"note: break.toml now lets Break change nothing, so it gives no mix. {RATE} ran "
                              f"under its own: the mix {ident}, 50 draws."]


# ---------------------------------------------------------------------------
# a rate file that is not whole
# ---------------------------------------------------------------------------


def _result(change: Callable[[dict[str, Any]], Any]) -> Callable[[dict[str, Any]], None]:
    def damage(held: dict[str, Any]) -> None:
        swapped = change(held["result"])
        if swapped is not None:
            held["result"] = swapped
    return damage


def _drop(*path: str) -> Callable[[dict[str, Any]], None]:
    def change(result: dict[str, Any]) -> None:
        at = result
        for key in path[:-1]:
            at = at[key]
        del at[path[-1]]
    return _result(change)


def _put(value: Any, *path: str) -> Callable[[dict[str, Any]], None]:
    def change(result: dict[str, Any]) -> None:
        at = result
        for key in path[:-1]:
            at = at[key]
        at[path[-1]] = value
    return _result(change)


NOT_WHOLE: dict[str, Callable[[dict[str, Any]], None]] = {
    "an empty result": _result(lambda result: {}),
    "a result that is a list": _result(lambda result: [result]),
    "no sentence": _drop("sentence"),
    "a sentence that is a number": _put(7, "sentence"),
    "no count of the runs that failed": _drop("failed"),
    "counted runs that are text": _put("200", "counted"),
    "a range with no lower end": _drop("low"),
    "a range that is text": _put("a few", "low"),
    "no counts": _drop("counts"),
    "counts that are text": _put("many", "counts"),
    "no count of runs not counted": _drop("not_counted"),
    "no count of the runs with a change": _drop("counts", "changed"),
    "one count of those missing": _drop("counts", "changed", "landed_failed"),
    "a count that is text": _put("12", "counts", "changed", "runs"),
    "a count below nought": _put(-1, "counts", "changed", "failed"),
    "no count of answers given": _drop("counts", "changed", "given"),
    "no row for no change": _drop("counts", "no_change"),
    "a row for no change with no runs": _put({"failed": 0}, "counts", "no_change"),
    "kinds that are a list": _put(["task"], "counts", "kinds"),
    "a kind counted in text": _put({"task": "3"}, "counts", "kinds"),
    "no list of the conditions of several changes": _drop("counts", "several"),
    "a condition of two changes with one count": _put(
        [{"condition": "input:typos + tool:lookup_order#1=error", "runs": 3, "landed": [3]}], "counts", "several"),
    "a condition of several changes with no name": _put([{"runs": 3, "landed": [3, 3]}], "counts", "several"),
}


def damaged(p: Project, damage: Callable[[dict[str, Any]], None]) -> None:
    held = about(p)
    damage(held)
    (p.hunt(RATE) / "rate.json").write_text(json.dumps(held), encoding="utf-8")


@pytest.mark.parametrize("damage", NOT_WHOLE.values(), ids=NOT_WHOLE.keys())
def test_an_ended_rate_whose_result_is_not_whole_is_refused_in_one_line(
        tmp_path: Path, damage: Callable[[dict[str, Any]], None]) -> None:
    p, _ = ended(tmp_path)
    damaged(p, damage)
    left = files_under(p.hunts)
    line = f'error: the rate "{RATE}" could not be read from its rate.json (ValueError: it is not as Break writes it)'
    for words, then in (((), AGAIN), (("--hunt", RATE), "poisson-break rate"), (("--json",), AGAIN)):
        ran = rate(p, *words)
        assert refused_once(ran, 1) == line and nexts(ran) == [then]
    assert files_under(p.hunts) == left


#: A part of a rate's `hunt.json` that `rate` reads: the keys that lead to it, and what stands there.
ODD: dict[str, tuple[tuple[str | int, ...], Any]] = {
    "no target": (("settings", "target"), None),
    "a target with no kind": (("settings", "target", "kind"), None),
    "a target whose entry is a list": (("settings", "target", "entry"), []),
    "a case that is a list": (("cases", 0), []),
    "no mix": (("distribution",), None),
    "a mix with no id": (("distribution", "id"), None),
    "a mix whose file is a list": (("distribution", "file"), []),
    "a mix that is text": (("distribution",), "x"),
    "a mix with no total": (("distribution", "total"), None),
    "a mix whose total is no number": (("distribution", "total"), "x"),
    "a mix of no entries": (("distribution", "entries"), []),
    "a mix whose entries are a table": (("distribution", "entries"), {}),
    "an entry that is text": (("distribution", "entries", 0), "x"),
    "an entry with no condition": (("distribution", "entries", 0, "condition"), None),
    "an entry with no weight": (("distribution", "entries", 0, "weight"), None),
    "an entry whose weight is no number": (("distribution", "entries", 0, "weight"), "x"),
    "an entry with another weight": (("distribution", "entries", 0, "weight"), "77"),
}


@pytest.mark.parametrize(("keys", "held"), ODD.values(), ids=ODD.keys())
def test_a_rate_whose_hunt_json_is_not_as_written_is_one_plain_line(
        tmp_path: Path, keys: tuple[str | int, ...], held: Any) -> None:
    p, _ = ended(tmp_path)
    path = p.hunt(RATE) / "hunt.json"
    whole = json.loads(path.read_text(encoding="utf-8"))
    at: Any = whole
    for key in keys[:-1]:
        at = at[key]
    at[keys[-1]] = held
    path.write_text(json.dumps(whole), encoding="utf-8")
    left = files_under(p.hunts)
    part = ".".join(map(str, keys[:2] if keys[0] == "settings" else keys[:1]))
    for words in ((), ("--hunt", RATE), ("--dry-run",)):
        assert refused_once(rate(p, *words), 1) == (
            f'error: "{p.hunt(RATE) / "hunt.json"}" could not be read: its {part} is not as Break writes it')
    assert files_under(p.hunts) == left


def test_a_rate_whose_hunt_json_is_not_text_is_named_and_none_of_it_is_shown(tmp_path: Path) -> None:
    p, _ = ended(tmp_path)
    (p.hunt(RATE) / "hunt.json").write_bytes(b"\xff\xfe{}")
    assert refused_once(rate(p, "--hunt", RATE), 1) == (
        f'error: "{p.hunt(RATE) / "hunt.json"}" could not be read (it is not text in UTF-8)')


@pytest.mark.parametrize("held", [b"\xff\xfe{}", b"{", b"{}"], ids=["not text", "a broken line", "another schema"])
def test_the_only_rate_is_refused_where_its_hunt_json_cannot_be_read(tmp_path: Path, held: bytes) -> None:
    """A new rate is made beside it only where it is asked for: its runs are paid for again."""
    p, _ = ended(tmp_path)
    path = p.hunt(RATE) / "hunt.json"
    path.write_bytes(held)
    left = files_under(p.hunts)
    for words in ((), ("--dry-run",), ("--yes",), ("--json",)):
        ran = rate(p, *words)
        assert str(path) in refused_once(ran, 1) and nexts(ran) == [AGAIN], ran
    assert files_under(p.hunts) == left
    again = measured(p, "--again", "--yes")
    assert hunt_names(p) == [RATE, "desk-rate-2"] and path.read_bytes() == held
    assert any(str(path) in line and line.endswith(", so it is left as it is") for line in notes(again)), again
    assert rate(p).exit == 0


@pytest.mark.parametrize("result", ["x", {}, 0, []], ids=["text", "an empty table", "a number", "a list"])
def test_a_rate_not_finished_holds_no_result(tmp_path: Path, result: Any) -> None:
    p = project(tmp_path)
    script(p, stop=[31])
    measured(p, code=130)
    damaged(p, lambda held: held.update(result=result))
    left = files_under(p.hunts)
    ran = rate(p, "--yes")
    assert refused_once(ran, 1) == (f'error: the rate "{RATE}" could not be read from its rate.json (ValueError: it '
                                    "is not as Break writes it)")
    assert nexts(ran) == [AGAIN] and files_under(p.hunts) == left


def test_rate_again_leaves_a_rate_that_is_not_whole_and_makes_a_new_one(tmp_path: Path) -> None:
    p, _ = ended(tmp_path)
    damaged(p, NOT_WHOLE["an empty result"])
    left = files_under(p.hunts)
    ran = measured(p, "--again", "--yes")
    assert (f'note: the rate "{RATE}" could not be read from its rate.json (ValueError: it is not as Break writes it), so it is '
            "left as it is") in notes(ran)
    assert hunt_names(p) == [RATE, SECOND] and about(p, SECOND)["state"] == "finished"
    assert {path: text for path, text in files_under(p.hunts).items() if path.startswith(RATE + "/")} == left


def test_a_whole_result_of_every_shape_is_read(tmp_path: Path) -> None:
    """The other half: what Break writes is whole, with a condition of several changes and with no "no change"."""
    p = project(tmp_path, weights={"tool:lookup_order#1=error + tool:check_policy#1=timeout": "1",
                                   "tool:lookup_order#1=timeout": "1"})
    script(p, failed=list(range(1, 11)))
    first = measured(p)
    counts = about(p)["result"]["counts"]
    assert counts["no_change"] is None and len(counts["several"]) == 1
    ran = rate(p)
    assert ran.exit == 0 and said(ran) == said(first)
