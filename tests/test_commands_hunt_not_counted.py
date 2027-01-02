"""Runs of a hunt that were not counted are said wherever a hunt's counts are: nothing found, candidates, a stop, Ctrl-C.

A run in which a fault, a stand-in or the user's check failed is not counted, and nothing is known of how the agent would
have done in it. What is held, of a desk in which each of the three fails some runs (`tests/hunt_not_counted_targets.py`):

- the first line says how many runs were not counted, and a `not counted` row under it says it again, with a line for each
  stage and condition: how many of its runs, and why. The `control` and `search` rows say how many of theirs, and a
  condition is tried on the cases with a run that was counted;
- a share of runs that failed is of the runs that were counted, with the others beside it: a candidate's, and a case's in
  `findings`;
- a hunt shown again, from its store, says the same, and so does `findings`, which has the row and its lines;
- `--json` has `not_counted` with every stage and condition, as the store holds them, and `not_counted` beside the counts
  of a candidate, of one left out and of a case. In Python it is `Hunt.runs_not_counted()`;
- where every run was counted no such word is printed, and no such key is there.
"""

from __future__ import annotations

import json
import signal
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

from tests.commands_support import (
    CODES,
    SOUND,
    Project,
    child_env,
    cli,
    json_document,
    opened,
    out_lines,
    project,
    stored,
)
from tests.look_support import Ran
from tests.test_commands_none_counted import Desk, desk  # noqa: F401

ME = "tests.hunt_not_counted_targets"
FAILED_IN = "Break, a stand-in or your check failed in them"
CRACKED, ERROR = "tool:lookup_order#1=cracked", "tool:lookup_order#1=error"
FAULT, CHECK = 'the fault "cracked" raised KeyError', "your check raised ValueError"
STAND_IN = 'the stand-in for "send_note" raised ConnectionError'


def made(folder: Path, requests: list[str], faults: list[str], *, repeats: int = 1, each: int = 6, kept: int = 3,
         **limits: float) -> Project:
    return project(
        folder, [{"id": f"k{i}", "input": f"order {words}"} for i, words in enumerate(requests, 1)], entry=f"{ME}:desk",
        tools={"lookup_order": "read", "send_note": {"class": "write", "stand_in": f"{ME}:stand_in"}},
        fails={"own": f"{ME}:check"}, vary={"tools": faults}, confirm={"candidates": kept},
        search={"control_repeats": repeats, "cases_per_condition": each, "seed": 7},
        limits={"input_per_million": 1.0, "output_per_million": 1.0, **limits} if limits else None)


def result(ran: Ran) -> list[str]:
    """The result's lines, from its first one on, without the plan, what was not looked at and what was written."""
    lines = out_lines(ran)
    at = max(i for i, line in enumerate(lines) if line.startswith(("nothing found", "found  ", "stopped  ", "ok  ")))
    return [" ".join(line.split()) for line in lines[at:]
            if line and not line.lstrip().startswith(("not looked at", "wrote", "these are candidates"))]


def lost_in(proj: Project, *stages: str) -> list[dict[str, Any]]:
    """What the store holds of the runs that were not counted, read here through Prove's own store."""
    found = []
    for stage in stages:
        rows = stored(proj, "desk-1", stage)
        of = [(row["meta"]["poisson_break"]["condition"]["name"], row) for row in rows]
        listed = [{"stage": stage, "condition": name, "runs": sum(one == name for one, _ in of),
                   "not_counted": len(why), "why": dict(Counter(why))}
                  for name in {one for one, _ in of}
                  if (why := [row["error"] for one, row in of if one == name and row["outcome"] not in ("ok", "failed")])]
        found += sorted(listed, key=lambda one: (-one["not_counted"], one["condition"]))
    return found


def shown_again(proj: Project, first: list[str], *, code: int = 0) -> dict[str, Any]:
    """The same hunt asked for again: the same result, from its store, and its document, whose `not_counted` is what the
    store holds."""
    again = cli(proj, "hunt", "--hunt", "desk-1", "--yes")
    assert (again.exit, result(again)) == (code, first), again
    document = json_document(cli(proj, "hunt", "--hunt", "desk-1", "--yes", "--json"))
    assert document["not_counted"] == lost_in(proj, "control", "search")
    return document


def test_nothing_found_says_so(tmp_path: Path) -> None:
    """One condition on six cases, and one run of it that counted: it is not read as tried on six."""
    proj = made(tmp_path, ["", *["fault"] * 5], ["cracked"])
    lost = [f"not counted 5 runs: {FAILED_IN}", f"{CRACKED} 5 of 6 runs in the search stage: {FAULT}"]
    ran = cli(proj, "hunt", "--yes")
    first = result(ran)
    assert (ran.exit, first) == (0, [
        "nothing found no condition failed more than the control in 12 runs, 5 of them not counted",
        "control 6 runs · 0 failed (0.000)",
        "search 6 runs · 5 not counted · 1 condition tried on 1 case each",
        *lost]), ran
    document = shown_again(proj, first)
    assert document["sentence"] == first[0].removeprefix("nothing found ")
    assert document["not_counted"] == [
        {"stage": "search", "condition": CRACKED, "runs": 6, "not_counted": 5, "why": {FAULT: 5}}]
    assert (document["runs"], document["search"]) == (12, {"runs": 6, "conditions": 1})
    assert result(cli(proj, "findings")) == ["ok 0 findings in desk-1", *lost]
    assert json_document(cli(proj, "findings", "--json"))["not_counted"] == document["not_counted"]


def test_each_cause_is_named_in_its_stage(tmp_path: Path) -> None:
    """A fault, a stand-in and a check in one hunt, the most common of each condition first, beside what it cost."""
    proj = made(tmp_path, ["", "fault", "stand-in", "judge", "judge fault", ""], ["cracked"], dollars=1.0)
    lost = [f"not counted 7 runs: {FAILED_IN}",
            f"no change 3 of 6 runs in the control stage: {CHECK} in 2, {STAND_IN} in 1",
            f"{CRACKED} 4 of 6 runs in the search stage: {FAULT} in 2, {STAND_IN} in 1, {CHECK} in 1"]
    first = result(cli(proj, "hunt", "--yes"))
    assert first == [
        "nothing found no condition failed more than the control in 13 runs, 7 of them not counted "
        "(at least $0.013: 2 runs gave no token count)",
        "control 6 runs · 0 failed (0.000) · 3 not counted · $0.0010 a run",
        "search 7 runs · 4 not counted · 2 conditions tried, 1 on 2 cases each and 1 on 1 case each",
        *lost]
    shown_again(proj, first)
    assert result(cli(proj, "findings")) == ["ok 0 findings in desk-1", *lost]


def test_a_candidate_is_counted_over_the_runs_that_were(tmp_path: Path) -> None:
    proj = made(tmp_path, ["weak", "weak fault", "judge", "weak judge", "fault judge"], ["cracked", "error"], each=4)
    first = result(cli(proj, "hunt", "--yes"))
    assert first == [
        "found 1 candidate in 13 runs, 7 of them not counted",
        "control 5 runs · 0 failed (0.000) · 3 not counted",
        "search 8 runs · 4 not counted · 2 conditions tried, 1 on 3 cases each and 1 on 1 case each",
        f"not counted 7 runs: {FAILED_IN}",
        f"no change 3 of 5 runs in the control stage: {CHECK}",
        f"{CRACKED} 3 of 4 runs in the search stage: {CHECK} in 2, {FAULT} in 1",
        f"{ERROR} 1 of 4 runs in the search stage: {CHECK}",
        "condition failed landed kind",
        f"1 {ERROR} 3 of 3 failed · 1 not counted in 3 of 3 failed",
        "next: poisson-break confirm"]
    (one,) = shown_again(proj, first)["candidates"]
    assert (one["failed"], one["runs"], one["not_counted"]) == (3, 4, 1)


def test_past_three_conditions_the_others_are_counted_and_the_document_has_them_all(tmp_path: Path) -> None:
    """And a condition that is left out says of its runs what a candidate says."""
    proj = made(tmp_path, ["weak", "weak", "judge", "fault"], ["cracked", "error", "timeout"], each=3, kept=1)
    first = result(cli(proj, "hunt", "--yes"))
    assert first[0] == "found 1 candidate in 13 runs, 4 of them not counted"
    assert first[3:8] == [
        f"not counted 4 runs: {FAILED_IN}",
        f"no change 1 of 4 runs in the control stage: {CHECK}",
        f"{CRACKED} 1 of 3 runs in the search stage: {CHECK}",
        f"{ERROR} 1 of 3 runs in the search stage: {CHECK}",
        "1 more condition 1 run"]
    document = shown_again(proj, first)
    assert len(document["not_counted"]) == 4
    (out,) = document["left_out"]
    assert (out["failed"], out["runs"], out["not_counted"]) == (1, 3, 1)


def test_a_control_that_fails_whatever_is_changed(tmp_path: Path) -> None:
    """Every case is set aside, over the runs that were counted, and the line of `findings` for a case says which."""
    proj = made(tmp_path, ["sometimes stand-in"] * 3, ["error"], repeats=3, each=3)
    first = result(cli(proj, "hunt", "--yes"))
    assert first == [
        "nothing found the agent failed 6 of 9 runs, 3 of them not counted, with nothing changed, so there was nothing to "
        "compare",
        "control 9 runs · 6 failed (1.000) · 3 not counted · 3 cases fail every time, set aside: k1, k2, k3",
        "search 0 runs · 0 conditions tried",
        f"not counted 3 runs: {FAILED_IN}",
        f"no change 3 of 9 runs in the control stage: {STAND_IN}",
        "next: poisson-break doctor --run"]
    listed = json_document(cli(proj, "findings", "--json"))["control"]
    assert [(one["case"], one["failed"], one["runs"], one.get("not_counted", 0)) for one in listed] == [
        ("k1", 1, 3, 2), ("k2", 2, 3, 1), ("k3", 3, 3, 0)]
    shown = result(cli(proj, "findings"))
    assert shown[2:5] == ["k1 1 of 1 failed · 2 not counted failed set aside",
                          "k2 2 of 2 failed · 1 not counted failed set aside", "k3 3 of 3 failed failed set aside"]


def test_a_hunt_stopped_at_a_cap_says_so(tmp_path: Path) -> None:
    proj = made(tmp_path, ["", "fault", "judge", "", "", ""], ["cracked", "error"], dollars=0.0095)
    first = result(cli(proj, "hunt", "--yes"))
    assert first[0].startswith("stopped the next run could pass the cap of $0.0095") and first[1:4] == [
        f"not counted 3 runs: {FAILED_IN}",
        f"no change 1 of 6 runs in the control stage: {CHECK}",
        f"{CRACKED} 2 of 3 runs in the search stage: {FAULT} in 1, {CHECK} in 1"]
    shown_again(proj, first, code=CODES["stopped"])


def test_a_hunt_stopped_by_ctrl_c_says_so(tmp_path: Path) -> None:
    proj, marker = made(tmp_path, ["", "fault", "judge", "", "", ""], ["cracked"]), tmp_path / "held"
    process = subprocess.Popen([sys.executable, "-m", "poisson_break", "hunt", "--yes", "--json"], cwd=proj.folder,
                               env=child_env(proj, BREAK_TEST_HOLD_AT="9", BREAK_TEST_HOLD_FILE=str(marker)), text=True,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    deadline = time.monotonic() + 180
    while not marker.exists():
        assert process.poll() is None and time.monotonic() < deadline, process.communicate()
        time.sleep(0.01)
    process.send_signal(signal.SIGINT)
    out, err = process.communicate(timeout=120)
    document = json.loads(out)
    assert (process.returncode, document["sentence"]) == (CODES["interrupted"], "interrupted: kept 8 runs"), err
    assert document["not_counted"] == lost_in(proj, "control", "search") == [
        {"stage": "control", "condition": "", "runs": 6, "not_counted": 1, "why": {CHECK: 1}},
        {"stage": "search", "condition": CRACKED, "runs": 2, "not_counted": 1, "why": {FAULT: 1}}]


def test_one_run_of_the_shrink_stage(desk: Desk) -> None:  # noqa: F811
    """The last of the three stages, and one run, said as one; from Python, of a hunt opened again, the same."""
    desk.settings["search"]["strategy"] = "tests.test_commands_none_counted:ProposesThePair"
    desk.own_check(None)
    said = desk("hunt", "--name", "desk-1", broken=(12, 12))
    assert said.verdict.startswith("found  1 candidate in ") and said.verdict.endswith(" runs, 1 of them not counted"), said
    (one,) = lost_in(desk.made, "control", "search", "shrink")
    assert (one["stage"], one["not_counted"]) == ("shrink", 1)
    lines = [" ".join(line.split()) for line in said.out.splitlines()]
    assert lines[(at := lines.index("not counted 1 run: Break, a stand-in or your check failed in it")) + 1] == (
        f"{one['condition']} 1 of {one['runs']} runs in the shrink stage: {next(iter(one['why']))}"), (at, said)
    assert [{**lost, "why": dict(lost["why"])} for lost in _lost(desk)] == [one]


def _lost(desk: Desk) -> Any:  # noqa: F811
    return opened(desk.made, "desk-1").runs_not_counted()


def test_a_hunt_whose_runs_were_all_counted_has_no_such_word_and_no_such_key(desk: Desk) -> None:  # noqa: F811
    desk.made.write(case_list=SOUND)
    said = desk("hunt", "--name", "desk-1")
    assert said.code == 0 and "not counted" not in said.out + desk("findings", yes=False).out
    for words in (("hunt", "--hunt", "desk-1", "--yes", "--json"), ("findings", "--json")):
        assert "not_counted" not in json.loads(desk(*words, yes=False).out)
    assert _lost(desk) == ()
