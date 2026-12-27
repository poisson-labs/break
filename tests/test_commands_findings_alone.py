"""A hunt's finding files in a folder with no `hunt.json` beside them: what a repository holds that committed the
finding files and nothing else.

- Every command that opens a hunt says that the finding files are there and the hunt's `hunt.json` is not, with
  `--hunt NAME` and without, and offers no command: a new hunt is not what is missing. Exit 1, as before, with
  nothing run and nothing written.
- Where no hunt left a finding file, there is no hunt yet, and `hunt` is still the next command.
- A folder of finding files beside a hunt that is whole takes nothing from it: the whole one is the latest.
- With `hunt.json` put back and nothing else, `recheck --old` compares the two agents, and `findings 1` has no Trace
  command, which is made from `confirm.json`.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from tests.commands_hunts import finished
from tests.commands_support import CODES, Project, cli, files_under, json_document, nexts

OLD = ("--old", "tests.commands_targets:old_desk")
COMMANDS = [("findings",), ("findings", "1"), ("replay", "1"), ("confirm", "--yes"), ("recheck", "--yes", "--check"),
            ("recheck", "--yes", "--check", *OLD)]
SAID = ("error: break-runs/desk-1 holds finding files and no hunt.json, which a hunt is opened by: put it back beside "
        "findings/, from where the hunt was made")


@pytest.fixture
def alone(tmp_path: Path) -> Project:
    """A confirmed hunt with one finding, all of it gone but `findings/`."""
    proj = finished(tmp_path)
    only_findings(proj.hunt("desk-1"))
    return proj


def only_findings(hunt: Path) -> None:
    for path in hunt.iterdir():
        if path.name == "findings":
            continue
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    assert [path.name for path in hunt.iterdir()] == ["findings"]


@pytest.mark.parametrize("named", [False, True], ids=["the latest", "--hunt"])
@pytest.mark.parametrize("words", COMMANDS, ids=" ".join)
def test_finding_files_with_no_hunt_are_said_to_be_that(alone: Project, words: tuple[str, ...], named: bool) -> None:
    before, ran_before = files_under(alone.folder), alone.runs()
    ran = cli(alone, *words, *(("--hunt", "desk-1") if named else ()))
    assert ran.exit == CODES["refused"], ran
    assert ran.err.splitlines() == [SAID], ran
    assert ran.out == "" and not nexts(ran), ran
    assert files_under(alone.folder) == before and alone.runs() == ran_before


def test_the_hunt_command_told_to_go_on_with_it_says_the_same(alone: Project) -> None:
    ran = cli(alone, "hunt", "--hunt", "desk-1", "--yes")
    assert (ran.exit, ran.err.splitlines()) == (CODES["refused"], [SAID]), ran


def test_every_hunt_that_left_only_its_findings_is_named(alone: Project) -> None:
    shutil.copytree(alone.hunt("desk-1"), alone.hunt("desk-2"))
    ran = cli(alone, "recheck", "--yes")
    assert ran.exit == CODES["refused"], ran
    assert ran.err.startswith("error: break-runs/desk-1 and break-runs/desk-2 hold finding files and no hunt.json"), ran


@pytest.mark.parametrize("left", ["nothing", "an empty findings folder", "a file that is no finding's"])
def test_with_no_finding_file_there_is_no_hunt_yet(alone: Project, left: str) -> None:
    findings = alone.hunt("desk-1") / "findings"
    (findings / "1.toml").unlink()
    if left == "nothing":
        shutil.rmtree(alone.hunts)
    elif left != "an empty findings folder":
        (findings / "notes.toml").write_text("", encoding="utf-8")
    ran = cli(alone, "recheck", "--yes")
    assert ran.exit == CODES["refused"], ran
    assert ran.err.splitlines() == ["error: there is no hunt yet", "  next: poisson-break hunt"], ran


def test_a_whole_hunt_beside_them_is_the_latest(tmp_path: Path) -> None:
    proj = finished(tmp_path)
    shutil.copytree(proj.hunt("desk-1") / "findings", proj.hunt("desk-0") / "findings")
    ran = cli(proj, "findings", "--json")
    assert ran.exit == CODES["done"], ran
    assert json_document(ran)["hunt"] == "desk-1"


def test_hunt_json_and_the_finding_files_are_enough_beside_the_old_agent(tmp_path: Path) -> None:
    """The files the page says to commit: `recheck --old` runs both agents on them. Without `--old` the reference runs
    are what is missing, and the refusal names the way that needs none."""
    proj = finished(tmp_path)
    made = json.loads((proj.hunt("desk-1") / "hunt.json").read_text(encoding="utf-8"))
    only_findings(proj.hunt("desk-1"))
    (proj.hunt("desk-1") / "hunt.json").write_text(json.dumps(made), encoding="utf-8")

    alone = cli(proj, "recheck", "--yes")
    assert alone.exit == CODES["refused"] and "recheck with the old agent side by side" in alone.err, alone
    both = cli(proj, "recheck", "--yes", "--json", *OLD)
    assert both.exit == CODES["done"], both
    (one,) = json_document(both)["findings"]
    assert (one["before"], one["now"]) == ("desk-1-recheck-1-1-old", "desk-1-recheck-1-1")


def test_with_no_confirm_json_a_finding_has_no_trace_command(tmp_path: Path) -> None:
    proj = finished(tmp_path)
    with_it = json_document(cli(proj, "findings", "1", "--json"))
    assert with_it["finding"]["trace"].endswith(f" --store {proj.hunt('desk-1') / 'store'}"), with_it
    (proj.hunt("desk-1") / "confirm.json").unlink()
    without = json_document(cli(proj, "findings", "1", "--json"))
    assert without["finding"] == {**with_it["finding"], "trace": None}
    shown = cli(proj, "findings", "1")
    assert shown.exit == CODES["done"] and "poisson-trace" not in shown.out, shown
    assert without["next"] == nexts(shown) == ["poisson-break replay 1 --hunt desk-1"]
