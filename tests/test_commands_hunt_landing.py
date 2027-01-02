"""`hunt` says for each candidate in how many of its runs the change reached the agent.

The column `landed` stands between `failed` and `kind`, and counts the runs `failed` counts: the candidate's shrink runs,
or its search runs where it has none. A run that was not counted is in `failed`'s number, as it was in Break 0.3.11, and
not in `landed`'s. The two hunts here are scripted, so a candidate's search runs and its shrink runs differ in what
landed and in what counted.
"""

from __future__ import annotations

from pathlib import Path

from tests.commands_support import cli, json_document
from tests.landing_support import FIRST, HUNT, INVOICE, SECOND, THIRD, TWO, by_number, desk_project, play, result_lines
from tests.landing_support import counts as in_store

STRATEGY = {"strategy": "tests.landing_targets:Listed", "control_repeats": 2}


def test_the_column_counts_the_runs_the_failed_column_counts_less_those_not_counted(tmp_path: Path) -> None:
    proj = desk_project(tmp_path, orders=4, search={**STRATEGY, "cases_per_condition": 4})
    proj.env["BREAK_TEST_PROPOSES"] = f"{TWO}\n{THIRD}"
    ran = play(proj, ("hunt", "--yes", "--name", HUNT), ["oi."] * 8,
               ["ioox"] * 3 + ["oox"],  # the pair in the search: 4 of 4 failed, both changes in 3 of 4
               ["oox"] * 4,  # one change in the search and in no shrinking: it landed in none
               ["ioox", "ioo.", "ox", "ioo?"],  # the pair again as it is shrunk: 3 counted, 2 landed, 2 of 4 failed
               ["i."] * 4, ["oo."] * 4)  # and each of its changes alone, which does not fail
    machine = play(proj, ("hunt", "--yes", "--hunt", HUNT, "--json"))

    assert in_store(proj, "search", TWO)["landed"] == 3 and in_store(proj, "search", TWO)["runs"] == 4
    lines = result_lines(ran)
    table = [line for line in lines if line.split()[:1] in (["condition"], ["1"], ["2"])]
    assert table == [
        f"     {'condition'.ljust(len(TWO))}  failed                         landed     kind",
        f"  1  {THIRD.ljust(len(TWO))}  4 of 4 failed                  in 0 of 4  failed",
        f"  2  {TWO}  2 of 3 failed · 1 not counted  in 2 of 3  failed"], ran
    document = json_document(machine)
    assert (ran.exit, machine.exit, document["verdict"]) == (0, 0, "found")
    shrunk, searched = in_store(proj, "shrink", TWO), in_store(proj, "search", THIRD)
    assert (shrunk["runs"], shrunk["landed"], shrunk["not_counted"]) == (3, 2, 1)
    assert by_number(document)[2] == {"number": 2, "condition": TWO, "failed": 2, "runs": 4, "not_counted": 1, "kind": "failed",
                                      "landing": shrunk}
    assert by_number(document)[1] == {"number": 1, "condition": THIRD, "failed": 4, "runs": 4, "kind": "failed",
                                      "landing": searched}


def test_a_candidate_with_no_counted_run_has_an_empty_cell(tmp_path: Path) -> None:
    proj = desk_project(tmp_path, orders=2, search={**STRATEGY, "cases_per_condition": 2})
    proj.env["BREAK_TEST_PROPOSES"] = f"{TWO}\n{FIRST}"
    ran = play(proj, ("hunt", "--yes", "--name", HUNT), ["oi."] * 4, ["ioox"] * 2, ["ox"] * 2,
               ["ioo?"] * 2, ["i."] * 2, ["oo."] * 2)
    listed = by_number(json_document(cli(proj, "hunt", "--yes", "--hunt", HUNT, "--json")))
    table = [line for line in result_lines(ran) if line.split()[:1] in (["condition"], ["1"], ["2"])]
    assert table == [
        f"     {'condition'.ljust(len(TWO))}  failed                         landed     kind",
        f"  1  {FIRST.ljust(len(TWO))}  2 of 2 failed                  in 2 of 2  failed",
        f"  2  {TWO}  0 of 0 failed · 2 not counted             none"], ran
    assert (listed[1]["condition"], listed[2]["condition"]) == (FIRST, TWO)
    assert listed[2]["landing"] == {"runs": 0, "landed": 0, "not_counted": 2, "changes": [
        {"change": INVOICE, "landed": 0}, {"change": SECOND, "landed": 0}]}
