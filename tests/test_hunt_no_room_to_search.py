"""A hunt that has no runs left to search with says so, and never `nothing found` (#99).

Under every strategy but `screen` a hunt holds runs back for shrinking, `candidates` x 3 x `cases_per_condition`. When the
control and those leave less than one condition takes, the strategy is never asked, or is asked for what cannot be paid.
Held here:

- `plan_hunt` and a new hunt refuse such a plan before any run, naming the settings to change and the smallest `runs`
  that fits, and that number does fit; `doctor` is `not ready` for the same line, as it is for a control that does not fit;
- a hunt already made still opens, and ends `stopped`, exit 3, for `runs`; raised as its line says, it goes on;
- `screen` holds nothing back, so what it plans is as it was;
- a strategy of the user's own that proposes nothing while runs are left has searched, and may say `nothing found`.
"""

from __future__ import annotations

import contextlib
import json
import random
import re
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cases, cli, project, settings_text
from tests.search_support import search, seen, stage
from tests.settings_support import doc, settings

STRATEGIES = ("random", "tests.strategies:FollowsFailures", "tests.test_hunt_no_room_to_search:Quiet")


class Quiet:
    """A strategy that has nothing to propose, whatever it is shown."""

    def propose(self, seen: Any, budget: int, *, rng: random.Random) -> list[Any]:
        return []


def plan(strategy: str, count: int, lines: str = "", confirm: str = "") -> Any:
    s = settings()
    text = doc(search=f'strategy = "{strategy}"\n{lines}', confirm=confirm)
    return s.plan_hunt(s.loads(text), cases=count)


# ---------------------------------------------------------------------------
# the plan
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_the_defaults_have_room_for_60_cases_and_not_for_61(strategy: str) -> None:
    """60 cases x 5 is 300, and 96 held back leaves 4, which is what a condition takes; 61 leaves none."""
    assert (plan(strategy, 60).control_runs, plan(strategy, 60).search_runs) == (300, 100)
    with pytest.raises(settings().SettingsError) as caught:
        plan(strategy, 61)
    said = str(caught.value)
    assert caught.value.key == "search.runs" and "\n" not in said
    assert all(name in said for name in ("runs", "candidates", "cases_per_condition", "control_repeats", "405")), said


@pytest.mark.parametrize(("count", "lines", "confirm", "smallest"), [
    (67, "", "", 435), (100, "", "", 600), (3, "control_repeats = 2\ncases_per_condition = 2", "candidates = 1", 14),
    (3, "control_repeats = 2\ncases_per_condition = 2", "candidates = 8", 56)])
def test_the_number_it_names_is_the_smallest_that_works(count: int, lines: str, confirm: str, smallest: int) -> None:
    for runs in (1, smallest - 1):
        with pytest.raises(settings().SettingsError, match=rf"\b{smallest}\b"):
            plan("random", count, f"{lines}\nruns = {runs}", confirm)
    assert plan("random", count, f"{lines}\nruns = {smallest}", confirm).runs == smallest


def test_screen_holds_nothing_back_and_plans_as_it_did() -> None:
    assert plan("screen", 79).search_runs == 5
    with pytest.raises(settings().SettingsError) as caught:
        plan("screen", 80)
    assert str(caught.value) == (
        "search.runs is 400, and the control stage alone takes 400 (80 cases, 5 times each): set runs to 404 or more, "
        "which leaves room for one condition on 4 cases, or lower control_repeats")


# ---------------------------------------------------------------------------
# the commands, on a new hunt
# ---------------------------------------------------------------------------


def desk(folder: Path, count: int, strategy: str = "random", **over: Any) -> Project:
    return project(folder, cases(count, weak_to=["error"]), search={"strategy": strategy, **over})


DEFAULTS: dict[str, Any] = {"runs": 400, "control_repeats": 5, "cases_per_condition": 4}


def test_67_cases_at_the_defaults_are_refused_by_doctor_and_by_hunt_before_any_run(tmp_path: Path) -> None:
    proj = desk(tmp_path, 67, **DEFAULTS)
    ran = cli(proj, "hunt", "--yes")
    assert ran.exit == CODES["refused"], ran
    said = next(line for line in str(ran.err).splitlines() if line.startswith("error: "))[len("error: "):]
    assert "set runs to 435 or more" in said
    dry = cli(proj, "hunt", "--dry-run")
    assert dry.exit == CODES["refused"] and said in str(dry.err)

    checked = cli(proj, "doctor", "--json")
    document = json.loads(str(checked.out))
    assert checked.exit == CODES["check"] and document["verdict"] == "not ready"
    assert (document["sentence"], document["key"]) == (said, "search.runs")
    assert proj.runs() == [] and not (proj.folder / "break-runs").exists()


def test_doctor_says_a_control_that_does_not_fit_as_hunt_does(tmp_path: Path) -> None:
    proj = desk(tmp_path, 3, "screen", runs=6, control_repeats=2, cases_per_condition=2)
    ran = cli(proj, "doctor")
    assert ran.exit == CODES["check"] and "control stage alone takes 6" in str(ran.out), ran
    assert cli(proj, "hunt", "--yes").exit == CODES["refused"]


# ---------------------------------------------------------------------------
# a hunt already made
# ---------------------------------------------------------------------------


def made_with_no_room(folder: Path, strategy: str, runs: int) -> Project:
    """A hunt whose control ran, 3 cases twice, under settings that then leave the search `runs` - 6 - 12: made with room
    for it and the cap lowered after, which leaves the same folder as a version that did not look."""
    proj = desk(folder, 3, strategy, runs=60, control_repeats=2, cases_per_condition=2)
    write(proj, strategy, 60)
    from poisson_break.hunt import control, load_target, open_hunt
    from poisson_break.settings import load, read_cases

    with contextlib.chdir(proj.folder):
        held = load(proj.settings)
        control(open_hunt(held, target=load_target(held), cases=read_cases(Path(held.target.cases)), name="desk-1"))
    write(proj, strategy, runs)
    return proj


def write(proj: Project, strategy: str, runs: int) -> None:
    proj.settings.write_text(settings_text(
        search={"strategy": strategy, "runs": runs, "control_repeats": 2, "cases_per_condition": 2},
        confirm={"candidates": 2}), encoding="utf-8")


@pytest.mark.parametrize("runs", [10, 18, 19])
@pytest.mark.parametrize("strategy", ["random", "tests.strategies:FollowsFailures"])
def test_a_hunt_whose_search_had_no_runs_ends_stopped_for_runs(tmp_path: Path, strategy: str, runs: int) -> None:
    """With 10 and 18 the strategy is not asked at all; with 19 it is, and its one run left pays for no condition."""
    proj = made_with_no_room(tmp_path, strategy, runs)
    ran = cli(proj, "hunt", "--hunt", "desk-1", "--yes", "--json")
    document = json.loads(str(ran.out))
    assert ran.exit == CODES["stopped"], ran
    assert (document["verdict"], document["reason"], document["arm"], document["kept"]) == (
        "stopped", "runs", "desk-1-search", 0)
    assert "nothing found" not in str(ran.out) and document["next"] == ["poisson-break hunt --hunt desk-1"]
    assert not (proj.hunt("desk-1") / "candidates.json").exists()

    smallest = int(re.findall(r"set runs to (\d+) or more", document["sentence"])[0])
    assert smallest == 6 + 12 + 2
    write(proj, strategy, 60)
    ran = cli(proj, "hunt", "--hunt", "desk-1", "--yes")
    assert ran.exit == CODES["done"] and str(ran.out).count("\nfound ") + str(ran.out).startswith("found ") == 1, ran


def test_a_hunt_an_older_break_made_keeps_what_it_held_back(tmp_path: Path) -> None:
    """`random` proposes by the runs left to it. Break 0.3.6, whose `hunt.json` has no `kind`, held back two runs a case
    for each candidate, so a hunt it made and stopped is taken up on two and proposes what it proposed."""
    from poisson_break.hunt import load_target, open_hunt
    from poisson_break.settings import load, read_cases

    proj = made_with_no_room(tmp_path, "random", 60)

    def reserve() -> int:
        with contextlib.chdir(proj.folder):
            held = load(proj.settings)
            return open_hunt(held, target=load_target(held), cases=read_cases(Path(held.target.cases)), name="desk-1",
                             existing=True).reserve

    assert reserve() == 2 * 3 * 2
    file = proj.hunt("desk-1") / "hunt.json"
    file.write_text(json.dumps({key: value for key, value in json.loads(file.read_text(encoding="utf-8")).items()
                                if key not in ("kind", "distribution")}), encoding="utf-8")
    assert reserve() == 2 * 2 * 2


def test_the_number_the_stop_names_lets_the_search_run(tmp_path: Path) -> None:
    proj = made_with_no_room(tmp_path, "random", 19)
    write(proj, "random", 20)
    ran = cli(proj, "hunt", "--hunt", "desk-1", "--yes")
    assert ran.exit == CODES["done"] and re.search(r"^  search .*\b2 runs", str(ran.out), re.MULTILINE), ran


def test_a_strategy_that_proposes_nothing_with_runs_left_may_find_nothing(tmp_path: Path) -> None:
    proj = desk(tmp_path, 3, STRATEGIES[2], runs=60, control_repeats=2, cases_per_condition=2)
    ran = cli(proj, "hunt", "--yes")
    assert ran.exit == CODES["done"] and "nothing found" in str(ran.out), ran


def test_findings_and_confirm_of_a_hunt_already_made_are_not_refused_for_its_plan(tmp_path: Path) -> None:
    """A hunt that found something, its cap lowered since: its plan would be refused for a new hunt, and it opens."""
    proj = made_with_no_room(tmp_path, "random", 60)
    assert cli(proj, "hunt", "--hunt", "desk-1", "--yes").exit == CODES["done"]
    write(proj, "random", 15)
    assert cli(proj, "confirm", "--dry-run").exit == CODES["done"]
    assert cli(proj, "findings").exit == CODES["done"]


# ---------------------------------------------------------------------------
# the stage, in Python
# ---------------------------------------------------------------------------


def test_a_stage_says_whether_it_ended_for_want_of_runs() -> None:
    def run(entries: Any) -> list[Any]:
        return [search().SeenRun(condition=e.condition, case=c, seed=1, outcome="ok") for e in entries for c in e.cases]

    screen = search().Screen
    assert stage(screen(), seen(budget=10), run=run, reserve=10).out_of_runs is True, "never asked"
    assert stage(screen(), seen(budget=10), run=run, reserve=9).out_of_runs is True, "asked, with one run left"
    assert stage(Quiet(), seen(budget=10), run=run, reserve=0).out_of_runs is False, "asked, and proposed nothing"
    assert stage(screen(), seen(budget=4000), run=run, reserve=0).out_of_runs is False, "tried all there is"
