"""Which hunt `recheck --fixed` holds, and what it leaves of it.

- One hunt with findings is taken, whatever stands beside it: a hunt that found nothing, or a rate. Two are refused and
  named, and `--hunt` takes the one it names. A hunt whose finding files are gone still counts, for its own file names
  them.
- The hunt's own files are read and never written. The gate's runs go to a folder of their own, `fixed/`, begun anew each
  time, so a gate says nothing about the agent an earlier one ran; and `[limits]` holds for the one gate.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, files_under, hunt_names, refused_once, store_runs
from tests.fixed_support import (
    BREAKS, BROKEN, FIXED, HOLDS, UNCHECKED, agent, checkout, counts, everywhere, gate, hunted, kept, put, screen, swap,
    tool_file, verdicts)

TWO_HUNTS = ("error: 2 hunts have findings, desk-1 and desk-2, and --fixed holds one at a time: give each hunt you want held "
             "its own line, with --hunt desk-1 and --hunt desk-2")
PRICED = '{"tokens_in": 500, "tokens_out": 500}'


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """The folder as the person who hunted has it, with the hunt's runs in its store. A run costs $0.001."""
    files = {"desk.py": agent(everywhere("lookup_order"), meta=PRICED), "tools.py": tool_file("lookup_order")}
    return hunted(tmp_path_factory.mktemp("made"), files,
                  limits={"dollars": 1.0, "input_per_million": 1.0, "output_per_million": 1.0})


def second(proj: Project, name: str = "desk-2") -> None:
    """The hunt once more under another name, as if it had been made again."""
    copy = proj.hunts / name
    shutil.copytree(proj.hunt("desk-1"), copy, ignore=shutil.ignore_patterns("store", "fixed"))
    for path in [copy / "hunt.json", *(copy / "findings").glob("*.toml")]:
        path.write_text(path.read_text(encoding="utf-8").replace("desk-1", name), encoding="utf-8")


def own_files(proj: Project) -> dict[str, bytes]:
    """Every file under the hunts' folder, the gate's own left out."""
    return {name: held for name, held in files_under(proj.hunts).items() if "/fixed/" not in f"/{name}"}


# ---------------------------------------------------------------------------
# which hunt
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("files_gone", [False, True])
def test_two_hunts_with_findings_are_refused_and_named(made: Project, tmp_path: Path, files_gone: bool) -> None:
    clone = checkout(made, tmp_path / "clone")
    second(clone)
    if files_gone:
        shutil.rmtree(clone.hunt("desk-1") / "findings")
    before = kept(clone)
    for words in ((), ("--dry-run",), ("--json",)):
        assert refused_once(cli(clone, "recheck", "--yes", "--fixed", *words), CODES["refused"]) == TWO_HUNTS
    assert clone.runs() == [] and kept(clone) == before


def test_hunt_takes_the_one_named_and_the_next_line_keeps_it(made: Project, tmp_path: Path) -> None:
    clone = checkout(made, tmp_path / "clone")
    second(clone)
    swap(clone, "break-runs/desk-2/findings/1.toml", '"tool:lookup_order#1=error"', '"tool:lookup_order#1=timeout"')
    put(clone, "desk.py", agent(everywhere("lookup_order"), only="timeout", meta=PRICED))
    first = gate(clone, "--hunt", "desk-1", exit="done")
    assert first["hunt"] == "desk-1" and verdicts(first) == [HOLDS], first
    other = gate(clone, "--hunt", "desk-2", exit="check")
    assert other["hunt"] == "desk-2" and verdicts(other) == [BREAKS], other
    assert other["next"] == ["poisson-break replay 1 --hunt desk-2"], other
    put(clone, "desk.py", agent({"lookup_order": {"4821": 1}}, meta=PRICED))
    small = gate(clone, "--hunt", "desk-2", exit="done")
    assert "--hunt desk-2" in small["next"][0] and "--repeats 8" in small["next"][0], small
    again = cli(clone, *small["next"][0].split()[1:], "--yes" if "--yes" not in small["next"][0] else "--fixed")
    assert again.exit == CODES["done"] and "of 24" in again.out, "the line can be run as it is printed"


def test_a_hunt_that_found_nothing_and_a_rate_are_passed_over(tmp_path: Path) -> None:
    """Both are newer than the hunt with the finding."""
    made = hunted(tmp_path / "made")
    put(made, "desk.py", FIXED)
    for words in (("hunt", "--yes"), ("rate", "--yes")):
        ran = cli(made, *words)
        assert ran.exit == CODES["done"], ran
    assert len(hunt_names(made)) == 3, hunt_names(made)
    (empty,) = [name for name in hunt_names(made) if name != "desk-1" and "rate" not in name]
    clone = checkout(made, tmp_path / "clone")
    held = gate(clone, exit="done")
    assert held["hunt"] == "desk-1" and verdicts(held) == [HOLDS], held
    put(clone, "desk.py", BROKEN)
    assert gate(clone, exit="check")["hunt"] == "desk-1"
    # and the one that found nothing, named on the line, is a line that holds nothing
    said = refused_once(cli(clone, "recheck", "--yes", "--fixed", "--hunt", empty), CODES["refused"])
    assert said == f'error: the hunt "{empty}" has no finding to check'


# ---------------------------------------------------------------------------
# what it leaves, and what it goes on from
# ---------------------------------------------------------------------------


def test_the_hunt_s_own_files_are_only_read(made: Project, tmp_path: Path) -> None:
    folder = tmp_path / "copy"
    shutil.copytree(made.folder, folder / "project")
    here = Project(folder=folder / "project", home=made.home, runs_log=folder / "runs.jsonl")
    before, runs = own_files(here), store_runs(here, "desk-1")
    listed = cli(here, "findings", "--json").out
    assert verdicts(gate(here, exit="check")) == [BREAKS]
    put(here, "desk.py", agent(meta=PRICED))
    assert verdicts(gate(here, exit="done")) == [HOLDS]
    assert own_files(here) == before and store_runs(here, "desk-1") == runs
    assert cli(here, "findings", "--json").out == listed
    gates = here.hunt("desk-1") / "fixed"
    assert sorted(path.name for path in gates.iterdir()) == ["hunt.json", "store"]


def test_a_gate_after_a_green_one_in_the_same_folder(made: Project, tmp_path: Path) -> None:
    """Nothing of the earlier gate is gone on with: its runs were of another agent."""
    clone = checkout(made, tmp_path / "clone")
    put(clone, "desk.py", agent(meta=PRICED))
    assert counts(gate(clone, exit="done")) == [(0, 12, 0, 12)]
    assert counts(gate(clone, exit="done")) == [(0, 12, 0, 12)] and len(clone.runs()) == 48, "each makes all of its runs"
    put(clone, "desk.py", agent(everywhere("lookup_order"), meta=PRICED))
    assert counts(gate(clone, exit="check")) == [(12, 12, 0, 12)]


def test_a_gate_does_not_mend_what_it_cannot_check(made: Project, tmp_path: Path) -> None:
    clone = checkout(made, tmp_path / "clone")
    (clone.hunt("desk-1") / "findings" / "1.toml").unlink()
    before = own_files(clone)
    for _ in range(2):
        assert verdicts(gate(clone, exit="check")) == [UNCHECKED]
    assert own_files(clone) == before


def test_what_the_hunt_cost_does_not_count(made: Project, tmp_path: Path) -> None:
    """A cap the hunt has used up, and enough for the 24 runs of one gate, however many gates have run. The number of runs
    a search may make is no cap of a gate's."""
    folder = tmp_path / "copy"
    shutil.copytree(made.folder, folder / "project")
    here = Project(folder=folder / "project", home=made.home, runs_log=folder / "runs.jsonl")
    spent = len(made.runs()) * 0.001
    assert spent > 0.026, "the hunt alone is over the cap this gate is given"
    swap(here, "break.toml", '"dollars" = 1.0', '"dollars" = 0.026')
    swap(here, "break.toml", '"runs" = 60', '"runs" = 12')
    for _ in range(2):
        ran = screen(here, exit="check")
        assert "12 of 12" in ran.out, ran
