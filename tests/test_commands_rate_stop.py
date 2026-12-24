"""What stops a rate, what lets it go on, and what a rate that ended says when it is asked for again.

- BD.16  a rate that stopped prints no rate anywhere
- BD.18  settings that moved do not move a rate: it finishes, or is shown, under its own design, with a note
- BD.19  a rate that ended is shown again and runs nothing; a new one is numbered on
- BD.21  more than a tenth of the planned draws not counted ends the rate, judged over every time it was opened
- BD.41  a new rate is refused while the last can still be finished, and allowed when it cannot
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.commands_support import files_under, hunt_names, json_document, refused_once
from tests.rate_support import (
    AGAIN,
    RATE,
    WEIGHTS,
    Project,
    about,
    cases,
    document_of,
    drawn,
    expected,
    hunt_file,
    measured,
    nexts,
    notes,
    one_note,
    percentages,
    project,
    rate,
    rows,
    said,
    script,
    settings,
    strip,
    write_mix,
)

SECOND = "desk-rate-2"
FINISH = f"poisson-break rate --hunt {RATE}"


# ---------------------------------------------------------------------------
# a rate that stopped
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("why, code", [("stop", 130), ("unclassed", 3)], ids=["ctrl-c", "a tool nobody classed"])
def test_bd16_a_stopped_rate_gives_no_rate_on_any_surface(tmp_path: Path, why: str, code: int) -> None:
    """BD.16. Stopped at 40 of 50 draws with 12 failures stored: enough to work a rate out from, and none is given."""
    p = project(tmp_path)
    script(p, failed=list(range(1, 13)), **{why: [41]})
    ran = measured(p, code=code)
    line = said(ran)[0]
    assert line.startswith(f"stopped  {RATE} stopped at 40 of 50 draws (")
    assert line.endswith("). No rate until it is finished.")
    assert nexts(ran)[-1] == FINISH
    assert "failed" not in strip("\n".join(said(ran))) and percentages("\n".join(said(ran))) == []
    assert (about(p)["state"], about(p)["result"]) == ("unfinished", None)
    assert len(rows(p)) == 40


def test_bd16_a_stopped_rates_document_holds_no_result(tmp_path: Path) -> None:
    """BD.16. The same as one JSON document: the state is `unfinished` and the result `null`."""
    p = project(tmp_path)
    script(p, failed=list(range(1, 13)), stop=[41])
    ran = measured(p, "--yes", "--json", code=130)
    held = json_document(ran)
    assert (held["verdict"], held["state"], held["result"]) == ("stopped", "unfinished", None)
    assert held["next"] == [FINISH]
    assert percentages(ran.out) == []


# ---------------------------------------------------------------------------
# settings that moved
# ---------------------------------------------------------------------------


def _file_edited(p: Project) -> None:
    write_mix(p, {"no change": "1", "tool:check_policy#1=error": "1"})


def _other_file(p: Project) -> None:
    write_mix(p, {"no change": "1", "tool:check_policy#1=error": "1"}, file="other.toml")
    p.write(settings(mix="other.toml"))


def _more_draws(p: Project) -> None:
    p.write(settings(draws=60))


def _no_mix_named(p: Project) -> None:
    p.write(settings(mix=None))


MOVED: dict[str, Callable[[Project], None]] = {"the file's contents": _file_edited, "the file named": _other_file,
                                               "the draws": _more_draws, "the mix no longer named": _no_mix_named}


@pytest.mark.parametrize("move", MOVED.values(), ids=MOVED.keys())
def test_bd18_a_stopped_rate_finishes_under_its_own_design(tmp_path: Path, move: Callable[[Project], None]) -> None:
    """BD.18. The mix or the number of draws moves while a rate is stopped: it finishes under what it was made with,
    and one note says so."""
    p = project(tmp_path)
    script(p, stop=[21])
    measured(p, code=130)
    before = hunt_file(p)["distribution"]
    assert before == document_of(WEIGHTS)
    move(p)
    ran = measured(p)
    assert notes(ran).count(f"note: break.toml now gives another mix or another number of draws. {RATE} is finishing "
                            f"under its own: the mix {before['id'][:12]}, 50 draws.") == 1
    assert hunt_file(p)["distribution"] == before and about(p)["distribution"] == before["id"]
    assert about(p)["draws"] == len(rows(p)) == 50 and about(p)["state"] == "finished"
    assert drawn(p) == expected(p)
    assert hunt_names(p) == [RATE]


def test_bd18_breaks_own_mix_moves_with_the_tools_and_a_stopped_rate_does_not(tmp_path: Path) -> None:
    """BD.18. A tool added to the settings makes Break's own mix another one, with more changes. The rate goes on under
    the one it was made with."""
    p = project(tmp_path, weights=None)
    script(p, stop=[21])
    measured(p, code=130)
    before = hunt_file(p)["distribution"]
    p.write(settings(mix=None, tools={"lookup_order": "read", "check_policy": "read", "send_email": "read"}))
    ran = measured(p)
    assert one_note(ran, "break.toml now gives another mix").endswith(f"the mix {before['id'][:12]}, 50 draws.")
    assert hunt_file(p)["distribution"] == before and drawn(p) == expected(p)
    assert len(before["entries"]) == 6


@pytest.mark.parametrize("move", MOVED.values(), ids=MOVED.keys())
def test_bd18_an_ended_rate_is_shown_as_it_was_with_a_note(tmp_path: Path, move: Callable[[Project], None]) -> None:
    """BD.18. The same after the rate has ended: the stored result is printed, nothing runs, and the note says how to
    get a rate under the settings as they are now."""
    p = project(tmp_path)
    script(p, failed=list(range(1, 11)))
    first = measured(p)
    ident = hunt_file(p)["distribution"]["id"][:12]
    move(p)
    left = files_under(p.hunts)
    ran = measured(p, "--plain")
    assert said(ran) == said(first)
    assert notes(ran) == [f"note: break.toml now gives another mix or another number of draws than {RATE} ran under "
                          f"(the mix {ident}, 50 draws). For a rate under the settings as they are now: {AGAIN}"]
    assert files_under(p.hunts) == left and len(p.runs()) == 50


def test_bd18_settings_that_did_not_move_make_no_note(tmp_path: Path) -> None:
    """BD.18, the other half: a mix file written another way, with the same shares, is the same mix."""
    p = project(tmp_path)
    script(p, stop=[21])
    measured(p, code=130)
    write_mix(p, {"tool:lookup_order#1=timeout": "0.5", "tool:lookup_order#1=error": "1.5", "no change": "3"})
    assert not [text for text in notes(measured(p)) if "break.toml now gives" in text]
    assert notes(measured(p)) == []


# ---------------------------------------------------------------------------
# a rate that ended, asked for again
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("lost, code, word", [([], 0, "measured"), ([1, 2, 3, 4, 5, 6], 3, "no rate")],
                         ids=["measured", "no rate"])
def test_bd19_an_ended_rate_asked_again_runs_nothing_and_says_the_same(tmp_path: Path, lost: list[int], code: int,
                                                                  word: str) -> None:
    """BD.19. With no question and no `--yes`: the same lines, the same exit code, not a run and not a byte moved."""
    p = project(tmp_path)
    script(p, lost=lost, failed=list(range(10, 20)))
    first = measured(p, code=code)
    assert said(first)[0].startswith(word + "  ")
    left, made = files_under(p.hunts), len(p.runs())
    for words in ([], ["--hunt", RATE]):
        again = rate(p, *words)
        assert again.exit == code, again
        assert strip(again.out).splitlines() == said(first)
    assert files_under(p.hunts) == left and len(p.runs()) == made


def test_bd19_a_new_rate_is_numbered_on_and_names_the_ones_before_it(tmp_path: Path) -> None:
    """BD.19. Three rates of one agent: the first gives a rate, the second none, the third says how each ended, in a
    note and in `earlier`. Each has its own folder and files, and none is touched by the next."""
    p = project(tmp_path)
    script(p, failed=list(range(1, 11)), lost=list(range(51, 57)))
    measured(p)
    first = files_under(p.hunt(RATE))
    second = measured(p, "--again", "--yes", code=3)
    assert one_note(second, "1 earlier") == f"1 earlier rate of this target is on disk: {RATE} gave a rate."
    third = measured(p, "--again", "--yes", "--json")
    line = f"2 earlier rates of this target are on disk: {RATE} gave a rate, {SECOND} gave none."
    assert one_note(third, "2 earlier") == line
    held = json_document(third)
    assert held["earlier"] == [{"hunt": RATE, "state": "finished"}, {"hunt": SECOND, "state": "no_rate"}]
    assert held["notes"] == [line] and (held["hunt"], held["number"]) == ("desk-rate-3", 3)
    assert files_under(p.hunt(RATE)) == first
    assert hunt_names(p) == [RATE, SECOND, "desk-rate-3"]
    for number, name in enumerate(hunt_names(p), 1):
        assert about(p, name)["number"] == number and hunt_file(p, name)["name"] == name
        assert set(hunt_file(p, name)["arms"]) == {f"{name}-rate"}
    assert [one["draw"] for one in rows(p, "desk-rate-3")] == list(range(1, 51)), "no run of another rate is pooled"


# ---------------------------------------------------------------------------
# more than a tenth not counted
# ---------------------------------------------------------------------------


def test_bd21_twenty_of_two_hundred_not_counted_is_finished_and_gives_a_statement(tmp_path: Path) -> None:
    """BD.21. The first 20 runs are all not counted, so a rule judged on the runs so far would stop at the tenth."""
    p = project(tmp_path, draws=200)
    script(p, lost=list(range(1, 21)), failed=list(range(101, 131)))
    ran = measured(p)
    assert said(ran)[0].startswith("measured  ")
    held = about(p)
    assert (held["state"], held["result"]["counted"], held["result"]["not_counted"]) == ("finished", 180, 20)
    assert len(rows(p)) == 200


def test_bd21_the_twenty_first_run_not_counted_ends_the_rate_there(tmp_path: Path) -> None:
    """BD.21. The rate ends at the run that makes a rate impossible, with 140 of 200 draws made, and the sentence
    gives both numbers."""
    p = project(tmp_path, draws=200)
    script(p, lost=[*range(1, 21), 140], failed=list(range(30, 60)))
    ran = measured(p, code=3)
    ident = document_of(WEIGHTS)["id"][:12]
    assert said(ran)[0] == (f'no rate  Under the mix "mix.toml" ({ident}), on 2 cases, 21 of the 140 runs made were '
                            "not counted, more than a tenth of the 200 planned, so there is no rate. Break, a "
                            "stand-in or your check failed in them.")
    assert nexts(ran) == [AGAIN]
    held = about(p)
    assert held["state"] == "no_rate" and len(rows(p)) == len(p.runs()) == 140
    result = held["result"]
    assert (result["counted"], result["not_counted"], result["draws"]) == (119, 21, 200)
    assert [result[key] for key in ("shown", "rate", "low", "high", "level", "method")] == ["no_rate"] + [None] * 5
    assert percentages("\n".join(said(ran))) == []


def test_bd21_runs_not_counted_are_added_up_across_a_stop(tmp_path: Path) -> None:
    """BD.21. 11 not counted before a stop and 10 after it are 21: the rate ends at the tenth of the second opening."""
    p = project(tmp_path, draws=200)
    script(p, lost=[*range(1, 12), *range(101, 111)], stop=[61])
    measured(p, code=130)
    assert sum(one["outcome"] is None for one in rows(p)) == 11
    ran = measured(p, code=3)
    assert "21 of the 110 runs made were not counted" in said(ran)[0]
    assert about(p)["state"] == "no_rate" and len(rows(p)) == 110


# ---------------------------------------------------------------------------
# asking for a new rate, and a rate that cannot go on
# ---------------------------------------------------------------------------


def test_bd41_a_new_rate_is_refused_while_the_last_can_be_finished(tmp_path: Path) -> None:
    """BD.41. The refusal names the one to finish, and nothing is made or run."""
    p = project(tmp_path)
    script(p, stop=[31])
    measured(p, code=130)
    left, made = files_under(p.hunts), len(p.runs())
    ran = rate(p, "--again", "--yes")
    assert refused_once(ran, 1) == f"error: {RATE} is not finished (30 of 50 draws)"
    assert nexts(ran) == [FINISH]
    assert files_under(p.hunts) == left and len(p.runs()) == made
    measured(p)
    measured(p, "--again", "--yes")
    assert hunt_names(p) == [RATE, SECOND]


CANNOT: dict[str, tuple[Callable[[Project], None], tuple[str, ...]]] = {
    "another seed": (lambda p: p.write(settings(search={"seed": 77})), ("seed",)),
    "other cases": (lambda p: p.write(case_list=cases(2, first=2)), ('"k1"', '"k3"')),
    "another target": (lambda p: p.write(settings(entry="tests.rate_targets:night_desk")), ("tests.rate_targets:night_desk",)),
    "a tool of its mix now off": (
        lambda p: p.write(settings(tools={"lookup_order": "off", "check_policy": "read"},
                                   mix="late.toml")), ("lookup_order",)),
}


@pytest.mark.parametrize("move, words", CANNOT.values(), ids=CANNOT.keys())
def test_bd41_a_rate_that_cannot_go_on_is_refused_and_a_new_one_may_be_made(
        tmp_path: Path, move: Callable[[Project], None], words: tuple[str, ...]) -> None:
    """BD.41. A stopped rate that no longer fits its settings: a plain `rate` says which of them moved and changes
    nothing on disk; `--again` makes a new one, says first why the old one was left, and lists it as not finished."""
    p = project(tmp_path)
    write_mix(p, {"no change": "1", "tool:check_policy#1=error": "1"}, file="late.toml")
    script(p, stop=[31])
    measured(p, code=130)
    left = files_under(p.hunts)
    move(p)
    ran = rate(p, "--yes")
    line = refused_once(ran, 1)
    start = f"error: {RATE} cannot go on: "
    assert line.startswith(start) and nexts(ran) == [AGAIN]
    which = line.removeprefix(start).rstrip(".")
    assert all(word in which for word in words), which
    assert files_under(p.hunts) == left and len(p.runs()) == 30

    same = "tests.rate_targets:night_desk" not in words  # a rate of another target is no earlier rate of this one
    again = measured(p, "--again", "--yes", "--json")
    held = json_document(again)
    assert held["notes"][0] == f"{RATE} was left at 30 of 50 draws: {which}."
    assert one_note(again, f"{RATE} was left") == held["notes"][0]
    name = held["hunt"]
    assert name == (SECOND if same else "night-desk-rate-1") and about(p, name)["state"] == "finished"
    assert held["earlier"] == ([{"hunt": RATE, "state": "unfinished"}] if same else [])
    if same:
        assert held["notes"][1] == f"1 earlier rate of this target is on disk: {RATE} was not finished."
    assert {path: text for path, text in files_under(p.hunts).items() if path.startswith(RATE + "/")} == left


def test_a_rate_whose_mix_holds_a_range_cannot_go_on_once_max_call_ends_inside_it(tmp_path: Path) -> None:
    """A range of calls is held to `max_call` by its last call as well as its first: with `max_call` lowered into
    the range, a stopped rate is not finished on calls the settings now leave alone."""
    p = project(tmp_path, weights={"no change": "1", "tool:lookup_order#1-3=error": "1"}, vary={"max_call": 3})
    script(p, stop=[31])
    measured(p, code=130)
    left = files_under(p.hunts)
    p.write(settings(vary={"max_call": 2}))
    ran = rate(p, "--yes")
    assert refused_once(ran, 1) == (f'error: {RATE} cannot go on: its mix holds "tool:lookup_order#1-3=error", and '
                                    "call 3 is past the settings' max_call of 2")
    assert nexts(ran) == [AGAIN] and files_under(p.hunts) == left
