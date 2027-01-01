"""The first line says it where the agent fails with nothing changed: of `hunt`, `findings`, `doctor --run` and `confirm`.

- `hunt` that found nothing, and `findings` with none to list, end their first line with how many of the cases were set
  aside for failing every run. Where that is every case, `findings` names `poisson-break doctor --run`.
- `doctor --run` says in its first line that the first case ended "failed", which is counted as no failure.
- `confirm` of an agent that fails every run of the control says how many, names `poisson-break doctor --run`, and gives no
  number of repeats that would decide, on the screen, in the document and in Python: no candidate can fail more than that.
- The verdict words and the exit codes are what they were, and so is each line where the agent does not fail so.
"""

from __future__ import annotations

import contextlib
from pathlib import Path

import pytest

from tests.commands_support import CODES, WEAK_TO_ERROR, Project, cli, json_document, nexts, opened, project, result_of
from tests.test_commands_hunt_nothing_to_compare import desk, hunt

DOCTOR = ["poisson-break doctor --run"]
SEARCHED = "no condition failed more than the control in {} runs"
ASIDE = "set aside for failing every run with nothing changed"


@pytest.mark.parametrize(("does", "aside"), [
    (["crashes", "gives up", "answers", "answers"], f", and 2 of 4 cases were {ASIDE}"),
    (["crashes", "answers", "answers"], f", and 1 of 3 cases was {ASIDE}"),
    (["answers", "answers"], ""),
], ids=["half", "one", "none"])
def test_hunt_and_findings_say_how_many_cases_were_set_aside(tmp_path: Path, does: list[str], aside: str) -> None:
    proj = desk(tmp_path, does)
    ran = hunt(proj)
    said = json_document(hunt(proj, "--hunt", "desk-1", "--json"))
    assert said["sentence"] == SEARCHED.format(said["runs"]) + aside
    assert result_of(ran, "nothing found")[0] == f"nothing found  {said['sentence']}" and nexts(ran) == []
    listed = cli(proj, "findings")
    assert listed.exit == CODES["done"] and nexts(listed) == [], listed
    assert result_of(listed, "ok")[0] == f"ok  0 findings in desk-1{aside}", listed


def test_hunt_says_it_after_the_runs_that_ended_failed(tmp_path: Path) -> None:
    proj = desk(tmp_path, ["crashes", {"does": "answers", "ends": "failed"}])
    said = json_document(hunt(proj, "--json"))
    (one,) = said["outcomes_counted_ok"]
    assert said["sentence"] == (f"{SEARCHED.format(said['runs'])}, with {one['runs']} that ended \"failed\" not counted as "
                                f"failures, and 1 of 2 cases was {ASIDE}")


def test_findings_of_a_hunt_in_which_every_run_crashed(tmp_path: Path) -> None:
    proj = desk(tmp_path, ["crashes"] * 3)
    hunt(proj)
    ran = cli(proj, "findings")
    assert ran.exit == CODES["done"] and nexts(ran) == DOCTOR, ran
    assert result_of(ran, "ok")[0] == f"ok  0 findings in desk-1, and 3 of 3 cases were {ASIDE}", ran
    document = json_document(cli(proj, "findings", "--json"))
    assert (document["verdict"], document["findings"], document["next"]) == ("ok", [], DOCTOR), document


@pytest.mark.parametrize(("ends", "adds"), [
    ("failed", ', and its first case, k1, ended "failed" with nothing changed, which is counted as no failure'),
    ("done", "")])
def test_doctor_says_that_the_first_case_ended_failed(tmp_path: Path, ends: str, adds: str) -> None:
    ran = cli(desk(tmp_path, [{"does": "answers", "ends": ends}]), "doctor", "--run", "--yes")
    assert ran.exit == CODES["done"] and nexts(ran) == ["poisson-break hunt"], ran
    assert result_of(ran, "ready")[0] == f"ready  desk:desk loads, with 1 tool and 1 case{adds}", ran


AGENT = '''
import pathlib

from poisson_break.apply import wrap
from poisson_prove import Episode

look_up = wrap("lookup_order", lambda order: "shipped")
AT = pathlib.Path(__file__)


def desk(cfg, seed):
    if AT.with_name("down").exists() and not (AT.with_name("but-one").exists() and cfg["id"] == "k3"):
        raise ConnectionError("no answer")
    try:
        ended = look_up("7") and "resolved"
    except Exception:
        ended = "unresolved"
    return Episode(outcome=ended, t=1.0, horizon=1.0, meta={"reply": "."})
'''


def _then_down(tmp_path: Path) -> Project:
    """A hunt with candidates, of an agent that fails every run by the time they are confirmed."""
    proj = project(tmp_path, WEAK_TO_ERROR, entry="then_down:desk", tools={"lookup_order": "read"})
    (proj.folder / "then_down.py").write_text(AGENT, encoding="utf-8")
    assert result_of(hunt(proj), "found")
    (proj.folder / "down").touch()
    return proj


def test_confirm_of_an_agent_that_fails_every_run_by_then(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_break.confirm import finished_stage

    proj = _then_down(tmp_path)
    ran = cli(proj, "confirm", "--yes")
    said = "the agent failed 9 of 9 runs with nothing changed, so there was nothing to compare"
    assert ran.exit == CODES["done"] and nexts(ran) == DOCTOR, ran
    assert result_of(ran, "nothing confirmed")[0] == f"nothing confirmed  {said}", ran
    assert "would decide" not in ran.out and ran.out.count("too small to tell") == 3, ran
    document = json_document(cli(proj, "confirm", "--json"))
    assert document["sentence"].endswith(said) and document["next"] == DOCTOR, document
    assert [(one["verdict"], one["repeats_needed"]) for one in document["candidates"]] == [("too small to tell", None)] * 3
    monkeypatch.syspath_prepend(str(proj.folder))
    with contextlib.chdir(proj.folder):
        stage = finished_stage(opened(proj, "desk-1"))
    assert stage is not None and [(one.repeats_needed, one.inputs_needed) for one in stage.tested] == [(None, None)] * 3
    # the command it names says what is wrong
    told = cli(proj, *DOCTOR[0].split()[1:], "--yes")
    assert told.exit == CODES["check"] and "ConnectionError: no answer" in told.out, told


def test_confirm_says_the_repeats_where_one_case_still_passes(tmp_path: Path) -> None:
    proj = _then_down(tmp_path)
    (proj.folder / "but-one").touch()
    document = json_document(cli(proj, "confirm", "--yes", "--json"))
    small = [one for one in document["candidates"] if one["verdict"] == "too small to tell"]
    assert small and all(one["repeats_needed"] for one in small), document
    assert " more than the control (0.667)" in document["sentence"] and document.get("next", []) != DOCTOR, document
