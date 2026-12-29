"""`replay` where the hunt's runs are not there, as in a fresh clone: `hunt.json` and the finding's file are enough.

It runs the first case of the finding's `flagged` list, or the one `--case` names, on the seed of that case's first run in
the finding's confirm arm, and says so in a line. The seed is held to the one in the store of the folder that hunted. Where
the runs are there, `replay` picks as it did: the first case with the most failures, on its first failed run's seed.

A pull request may add a case, which a gate takes, so `replay` takes it there too, where the finding's own cases are. In the
folder that hunted, cases other than the hunt's are refused as they were.

Where the runs are not there it counts what `recheck --fixed` counts as a failure: the words of `[fails]` now, those the
hunt had, and a run the agent itself ends as "failed". So the command a red gate prints shows the failure. In the folder that
hunted it goes by `[fails]` as it is now.
"""

from __future__ import annotations

import json
import shutil
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cli, json_document, nexts, refused_once, stored
from tests.fixed_support import (
    ALWAYS, CASES, FALLS_OVER, FIXED, agent, at, checkout, everywhere, gate, hunted, kept, numbered, orders, put, said_notes, swap,
    tool_file)

NOTE = "this folder holds none of the hunt's runs, so this is the first case Trace flagged, on its first seed"
NONE_FLAGGED = "this folder holds none of the hunt's runs, so this is the finding's first case on its first seed"


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """Two findings with their runs: an error breaks every order, and a timeout breaks 4823, but not in its first run."""
    desk = agent({"lookup_order": dict.fromkeys(("4821", "4822", "4823"), ALWAYS), "check_policy": {"4823": ALWAYS}},
                 tools=("lookup_order", "check_policy"))
    return hunted(tmp_path_factory.mktemp("made"), {"desk.py": desk, "tools.py": tool_file("lookup_order", "check_policy")},
                  findings=2, tools=at("lookup_order", "check_policy"), confirm={"repeats": 6})


def held(proj: Project, number: int) -> dict[str, Any]:
    return tomllib.loads((proj.hunt("desk-1") / "findings" / f"{number}.toml").read_text(encoding="utf-8"))


def seeds(proj: Project, number: int) -> dict[str, list[int]]:
    """Each case's seeds in the finding's confirm arm, in the order of its runs."""
    rows = sorted(stored(proj, "desk-1", f"confirm-{number}"), key=lambda row: row["replicate_index"])
    return {case: [int(row["seed"]) for row in rows if row["meta"]["poisson_break"]["case"] == case] for case in CASES}


def replayed(proj: Project, *words: str) -> tuple[dict[str, Any], list[str]]:
    ran = cli(proj, "replay", *words, "--json")
    assert ran.exit == CODES["done"], ran
    return json_document(ran), said_notes(ran)


@pytest.mark.parametrize("number", [1, 2])
def test_the_first_flagged_case_on_the_seed_it_had(made: Project, tmp_path: Path, number: int) -> None:
    clone = checkout(made, tmp_path / "clone")
    before = kept(clone)
    doc, said = replayed(clone, str(number))
    flagged = held(made, number)["flagged"]
    assert flagged, "Trace names the cases that differ at six runs of each"
    assert (doc["case"], doc["seed"]) == (flagged[0], seeds(made, number)[flagged[0]][0]), doc
    assert doc["verdict"] == "failed" and said == [NOTE], (doc, said)
    assert kept(clone) == before and len(clone.runs()) == 1, "one run, and nothing stored"


def test_the_seed_is_the_arm_s_own(made: Project) -> None:
    """What the test above rests on: two findings, and two cases, start on seeds that differ."""
    first = [seeds(made, number)[case][0] for number in (1, 2) for case in CASES]
    assert len(set(first)) == 6


@pytest.mark.parametrize("case", CASES)
def test_the_case_named(made: Project, tmp_path: Path, case: str) -> None:
    clone = checkout(made, tmp_path / "clone")
    doc, said = replayed(clone, "1", "--case", case)
    assert (doc["case"], doc["seed"]) == (case, seeds(made, 1)[case][0]) and doc["verdict"] == "failed", doc
    (line,) = said
    assert line.startswith("this folder holds none of the hunt's runs, so this is ") and line.endswith(" on its first seed"), line


def test_a_finding_with_no_case_flagged(made: Project, tmp_path: Path) -> None:
    """Few runs of a case are too few for Trace to name one, and then it is the first of the finding's cases."""
    clone = checkout(made, tmp_path / "clone")
    file = clone.hunt("desk-1") / "findings" / "1.toml"
    lines = ["flagged = []" if line.startswith("flagged = ") else line for line in file.read_text(encoding="utf-8").splitlines()]
    file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert held(clone, 1)["flagged"] == []
    doc, said = replayed(clone, "1")
    assert (doc["case"], doc["seed"]) == ("c4821", seeds(made, 1)["c4821"][0]) and said == [NONE_FLAGGED], doc


def test_with_the_fix_in_it_does_not_fail(made: Project, tmp_path: Path) -> None:
    clone = checkout(made, tmp_path / "clone")
    put(clone, "desk.py", FIXED)
    doc, said = replayed(clone, "1")
    assert doc["verdict"] == "did not fail" and said == [NOTE], doc


def test_the_command_a_red_gate_prints_shows_the_failure(made: Project, tmp_path: Path) -> None:
    """The gate's own runs are in the folder by then, and are not the hunt's."""
    clone = checkout(made, tmp_path / "clone")
    (line,) = gate(clone, "--except", str(numbered(clone)["tool:check_policy#1=error"]), exit="check")["next"]
    ran = cli(clone, *line.split()[1:])
    assert ran.exit == CODES["done"] and ran.out.startswith("failed  finding ") and said_notes(ran) == [NOTE], ran
    assert nexts(ran) == nexts(cli(clone, *line.split()[1:]))


def cases_now(proj: Project, wanted: Sequence[Mapping[str, str]]) -> None:
    put(proj, "cases.jsonl", "".join(json.dumps(case) + "\n" for case in wanted))


#: A new order before the hunt's three, and one after them.
WITH_NEW = orders("4820", "4821", "4822", "4823", "4824")


def test_a_case_added_since(made: Project, tmp_path: Path) -> None:
    """The finding's case on the seed it had, wherever in the file the new ones are."""
    clone = checkout(made, tmp_path / "clone")
    cases_now(clone, WITH_NEW)
    flagged, before = held(made, 1)["flagged"][0], kept(clone)
    doc, said = replayed(clone, "1")
    assert (doc["case"], doc["seed"], doc["verdict"]) == (flagged, seeds(made, 1)[flagged][0], "failed"), doc
    assert said == [NOTE] and kept(clone) == before, "the hunt's file is not brought to the new cases"
    named, _ = replayed(clone, "1", "--case", "c4823")
    assert (named["case"], named["seed"]) == ("c4823", seeds(made, 1)["c4823"][0]), named
    new = refused_once(cli(clone, "replay", "1", "--case", "c4824"), CODES["refused"])
    assert new == refused_once(cli(made, "replay", "1", "--case", "c4824"), CODES["refused"]), "it is no case of the finding"


def test_the_command_a_red_gate_prints_after_a_case_was_added(made: Project, tmp_path: Path) -> None:
    clone = checkout(made, tmp_path / "clone")
    cases_now(clone, WITH_NEW)
    (line,) = gate(clone, exit="check")["next"]
    ran = cli(clone, *line.split()[1:])
    assert ran.exit == CODES["done"] and ran.out.startswith("failed  finding ") and said_notes(ran) == [NOTE], ran


def test_a_case_taken_away_that_the_finding_does_not_have(made: Project, tmp_path: Path) -> None:
    clone = checkout(made, tmp_path / "clone")
    number = numbered(clone)["tool:check_policy#1=error"]
    swap(clone, f"break-runs/desk-1/findings/{number}.toml", 'cases = ["c4821", "c4822", "c4823"]', 'cases = ["c4822", "c4823"]')
    cases_now(clone, orders("4822", "4823"))
    doc, said = replayed(clone, str(number))
    assert (doc["case"], doc["seed"]) == ("c4823", seeds(made, number)["c4823"][0]) and said == [NOTE], doc


def test_a_case_of_the_finding_taken_away(made: Project, tmp_path: Path) -> None:
    clone = checkout(made, tmp_path / "clone")
    cases_now(clone, orders("4821", "4823"))
    ran = cli(clone, "replay", "1")
    assert ran.exit == CODES["refused"] and clone.runs() == [], ran
    assert ('the hunt "desk-1" was made with other cases than these: "c4822" is missing. Put them back, or start a new hunt'
            in " ".join(ran.err.split())), ran


def test_where_the_runs_are_there_a_case_added_is_refused_as_it_was(made: Project, tmp_path: Path) -> None:
    whole = Project(folder=tmp_path / "whole", home=made.home, runs_log=tmp_path / "runs.jsonl", env=dict(made.env))
    shutil.copytree(made.folder, whole.folder)
    cases_now(whole, orders("4821", "4822", "4823", "4824"))
    ran = cli(whole, "replay", "1")
    assert ran.exit == CODES["refused"] and whole.runs() == [], ran
    assert ('the hunt "desk-1" was made with other cases than these: "c4824" is new. Put them back, or start a new hunt'
            in " ".join(ran.err.split())), ran


#: A fix taken out that `[fails]` as it is now does not see: the change to the list, how the desk ends a run then, and the
#: kind of the failure.
UNSEEN: Mapping[str, tuple[tuple[str, str] | None, dict[str, str], str]] = {
    "ends_as_failed": (None, {"word": "failed"}, "failed"),
    "an_outcome_that_left": (('"outcomes" = ["unresolved"]', '"outcomes" = []'), {"word": "unresolved"}, "failed"),
    "a_check_that_left": (('"run_seconds" = 30', '"run_seconds" = 30\n"checks" = []'), {"badly": FALLS_OVER}, "crashed"),
}


@pytest.mark.parametrize("how", UNSEEN)
def test_it_counts_what_the_gate_counts(made: Project, tmp_path: Path, how: str) -> None:
    change, ends, kind = UNSEEN[how]
    clone = checkout(made, tmp_path / "clone")
    if change is not None:
        swap(clone, "break.toml", *change)
    put(clone, "desk.py", agent(everywhere("lookup_order"), **ends))
    doc, said = replayed(clone, "1")
    assert (doc["verdict"], doc["kind"]) == ("failed", kind) and NOTE in said, (doc, said)
    put(clone, "desk.py", FIXED)
    assert replayed(clone, "1")[0]["verdict"] == "did not fail"


@pytest.mark.parametrize("how", UNSEEN)
def test_the_command_a_red_gate_prints_shows_what_the_gate_counted(made: Project, tmp_path: Path, how: str) -> None:
    change, ends, _ = UNSEEN[how]
    clone = checkout(made, tmp_path / "clone")
    if change is not None:
        swap(clone, "break.toml", *change)
    put(clone, "desk.py", agent(everywhere("lookup_order"), **ends))
    (line,) = gate(clone, exit="check")["next"]
    ran = cli(clone, *line.split()[1:])
    assert ran.exit == CODES["done"] and ran.out.startswith("failed  finding "), ran


def test_a_word_the_list_does_not_name_is_no_failure_there_either(made: Project, tmp_path: Path) -> None:
    clone = checkout(made, tmp_path / "clone")
    put(clone, "desk.py", agent(everywhere("lookup_order"), word="handed_over"))
    assert replayed(clone, "1")[0]["verdict"] == "did not fail"


@pytest.mark.parametrize("how", UNSEEN)
def test_where_the_runs_are_there_it_goes_by_the_list_as_it_is_now(made: Project, tmp_path: Path, how: str) -> None:
    change, ends, _ = UNSEEN[how]
    whole = Project(folder=tmp_path / "whole", home=made.home, runs_log=tmp_path / "runs.jsonl", env=dict(made.env))
    shutil.copytree(made.folder, whole.folder)
    if change is not None:
        swap(whole, "break.toml", *change)
    put(whole, "desk.py", agent(everywhere("lookup_order"), **ends))
    doc, said = replayed(whole, "1")
    assert doc["verdict"] == "did not fail" and said == [], (doc, said)


def test_an_unknown_case_and_an_unknown_finding_are_refused_as_before(made: Project, tmp_path: Path) -> None:
    clone = checkout(made, tmp_path / "clone")
    for words in (("1", "--case", "nobody"), ("9",)):
        here, there = (refused_once(cli(proj, "replay", *words), CODES["refused"]) for proj in (made, clone))
        assert here == there and clone.runs() == []


def test_where_the_runs_are_there_it_is_as_it_was(tmp_path: Path) -> None:
    """The case with the most failures, on the seed of its first failed run: here the last case, and not its first run,
    which `confirm` makes after six runs of the case with no fault."""
    desk = agent(everywhere("lookup_order"), look="skip(order) or getattr(tools, tool)(order)", load=(
        "import tools\n\nTIMES = Counter()\n\n\ndef skip(order):\n    TIMES[order] += 1\n"
        "    return TIMES[order] == 7 if order == '4823' else TIMES[order] % 4 == 0"))
    made = hunted(tmp_path / "made", {"desk.py": desk, "tools.py": tool_file("lookup_order")}, confirm={"repeats": 6})
    rows = sorted(stored(made, "desk-1", "confirm-1"), key=lambda row: row["replicate_index"])
    failed = {case: [row["seed"] for row in rows if row["meta"]["poisson_break"]["case"] == case and row["outcome"] == "failed"]
              for case in CASES}
    most = max(len(ones) for ones in failed.values())
    case = next(case for case in CASES if len(failed[case]) == most)
    assert case == "c4823" and failed[case][0] != seeds(made, 1)[case][0], failed
    doc, said = replayed(made, "1")
    assert (doc["case"], doc["seed"]) == (case, int(failed[case][0])) and said == [], (doc, said, failed)
    named, said = replayed(made, "1", "--case", "c4822")
    assert (named["case"], named["seed"]) == ("c4822", seeds(made, 1)["c4822"][0]) and said == [], named

    # the runs of the reference are not the confirm arm's, which alone has the seeds the finding failed on
    first = {case: ones[0] for case, ones in seeds(made, 1).items()}
    folder = made.hunt("desk-1") / "store"
    (arm,) = [path for path in folder.rglob("desk-1-confirm-1") if path.is_dir()]
    shutil.rmtree(arm)
    doc, said = replayed(made, "1")
    assert said == [NOTE] and doc["seed"] == first[doc["case"]], doc
