"""A rate made, opened, ended and read through `poisson_break.hunt`, and one whose files or whose end are not as the
command left them: a `rate.json` that cannot be read, and a process killed between the last run and the result."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from poisson_break import hunt
from poisson_break.settings import Settings, load, read_cases
from tests.commands_support import child_env, errors, hunt_names
from tests.rate_support import AGAIN, RATE, Project, about, drawn, expected, measured, nexts, notes, project, rate, rows, script

Made = tuple[Project, Settings, hunt.Target, list[dict[str, object]]]


@pytest.fixture
def made(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Made:
    p = project(tmp_path)
    monkeypatch.chdir(p.folder)
    monkeypatch.setenv("BREAK_TEST_RUNS_LOG", str(p.runs_log))
    held = load("break.toml")
    return p, held, hunt.load_target(held), read_cases(held.target.cases)


def test_a_rate_is_planned_made_run_and_read(made: Made) -> None:
    p, held, target, case_list = made
    planned = hunt.new_rate(held, target=target, cases=case_list)
    assert (planned.name, planned.number, planned.state, planned.draws, planned.made) == (RATE, 1, "unfinished", 50, 0)
    assert hunt.latest_rate(held) is None and not (p.folder / "break-runs").exists()
    opened = hunt.open_rate(held, target=target, cases=case_list)
    assert (opened.name, opened.kind) == (RATE, "rate")
    ended = hunt.run_rate(opened)
    assert ended.state == "finished" and ended.result == about(p)["result"] and ended.made == 50
    assert drawn(p) == expected(p)
    assert hunt.read_rate(held, hunt.latest_rate(held) or "") == ended == hunt.run_rate(opened)
    assert hunt.latest_hunt(held) is None


def test_the_stages_of_a_hunt_do_not_run_in_a_rate(made: Made) -> None:
    p, held, target, case_list = made
    opened = hunt.open_rate(held, target=target, cases=case_list)
    calls: list[Callable[[], object]] = [
        lambda: hunt.control(opened), lambda: hunt.run_search(opened, []),
        lambda: hunt.run_arm(opened, "confirm-1", ["k1"], hunt.parse(""), repeats=1),
        lambda: hunt.open_hunt(held, target=target, cases=case_list, name=RATE, existing=True)]
    for call in calls:
        with pytest.raises(hunt.HoldsARate, match="holds a rate only"):
            call()
    assert not p.runs_log.exists()


def test_a_rate_opened_as_a_hunt_is_said_to_be_a_rate_before_the_hunts_plan_is_looked_at(made: Made) -> None:
    """`[search] runs` does not hold a rate, so settings a rate runs under may leave no room for a hunt's control. A
    rate opened as a hunt under them is refused as a rate, not for the plan of a hunt it is not."""
    import dataclasses

    _, held, target, case_list = made
    hunt.run_rate(hunt.open_rate(held, target=target, cases=case_list))
    few = dataclasses.replace(held, search=dataclasses.replace(held.search, runs=3))
    with pytest.raises(hunt.HoldsARate, match="holds a rate only"):
        hunt.open_hunt(few, target=target, cases=case_list, name=RATE, existing=True)
    with pytest.raises(hunt.HoldsARate, match="holds a rate only"):
        hunt.refuse_a_rate(few, RATE)
    hunt.refuse_a_rate(few, "no-such-hunt")
    hunt.refuse_a_rate(few, "not a name")


def test_a_hunt_is_not_run_as_a_rate(made: Made) -> None:
    _, held, target, case_list = made
    opened = hunt.open_hunt(held, target=target, cases=case_list)
    with pytest.raises(TypeError, match="open_rate"):
        hunt.run_rate(opened)
    with pytest.raises(hunt.HuntError, match='"desk-1" is a hunt, not a rate'):
        hunt.read_rate(held, "desk-1")


def test_a_rate_opened_with_its_cases_in_another_order_goes_on_the_same(made: Made) -> None:
    p, held, target, case_list = made
    hunt.open_rate(held, target=target, cases=case_list)
    hunt.run_rate(hunt.open_rate(held, target=target, cases=case_list[::-1], name=RATE))
    assert drawn(p) == expected(p)


@pytest.mark.parametrize("damage", ["", "{", "[]", "{}", "gone", "another mix's id", "a result while unfinished"])
def test_a_rate_whose_file_cannot_be_read_is_named_and_gives_way_to_a_new_one(tmp_path: Path, damage: str) -> None:
    p = project(tmp_path)
    script(p, stop=[21])
    measured(p, code=130)
    path = p.hunt(RATE) / "rate.json"
    held = about(p)
    if damage == "gone":
        path.unlink()
    elif damage == "another mix's id":
        path.write_text(json.dumps({**held, "distribution": "0" * 64}), encoding="utf-8")
    elif damage == "a result while unfinished":
        path.write_text(json.dumps({**held, "result": {}}), encoding="utf-8")
    else:
        path.write_text(damage, encoding="utf-8")
    before = path.read_bytes() if path.exists() else None
    ran = rate(p, "--yes")
    (line,) = errors(ran)
    assert ran.exit == 1 and RATE in line and "rate.json" in line and nexts(ran) == [AGAIN], ran
    again = measured(p, "--again", "--yes")
    assert hunt_names(p) == [RATE, "desk-rate-2"] and about(p, "desk-rate-2")["state"] == "finished"
    assert f"note: 1 earlier rate of this target is on disk: {RATE} was not finished." in notes(again)
    assert (path.read_bytes() if path.exists() else None) == before


@pytest.mark.parametrize("last", ["_finish", "_end_rate"])
def test_a_rate_killed_after_its_last_run_ends_with_no_run_and_no_question(tmp_path: Path, last: str) -> None:
    """Every run is stored and the result is not written: the next `rate` writes it, on a stdin that is no terminal and
    without `--yes`, since nothing is left to spend."""
    whole, killed = project(tmp_path / "whole"), project(tmp_path / "killed")
    measured(whole)
    code = ("import os, signal, sys\nimport poisson_break.hunt as h\nfrom poisson_break.cli import main\n"
            f"h.{last} = lambda *a, **k: os.kill(os.getpid(), signal.SIGKILL)\nsys.exit(main(['rate', '--yes']))")
    dead = subprocess.run([sys.executable, "-c", code], cwd=killed.folder, env=child_env(killed), capture_output=True, text=True)
    assert dead.returncode == -9, dead.stderr
    assert about(killed)["state"] == "unfinished" and len(killed.runs()) == 50
    ran = rate(killed)
    assert ran.exit == 0 and errors(ran) == [] and ran.out.startswith("measured  "), ran
    assert len(killed.runs()) == 50 and about(killed) == about(whole)


def test_a_rate_that_could_not_be_made_leaves_nothing(made: Made, monkeypatch: pytest.MonkeyPatch) -> None:
    """`rate.json` is written first, then `hunt.json`: when the second cannot be, the folder goes with the first."""
    p, held, target, case_list = made
    real = hunt._write_file

    def full(folder: Path, data: object, file: str = "hunt.json") -> None:
        if file == "hunt.json":
            raise hunt.HuntError("the disk is full")
        real(folder, data, file)  # type: ignore[arg-type]

    monkeypatch.setattr(hunt, "_write_file", full)
    with pytest.raises(hunt.HuntError, match="the disk is full"):
        hunt.open_rate(held, target=target, cases=case_list)
    assert list((p.folder / "break-runs").iterdir()) == []


def test_a_rates_number_is_one_above_the_highest_there(tmp_path: Path) -> None:
    """A number freed below the highest is not used again, so two rates on disk never draw the same runs."""
    p = project(tmp_path)
    for _ in range(3):
        measured(p, "--again", "--yes")
    shutil.rmtree(p.hunt("desk-rate-2"))
    measured(p, "--again", "--yes")
    assert hunt_names(p) == [RATE, "desk-rate-3", "desk-rate-4"] and rows(p, "desk-rate-4")[0]["rate"] == 4
