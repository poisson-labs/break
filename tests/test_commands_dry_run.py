"""A dry run, and a no at the question, run nothing and change nothing, whatever state the folder is in.

An agent's run can cost money and touch a real system, so what is held here is the agent's own count of its calls, which
it writes down itself, and every file and folder of the project before and after. Each command is tried on a folder no
command has run in, on one whose last command was killed in each of its stages, on one stopped by Ctrl-C, and on one
where everything is finished. Every state is left by the commands themselves (`STATES`), and the agent ends the process
from inside a run (`tests/cut_targets.py`).

`SAYS` is what each command says there, so that none passes because it stopped before the place that matters: `plan`, a
plan; `refused`, one refusal and no plan; or the first word of an answer given again, which has no plan and no question.
"""

from __future__ import annotations

import shutil
import signal
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.commands_support import (
    CODES, Project, cases, cli, errors, files_under, json_document, nexts, paths_under, project, refused_once, results,
    store_runs, verdict)
from tests.look_support import Ran, Streams
from tests.rate_support import WEIGHTS, rate_table, write_mix

ENTRY = "tests.cut_targets:desk"
OLD = "tests.commands_targets:old_desk"
#: Weak to one fault, and failing now and then by itself: one candidate is confirmed, and one is too small to tell.
MIXED = cases(3, weak_to=["error"], rate=0.4)
SEARCH = {"seed": 2, "cases_per_condition": 3, "control_repeats": 1}

#: Each state: the one it is made from, the command run there, and the arm the command was ended in, if it was.
STATES: dict[str, tuple[str, str, str]] = {
    "hunt killed in the control": ("new", "hunt", "-control:2"),
    "hunt killed in the search": ("new", "hunt", "-search:2"),
    "hunt stopped": ("new", "hunt", "-search:2 SIGINT"),
    "hunted": ("new", "hunt", ""),
    "confirm killed in its arms": ("hunted", "confirm", "-confirm-1:2"),
    "confirm killed before the reference runs": ("hunted", "confirm", "-reference-1"),
    "confirm killed in the reference runs": ("hunted", "confirm", "-reference-1:3"),
    "confirm stopped in the reference runs": ("hunted", "confirm", "-reference-1:3 SIGINT"),
    "confirmed": ("hunted", "confirm", ""),
    "asking again killed": ("confirmed", "confirm --repeats 9", "-confirm-2-control:2"),
    "asked again": ("confirmed", "confirm --repeats 9", ""),
    "recheck killed": ("confirmed", "recheck", "-recheck-1-1:2"),
    "recheck stopped": ("confirmed", "recheck", "-recheck-1-1:2 SIGINT"),
    "rechecked": ("confirmed", "recheck", ""),
    "recheck --old killed": ("confirmed", f"recheck --old {OLD}", "-recheck-1-1:2"),
    "recheck --old finished": ("confirmed", f"recheck --old {OLD}", ""),
    "recheck --fixed killed": ("confirmed", "recheck --fixed", "-recheck-1:2"),
    "recheck --fixed finished": ("confirmed", "recheck --fixed", ""),
    "rate killed": ("new", "rate", "-rate:5"),
    "rate stopped": ("new", "rate", "-rate:5 SIGINT"),
    "rated": ("new", "rate", ""),
}

SAYS: dict[str, dict[str, str]] = {
    "hunt": {"new": "plan", "hunt killed in the search": "plan", "confirmed": "plan"},
    "hunt --hunt desk-1": {
        "hunt killed in the control": "plan", "hunt killed in the search": "plan", "hunt stopped": "plan",
        "hunted": "plan"},
    "confirm": {
        "hunted": "plan", "confirm killed in its arms": "plan", "confirm killed before the reference runs": "plan",
        "confirm stopped in the reference runs": "plan", "confirmed": "confirmed", "asking again killed": "plan"},
    "confirm --repeats 9": {
        "hunted": "refused", "confirm killed in its arms": "refused",
        "confirm killed before the reference runs": "refused", "confirm killed in the reference runs": "refused",
        "confirm stopped in the reference runs": "refused", "confirmed": "plan", "asking again killed": "refused",
        "asked again": "plan"},
    "recheck": {
        "confirm killed before the reference runs": "refused", "confirmed": "plan", "recheck killed": "plan",
        "recheck stopped": "plan", "rechecked": "plan"},
    f"recheck --old {OLD}": {
        "confirm killed before the reference runs": "plan", "confirmed": "plan", "recheck --old killed": "plan",
        "recheck --old finished": "plan"},
    "recheck --fixed": {
        "confirm killed before the reference runs": "plan", "confirmed": "plan", "recheck --fixed killed": "plan",
        "recheck --fixed finished": "plan"},
    "rate": {"new": "plan", "rate killed": "plan", "rate stopped": "plan", "rated": "measured"},
    "rate --again": {"rate killed": "refused", "rated": "plan"},
}
PAIRS = [(command, state) for command, said in SAYS.items() for state in said]


@pytest.fixture(scope="module")
def left(tmp_path_factory: pytest.TempPathFactory) -> Callable[[str, Path], Project]:
    """A copy of a state's folder. Each state is made once."""
    root, made = tmp_path_factory.mktemp("states"), {}

    def copy(state: str, into: Path) -> Project:
        if state not in made:
            made[state] = into_state(state, root / state.replace(" ", "-"))
        shutil.copytree(made[state].folder.parent, into)
        return Project(folder=into / "project", home=into / "home", runs_log=into / "runs.jsonl")

    def into_state(state: str, folder: Path) -> Project:
        if state == "new":
            proj = project(folder, MIXED, entry=ENTRY, vary={"tools": ["error", "timeout"]}, search=SEARCH)
            proj.write(proj.settings.read_text(encoding="utf-8") + rate_table(mix="mix.toml", draws=50))
            write_mix(proj, WEIGHTS)
            return proj
        start, words, cut = STATES[state]
        proj = copy(start, folder)
        arm, _, by = cut.partition(" ")
        ran = cli(proj, *words.split(), "--yes", PYTHONDONTWRITEBYTECODE="1", BREAK_TEST_CUT_IN=arm,
                  BREAK_TEST_CUT_BY=by or "SIGKILL")
        whole = CODES["check"] if state == "recheck --fixed finished" else CODES["done"]  # the agent is not mended
        assert ran.exit == ((CODES["interrupted"] if by else -signal.SIGKILL) if cut else whole), (state, ran)
        if cut:
            begun = [path.name for path in proj.hunts.glob("**/store/*")]
            assert any(name.endswith(arm.split(":")[0]) for name in begun), (state, begun)
        return proj

    return copy


def as_it_was(proj: Project) -> tuple[int, list[str], dict[str, bytes]]:
    """The calls of the agent, by its own count, and every path and file of the project."""
    return len(proj.runs()), paths_under(proj.folder), files_under(proj.folder)


def held(proj: Project, *words: str, **more: object) -> Ran:
    """The command, which must leave the agent uncalled and the project as it was."""
    before = as_it_was(proj)
    ran = cli(proj, *words, PYTHONDONTWRITEBYTECODE="1", **more)  # type: ignore[arg-type]
    after = as_it_was(proj)
    assert after[0] == before[0], f"the agent was called {after[0] - before[0]} times:\n{ran}"
    assert after[1] == before[1], ran
    assert after[2] == before[2], ran
    return ran


@pytest.mark.parametrize(("command", "state"), PAIRS, ids=[f"{command}, {state}" for command, state in PAIRS])
def test_a_dry_run_and_a_no_call_the_agent_never_and_change_nothing(
        command: str, state: str, left: Callable[[str, Path], Project], tmp_path: Path) -> None:
    """Before, `confirm --repeats N` finished a stage that was cut before its reference runs, on a dry run too and
    before it asked; and `hunt` left an empty folder of hunts behind a no, in a project that had none."""
    proj, said = left(state, tmp_path / "own"), SAYS[command][state]
    ran = held(proj, *command.split(), "--dry-run")
    if said == "refused":
        refused_once(ran, CODES["refused"])
        return  # the same refusal comes with no --dry-run: there is no question to say no to
    assert ran.exit == CODES["done"] and verdict(ran)[0] == said, ran
    if said == "plan":
        ran = held(proj, *command.split(), streams=Streams(stdin="pty", keys=(b"n\r",)))
        assert ran.exit == CODES["done"], ran
        assert [block[0].split("  ")[0] for block in results(ran.out)] == ["plan", "stopped"], ran
        assert results(ran.out)[-1][0] == "stopped  nothing was run", ran


def test_a_stage_cut_before_its_reference_runs_is_finished_first_and_can_then_be_asked_again(
        left: Callable[[str, Path], Project], tmp_path: Path) -> None:
    """The refusal is the one a stage with its own runs missing has, and the command it names makes the three
    reference runs that are missing, and shows the plan of asking again next."""
    proj = left("confirm killed before the reference runs", tmp_path / "own")
    assert "desk-1-reference-1" in store_runs(proj, "desk-1")
    before = len(proj.runs())
    refused = cli(proj, "confirm", "--repeats", "9", "--yes")
    line = refused_once(refused, CODES["refused"])
    assert line == refused_once(cli(left("confirm killed in its arms", tmp_path / "arms"), "confirm", "--repeats", "9"),
                                CODES["refused"])
    assert nexts(refused) == ["poisson-break confirm --hunt desk-1"] and len(proj.runs()) == before
    assert cli(proj, *nexts(refused)[0].split()[1:], "--yes").exit == CODES["done"]
    finished = left("confirmed", tmp_path / "whole")
    assert len(proj.runs()) == len(finished.runs()), "the finding's own runs are made, and no other"
    documents = [json_document(cli(one, "confirm", "--repeats", "9", "--dry-run", "--json")) for one in (proj, finished)]
    assert documents[0] == documents[1] and documents[0]["verdict"] == "plan"


@pytest.mark.parametrize("folder", ["break-runs", "kept/of break"])
@pytest.mark.parametrize("state", ["none", "an empty folder of hunts", "a hunt"])
def test_a_new_hunt_that_is_not_started_leaves_nothing(state: str, folder: str, tmp_path: Path) -> None:
    """Before, Ctrl-C at the question left a hunt that never ran, with the number the next one takes; and a no left the
    folder made to hold it. An empty folder that was there stays."""
    proj = project(tmp_path, folder=folder)
    if state != "none":
        (proj.folder / folder).mkdir(parents=True)
    if state == "a hunt":
        assert cli(proj, "hunt", "--yes", PYTHONDONTWRITEBYTECODE="1").exit == CODES["done"]
    assert held(proj, "hunt", streams=Streams(stdin="pty"), interrupt_on="start?").exit == CODES["interrupted"]
    assert held(proj, "hunt", streams=Streams(stdin="pty", keys=(b"n\r",))).exit == CODES["done"]
    unasked = held(proj, "hunt")
    assert unasked.exit == CODES["refused"] and "--yes" in errors(unasked)[0], unasked
