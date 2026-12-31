"""What a rate prints: the sentence, the counts under it, and the range from the rows it stored.

- BD.25  the range is Prove's, with every run not counted read as a pass, then as a failure
- BD.27  under Break's own mix the sentence says so, and three lines say what the rate is not
- BD.45  the counts, of counted runs only, by what was drawn and what landed
- BD.46  how many runs were given Break's changed answer, where the proxy's file says so
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import poisson_prove
import pytest
from poisson_prove.stats import wilson

from tests.distribution_support import planned
from tests.rate_support import (
    DEFAULT_CHANGES,
    RATE,
    SEED,
    WEIGHTS,
    about,
    cases,
    document_of,
    hunt_file,
    measured,
    percentages,
    project,
    rows,
    said,
    script,
    strip,
)

#: No hunt has looked for the failures yet.
NEXT = "next: poisson-break hunt"
LAST = ("  The range is Prove's Wilson interval. It holds for this mix and this case file, with each run starting "
        "clean.")
NOT_COUNTED = "Break, a stand-in or your check failed in them"
LOST = [50, 100, 150]


# ---------------------------------------------------------------------------
# the range, end to end
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("failed, shown, ending", [
    (14, "between", "the agent failed in 14 of 197 counted runs, with 3 of 200 not counted: a 95% range of 4.2% to 13.2%, "
                    "reading every run not counted as a pass, then as a failure."),
    (2, "at_most", "the agent failed in 2 of 197 counted runs, with 3 of 200 not counted: at most 5.8%, the top of the "
                   "95% range, reading every run not counted as a failure. Too few failures to give a rate."),
    (194, "at_least", "the agent failed in 194 of 197 counted runs, with 3 of 200 not counted: at least 93.6%, the bottom "
                      "of the 95% range, reading every run not counted as a pass. Too few passes to give a rate."),
])
def test_bd25_runs_not_counted_are_read_both_ways(tmp_path: Path, failed: int, shown: str, ending: str) -> None:
    """BD.25. 200 draws, 3 of them with no outcome. Each end is Prove's for its own reading of those 3, and the line is
    held to the letter. No single percentage is given, printed or stored."""
    p = project(tmp_path, draws=200, name="busy hours")
    script(p, lost=LOST, failed=[n for n in range(1, 201) if n not in LOST][:failed])
    ran = measured(p)
    ident = hunt_file(p)["distribution"]["id"][:12]
    sentence = f'Under the mix "busy hours" ({ident}), on 2 cases, {ending}'
    assert said(ran)[0] == f"measured  {sentence}"
    result = about(p)["result"]
    assert result["sentence"] == sentence
    assert (result["failed"], result["counted"], result["not_counted"], result["draws"]) == (failed, 197, 3, 200)
    assert (result["shown"], result["rate"]) == (shown, None)
    assert result["low"] == (wilson(failed, 200).lo if shown != "at_most" else None)
    assert result["high"] == (wilson(failed + 3, 200).hi if shown != "at_least" else None)
    assert (result["level"], result["method"], result["prove"]) == (0.95, "wilson", poisson_prove.__version__)
    assert len(rows(p)) == 200


def test_bd25_a_rate_with_every_run_counted_gives_one_percentage_and_its_range(tmp_path: Path) -> None:
    """BD.25's plain case: 14 of 200, 7.0%, 4.2% to 11.5%."""
    p = project(tmp_path, draws=200)
    script(p, failed=list(range(1, 15)))
    line = said(measured(p))[0]
    assert line.endswith("the agent failed in 14 of 200 runs: 7.0%, with a 95% range of 4.2% to 11.5%.")
    result = about(p)["result"]
    assert (result["shown"], result["rate"]) == ("between", 0.07)
    assert (result["low"], result["high"]) == (wilson(14, 200).lo, wilson(14, 200).hi)
    assert set(result) == {"failed", "counted", "not_counted", "draws", "shown", "rate", "low", "high", "level", "method",
                           "prove", "sentence", "counts"}


# ---------------------------------------------------------------------------
# Break's own mix
# ---------------------------------------------------------------------------


def test_bd27_breaks_own_mix_is_called_a_stress_mix_and_says_what_it_is_not(tmp_path: Path) -> None:
    """BD.27."""
    p = project(tmp_path, weights=None)
    script(p, failed=list(range(1, 11)))
    lines = said(measured(p))
    ident = hunt_file(p)["distribution"]["id"][:12]
    assert lines[0].startswith(f"measured  Under Break's stress mix of {DEFAULT_CHANGES} changes ({ident}), on 2 cases, ")
    for words in ("the mix", "this mix", "your mix"):
        assert words not in lines[0].lower()
    assert lines[1:] == [
        '  drawn "no change"  none: this mix has no "no change"',
        "  drawn a change     50 runs, 10 failed; the change landed in 50, and 10 of those failed",
        "  failures           failed 10",
        LAST,
        f"  This is not a failure rate for your users: each of the {DEFAULT_CHANGES} changes is equally likely here, and "
        '"no change" never happens.',
        "  The mix follows break.toml: list another tool or allow another call number and it is another mix with another "
        "id.",
        "  To get a rate for your traffic, declare your mix: [rate] mix in break.toml.",
        NEXT,
    ]


# ---------------------------------------------------------------------------
# the counts
# ---------------------------------------------------------------------------

PAIR = "input:typos + tool:lookup_order#2=error"
MANY = {"no change": "5", "input:reordered": "3", "tool:lookup_order#2=timeout": "2", PAIR: "4"}
#: One case of a single sentence, which no reordering changes, that looks up once; one of two sentences and two look-ups.
MANY_CASES = [{"id": "k1", "input": "Where is it?"}, {"id": "k2", "input": "Hello there. Where is it?", "lookups": 2}]


def counted_by_hand(held: list[dict[str, Any]]) -> dict[str, Any]:
    """The counts from the rows' own records, worked out here."""
    counted = [one for one in held if one["outcome"] is not None]
    clean = [one for one in counted if not one["record"]["condition"]["changes"]]
    changed = [one for one in counted if one["record"]["condition"]["changes"]]
    marks = {id(one): [change["applied"] for change in one["record"]["condition"]["changes"]] for one in changed}
    landed = [one for one in changed if all(marks[id(one)])]
    pairs = [one for one in changed if len(marks[id(one)]) == 2]
    kinds = Counter(one["record"]["failure"]["kind"] for one in counted if one["outcome"] == "failed")
    return {
        "no_change": {"runs": len(clean), "failed": sum(one["outcome"] == "failed" for one in clean)},
        "changed": {"runs": len(changed), "failed": sum(one["outcome"] == "failed" for one in changed),
                    "landed": len(landed), "landed_failed": sum(one["outcome"] == "failed" for one in landed),
                    "given": None},
        "several": [{"condition": PAIR, "runs": len(pairs), "landed": [sum(marks[id(one)][at] for one in pairs)
                                                                       for at in (0, 1)]}],
        "kinds": dict(sorted(kinds.items(), key=lambda one: (-one[1], one[0]))),
    }


def test_bd45_the_counts_are_of_counted_runs_by_what_was_drawn_and_what_landed(tmp_path: Path) -> None:
    """BD.45. 200 draws of a mix with an input change that sometimes changes nothing, a fault past the last look-up of
    one case, and a condition of two changes of which one often lands alone. An input change is landed
    only where its row says it was applied, as any other is. 3 runs are not counted, one of each sort
    of draw. Every number is worked out here from the rows' own records."""
    p = project(tmp_path, MANY_CASES, weights=MANY, draws=200, vary={"max_call": 2, "inputs": ["typos", "reordered"]})
    names = [name for name, _ in planned(document_of(MANY), 200, seed=SEED, cases=2)]
    lost = [names.index(name) + 1 for name in ("", "input:reordered", PAIR)]
    others = [n for n in range(1, 201) if n not in lost]
    script(p, lost=lost, failed=others[::9], crashed=others[4::40])
    ran = measured(p)
    held = rows(p)
    wanted = counted_by_hand(held)
    moved = [one for one in held if one["condition"] == "input:reordered" and one["outcome"] is not None]
    assert {one["record"]["condition"]["changes"][0]["applied"] for one in moved} == {True, False}
    pair = wanted["several"][0]
    assert pair["landed"][0] != pair["landed"][1] and wanted["changed"]["landed"] < wanted["changed"]["runs"]
    assert wanted["no_change"]["runs"] + wanted["changed"]["runs"] == 197
    assert set(wanted["kinds"]) == {"failed", "crashed"} and wanted["kinds"]["failed"] > wanted["kinds"]["crashed"]
    assert min(wanted["no_change"]["failed"], wanted["changed"]["landed_failed"]) > 0
    assert wanted["changed"]["landed_failed"] < wanted["changed"]["failed"]

    assert about(p)["result"]["counts"] == wanted
    assert list(about(p)["result"]["counts"]["kinds"]) == ["failed", "crashed"]
    clean, changed = wanted["no_change"], wanted["changed"]
    lines = said(ran)[1:]
    assert lines == [
        f'  drawn "no change"  {clean["runs"]} runs, {clean["failed"]} failed',
        f"  drawn a change     {changed['runs']} runs, {changed['failed']} failed; the change landed in "
        f"{changed['landed']}, and {changed['landed_failed']} of those failed",
        f"    {PAIR}  {pair['runs']} runs: input:typos landed in {pair['landed'][0]}, tool:lookup_order#2=error in "
        f"{pair['landed'][1]}",
        f"  failures           failed {wanted['kinds']['failed']}, crashed {wanted['kinds']['crashed']}",
        f"  not counted        3 runs: {NOT_COUNTED}",
        LAST,
        NEXT,
    ]
    assert percentages("\n".join(lines)) == []


def test_bd45_under_no_rate_nothing_is_said_about_a_range(tmp_path: Path) -> None:
    """BD.45. The counts stand, of the runs that were counted, and the line about the range is gone."""
    p = project(tmp_path)
    script(p, lost=[5, 6, 7, 8, 9, 10], failed=[1])
    lines = said(measured(p, code=3))
    counts = counted_by_hand(rows(p))
    assert counts["no_change"]["runs"] + counts["changed"]["runs"] == 4
    assert about(p)["result"]["counts"] == {**counts, "several": []}
    assert lines[1].startswith('  drawn "no change"  ') and lines[2].startswith("  drawn a change     ")
    assert lines[3:5] == ["  failures           failed 1", f"  not counted        6 runs: {NOT_COUNTED}"]
    assert "range" not in "\n".join(lines) and "Wilson" not in "\n".join(lines)


def test_bd45_one_run_is_written_as_one_run_and_none_as_none(tmp_path: Path) -> None:
    """BD.45. A mix whose change is drawn once in 50 under one seed, and not at all under another."""
    weights = {"no change": "60", "tool:lookup_order#1=error": "1"}
    held = document_of(weights)
    changed = {seed: sum(name != "" for name, _ in planned(held, 50, seed=seed, cases=2)) for seed in range(1, 60)}
    once, never = (next(seed for seed, count in changed.items() if count == wanted) for wanted in (1, 0))
    one = project(tmp_path / "once", weights=weights, search={"seed": once})
    draw = [name != "" for name, _ in planned(held, 50, seed=once, cases=2)].index(True) + 1
    script(one, lost=[1 if draw != 1 else 2])
    lines = said(measured(one))
    assert lines[2] == "  drawn a change     1 run, 0 failed; the change landed in 1, and 0 of those failed"
    assert lines[3:] == [f"  not counted        1 run: {NOT_COUNTED}", LAST, NEXT], "no failure, so no line of failures"

    none = project(tmp_path / "never", weights=weights, search={"seed": never})
    assert said(measured(none))[1:] == ['  drawn "no change"  50 runs, 0 failed', "  drawn a change     none", LAST, NEXT]
    assert about(none)["result"]["counts"]["no_change"] == {"runs": 50, "failed": 0}


# ---------------------------------------------------------------------------
# the proxy's file
# ---------------------------------------------------------------------------


def _execution(ident: str, *gave: str | None, mode: str = "hunt", sealed: bool = True) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = [{"exec": ident, "mode": mode, "n": n, "kind": "call", "gave": word}
                                   for n, word in enumerate(gave, 1)]
    return lines + ([{"exec": ident, "mode": mode, "kind": "seal", "sealed": "clean"}] if sealed else [])


#: What the file may hold of one run, and whether that run was given Break's changed answer.
WIRES: dict[str, tuple[list[dict[str, Any]], bool]] = {
    "given": (_execution("a", "fault"), True),
    "given on a later request": (_execution("b", "real", "fault", "nothing"), True),
    "real answers only": (_execution("c", "real", "real"), False),
    "nothing given": (_execution("d", "nothing"), False),
    "no request at all": (_execution("e"), False),
    "given, then run again without": (_execution("f", "fault") + _execution("g", "real"), False),
    "run again, and given then": (_execution("h", "real") + _execution("i", "fault"), True),
    "given in an execution never sealed": (_execution("j", "real") + _execution("k", "fault", sealed=False), False),
    "given in a replay": (_execution("l", "real") + _execution("m", "fault", mode="replay"), False),
}


def test_bd46_the_changed_answers_given_are_counted_from_the_last_sealed_execution(tmp_path: Path) -> None:
    """BD.46. One run of each sort whose change landed; and the same evidence on a run whose change did not land and on
    one that was not counted, which count for nothing."""
    weights = {"tool:lookup_order#2=error": "1"}
    case_list = [*cases(1), *cases(1, first=2, lookups=2)]
    p = project(tmp_path, case_list, weights=weights, vary={"max_call": 2})
    places = [place for _, place in planned(document_of(weights), 50, seed=SEED, cases=2)]
    landing = [n for n, place in enumerate(places, 1) if place == 1]
    missing = places.index(0) + 1
    wire = {str(n): lines for n, (lines, _) in zip(landing, WIRES.values(), strict=False)}
    given = sum(counts for _, counts in WIRES.values())
    lost = landing[len(WIRES)]
    script(p, lost=[lost], wire={**wire, str(missing): WIRES["given"][0], str(lost): WIRES["given"][0]})
    line = said(measured(p))[2]
    landed = len(landing) - 1
    assert line == (f"  drawn a change     49 runs, 0 failed; the change landed in {landed}, and 0 of those failed; "
                    f"Break's changed answer was given in {given}")
    assert about(p)["result"]["counts"]["changed"]["given"] == given == 3


def test_the_changed_answers_given_are_counted_where_one_change_of_several_landed(tmp_path: Path) -> None:
    """A condition of two changes, drawn on a case that looks its order up once and on one that looks it up twice. On
    the first the second change never lands, and the first does: Break's changed answer was given there too, so the
    run is counted as given, though it is not one where every change landed."""
    weights = {"tool:lookup_order#1=error + tool:lookup_order#2=timeout": "1"}
    case_list = [*cases(1), *cases(1, first=2, lookups=2)]
    p = project(tmp_path, case_list, weights=weights, vary={"max_call": 2})
    both = [place for _, place in planned(document_of(weights), 50, seed=SEED, cases=2)].count(1)
    assert 0 < both < 50
    script(p, wire={str(n): WIRES["given"][0] for n in range(1, 51)})
    lines = said(measured(p))
    assert lines[2] == (f"  drawn a change     50 runs, 0 failed; the change landed in {both}, and 0 of those failed; "
                        "Break's changed answer was given in 50")
    counts = about(p)["result"]["counts"]
    assert counts["changed"]["given"] == 50
    assert counts["several"] == [{"condition": "tool:lookup_order#1=error + tool:lookup_order#2=timeout", "runs": 50,
                                  "landed": [50, both]}]


def test_bd46_with_the_file_there_and_nothing_given_the_count_is_nought(tmp_path: Path) -> None:
    """BD.46. A count of nought is said; without the file the clause is left out and the count is `null`."""
    p = project(tmp_path, weights={"tool:lookup_order#1=error": "1"})
    script(p, wire={"1": WIRES["real answers only"][0]})
    assert said(measured(p))[2].endswith("; Break's changed answer was given in 0")
    assert about(p)["result"]["counts"]["changed"]["given"] == 0
    script(p)
    assert "changed answer" not in strip(measured(p, "--again", "--yes").out)
    assert about(p, "desk-rate-2")["result"]["counts"]["changed"]["given"] is None


def test_bd25_the_sentence_names_the_mix_in_every_shape(tmp_path: Path) -> None:
    """The sentence a finished rate prints names a mix with no label by its file, and one case as "1 case"."""
    p = project(tmp_path, cases(1))
    ident = document_of(WEIGHTS)["id"][:12]
    assert said(measured(p))[0] == (f'measured  Under the mix "mix.toml" ({ident}), on 1 case, the agent failed in 0 of '
                                    "50 runs: at most 7.2%, the top of the 95% range. Too few failures to give a rate.")
    assert hunt_file(p)["name"] == RATE
