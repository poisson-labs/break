"""`confirm` and `recheck` refuse for a Trace they cannot use in place of their plan, and not after it (#133).

Trace missing, older than Break takes, or answering under another schema: with `--yes`, with `--dry-run`, with neither
and with `--json`, nothing of a plan is printed, the one line is the one the refusal had after the plan, the exit code
is 1, and nothing is run or written. It holds for a first stage and for one that is gone on with, and for `recheck
--old`. What is refused for another reason is still refused for that one, and with a Trace that Break takes the plan is
shown as before.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.commands_hunts import stopped_recheck
from tests.commands_support import (
    MIXED,
    MIXED_CANDIDATES,
    MIXED_SETTINGS,
    Project,
    cli,
    errors,
    files_under,
    nexts,
    prepared,
    project,
    verdict,
)
from tests.test_commands_confirm import stand_in
from tests.test_commands_recheck import with_a_finding

UNFIT = {
    "missing": ({"BREAK_TEST_TRACE_MISSING": "1"}, "Trace is not installed beside Break"),
    "too old": ({"BREAK_TEST_TRACE_VERSION": "0.0.1"}, "Trace 0.0.1 is installed, and this Break reads Trace 0.1.0 or later"),
    "another schema": ({"BREAK_TEST_TRACE_PATCH": '{"*": {"set": {"schema": "poisson-trace.fix-check/9"}}}'},
                       "answered a check of two runs with something other than a poisson-trace.fix-check/2 document"),
}
MODES = (("--yes",), ("--dry-run",), (), ("--yes", "--json"), ("--dry-run", "--json"))
OLD = ("--old", "tests.commands_targets:old_desk")


@pytest.fixture(scope="module")
def hunted(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """A hunt with candidates and no confirm stage."""
    proj = project(tmp_path_factory.mktemp("hunted"), MIXED, **MIXED_SETTINGS)
    prepared(proj, MIXED_CANDIDATES)
    return proj


@pytest.fixture(scope="module")
def finding(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return with_a_finding(tmp_path_factory.mktemp("finding"))


@pytest.fixture(scope="module")
def stopped(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """A confirmed hunt whose recheck stopped partway."""
    return stopped_recheck(tmp_path_factory.mktemp("stopped"))


def _refused_for_trace(proj: Project, tmp_path: Path, how: str, *words: str) -> None:
    env, why = UNFIT[how]
    files, runs = files_under(proj.hunts), len(proj.runs())
    for mode in MODES:
        ran = cli(proj, *words, *mode, **stand_in(proj, tmp_path, **env))
        assert ran.exit == 1, (mode, ran)
        assert "plan" not in ran.out, (mode, ran)
        (one,) = errors(ran)
        assert why in one, (mode, ran)
        assert "Break calls your tools" not in ran.err, "the note that follows a plan"
    assert (files_under(proj.hunts), len(proj.runs())) == (files, runs)


@pytest.mark.parametrize("how", UNFIT)
def test_confirm_refuses_in_place_of_its_plan(hunted: Project, tmp_path: Path, how: str) -> None:
    _refused_for_trace(hunted, tmp_path, how, "confirm")


@pytest.mark.parametrize("how", UNFIT)
@pytest.mark.parametrize("old", [(), OLD], ids=["alone", "beside the old agent"])
def test_recheck_refuses_in_place_of_its_plan(finding: Project, tmp_path: Path, how: str, old: tuple[str, ...]) -> None:
    _refused_for_trace(finding, tmp_path, how, "recheck", *old)


@pytest.mark.parametrize("how", UNFIT)
def test_a_recheck_that_is_gone_on_with_refuses_in_place_of_its_plan(stopped: Project, tmp_path: Path, how: str) -> None:
    _refused_for_trace(stopped, tmp_path, how, "recheck")
    ran = cli(stopped, "recheck", "--dry-run")
    assert ran.exit == 0 and "go on with recheck 1" in verdict(ran)[1], ran


def test_the_line_after_it_is_the_command_itself(hunted: Project, finding: Project, tmp_path: Path) -> None:
    """What to run once Trace is mended, with the words that make it the same command."""
    env = {"BREAK_TEST_TRACE_MISSING": "1"}
    ran = cli(hunted, "confirm", "--yes", **stand_in(hunted, tmp_path, **env))
    assert [line.removeprefix("poisson-break ") for line in nexts(ran)] == ["confirm --hunt desk-1"], ran
    ran = cli(finding, "recheck", *OLD, "--check", "--strict", "--yes", **stand_in(finding, tmp_path, **env))
    assert [line.removeprefix("poisson-break ") for line in nexts(ran)] == [
        f"recheck --hunt desk-1 {' '.join(OLD)} --check --strict"], ran


def test_what_else_is_wrong_is_still_said_first(tmp_path: Path) -> None:
    """No candidate, and no finding: Trace is of no use to either."""
    proj = project(tmp_path, MIXED, **MIXED_SETTINGS)
    prepared(proj, ())
    without = stand_in(proj, tmp_path, BREAK_TEST_TRACE_MISSING="1")
    for words, why in ((("confirm", "--yes"), "candidate"), (("recheck", "--yes"), "has no finding to recheck")):
        ran = cli(proj, *words, **without)
        assert ran.exit == 1, ran
        (one,) = errors(ran)
        assert why in one and "Trace" not in one, ran
