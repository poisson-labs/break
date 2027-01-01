"""Hunts and a rate that Break 0.3.8 made are read, taken up and finished as 0.3.8 does it.

`tests/made_by_0_3_8/hunts.zip` holds one project folder, written by `poisson-break` 0.3.8 as installed from PyPI, with
the desk of `tests/commands_targets.py` as the agent, three cases weak to `error`, each run priced at $0.001:

- `desk-1`: `hunt --yes` and `confirm --yes`, one finding, and then `recheck --old` stopped by the cap after four of the
  nine runs of its old side;
- `desk-2`: `hunt --yes`, stopped by the cap after two runs of its search;
- `desk-rate-1`: `rate --yes`, stopped by the cap after three of its fifty draws.

Its runs hold neither the agent's version nor the function that was called, and the old side's manifest names the
settings' function, which is not the one that ran there. Nothing in the archive was edited afterwards.
`tests/made_by_0_3_8/expected.json` is what 0.3.8 itself then printed on a copy with the cap raised, command by command
in the order of `WALK`, and the rows the copy held at the end, with the two folders written as `<folder>` and
`<made in>`.
"""

from __future__ import annotations

import json
import re
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import Store

from tests.commands_support import Project, cli, store_runs, stored
from tests.conftest import REPO

MADE = REPO / "tests" / "made_by_0_3_8"
EXPECTED: dict[str, Any] = json.loads((MADE / "expected.json").read_text(encoding="utf-8"))
MADE_IN = "/".join(("", "private", "tmp", "break-fixture-038", "out", "project"))
VERSION = "0123456789abcdef" * 4
DESK, OLD = "tests.commands_targets:desk", "tests.commands_targets:old_desk"
OLD_SIDE = "desk-1-recheck-1-1-old"

WALK: Mapping[str, tuple[str, ...]] = {
    "findings": ("findings", "--hunt", "desk-1", "--json"),
    "finding_1": ("findings", "1", "--hunt", "desk-1", "--json"),
    "hunt_again": ("hunt", "--hunt", "desk-1", "--yes", "--json"),
    "confirm_again": ("confirm", "--hunt", "desk-1", "--yes", "--json"),
    "replay": ("replay", "1", "--hunt", "desk-1", "--json"),
    "recheck_finished": ("recheck", "--hunt", "desk-1", "--old", OLD, "--yes", "--json"),
    "hunt_finished": ("hunt", "--hunt", "desk-2", "--yes", "--json"),
    "rate_finished": ("rate", "--yes", "--json"),
    "rate_shown": ("rate", "--json"),
}

#: The numbers of a finding in a recheck's document that Trace computes; the rest are Break's.
TRACES_OWN = ("lo", "hi", "p", "adjusted_p", "repeats_needed", "gap_days")


def unpacked(folder: Path) -> Project:
    with zipfile.ZipFile(MADE / "hunts.zip") as archive:
        archive.extractall(folder)
    (folder / "home").mkdir()
    return Project(folder=folder / "project", home=folder / "home", runs_log=folder / "runs.jsonl")


def records(proj: Project) -> dict[str, list[dict[str, Any]]]:
    """Every run's record, by the Prove run it is in."""
    return {run: [row["meta"]["poisson_break"] for row in stored(proj, hunt, run[len(hunt) + 1:])]
            for hunt in ("desk-1", "desk-2", "desk-rate-1") for run in store_runs(proj, hunt)}


def rows(proj: Project) -> dict[str, list[list[Any]]]:
    """Each run's rows as `expected.json` holds them: case, condition, repeat, seed and outcome."""
    return {run: sorted([row["meta"]["poisson_break"]["case"], row["meta"]["poisson_break"]["condition"]["name"],
                         int(row["replicate_index"]), int(row["seed"]), row["outcome"]]
                        for row in stored(proj, hunt, run[len(hunt) + 1:]))
            for hunt in ("desk-1", "desk-2", "desk-rate-1") for run in store_runs(proj, hunt)}


def named(proj: Project, run: str) -> str:
    return str(Store(proj.hunt("desk-1") / "store").manifest(run).target_id)


@pytest.fixture(scope="module")
def walked(tmp_path_factory: pytest.TempPathFactory) -> tuple[Project, dict[str, Any], dict[str, Any]]:
    """The commands of `WALK` run by this version on the archive, the cap raised first, with a version handed over; and
    what the archive's runs held before."""
    proj = unpacked(tmp_path_factory.mktemp("made-by-0-3-8"))
    before = records(proj)
    text = re.sub(r'(?m)^"dollars" = .*$', '"dollars" = 100.0', proj.settings.read_text(encoding="utf-8"))
    proj.settings.write_text(text, encoding="utf-8")
    return proj, before, {key: cli(proj, *words, POISSON_AGENT_VERSION=VERSION) for key, words in WALK.items()}


def test_the_archive_is_as_0_3_8_wrote_it(tmp_path: Path) -> None:
    proj = unpacked(tmp_path)
    held = records(proj)
    assert {run: len(found) for run, found in held.items()} == {
        "desk-1-control": 6, "desk-1-search": 4, "desk-1-confirm-control": 9, "desk-1-confirm-1": 9,
        "desk-1-reference-1": 9, OLD_SIDE: 4, "desk-2-control": 6, "desk-2-search": 2, "desk-rate-1-rate": 3}
    assert not any("agent_version" in one or "target" in one for found in held.values() for one in found)
    manifests = [json.loads(path.read_text(encoding="utf-8")) for path in proj.hunts.glob("*/store/*/manifest.json")]
    assert len(manifests) == 9 and {one["environment"]["poisson_break_version"] for one in manifests} == {"0.3.8"}
    assert named(proj, OLD_SIDE) == DESK, "0.3.8 named the settings' function for the runs `--old`'s made"


def _comparable(text: str, folder: Path) -> Any:
    """What a command printed under `--json`, less what a clock or Trace put in it, and the version of the Prove that
    worked out a rate's range, which is the one installed."""
    held = json.loads(text.replace(str(folder), "<folder>").replace(MADE_IN, "<made in>"))
    for finding in held.get("findings") or ():
        if isinstance(finding, dict) and "phrase" in finding:
            for key in TRACES_OWN:
                finding.pop(key)
    if isinstance(held.get("result"), dict):
        assert held["result"].pop("prove")
    return json.loads(json.dumps(held), parse_float=lambda number: round(float(number), 9))


def since(key: str, was: dict[str, Any]) -> None:
    """What 0.3.8 did not print: whether a stand-in ran, which the desk's tools do not have, how often each change landed,
    which is in every run here, the notes, and what to do with a rate."""
    def landed(runs: int) -> dict[str, Any]:
        return {"runs": runs, "landed": runs, "not_counted": 0,
                "changes": [{"change": "tool:lookup_order#1=error", "landed": runs}]}

    if key == "replay":
        assert was["calls"]
        for call in was["calls"]:
            call["stand_in_ran"] = False
        was["landing"] = [{"change": "tool:lookup_order#1=error", "landed": True, "call": 1}]
    for candidate in was.get("candidates", ()):
        candidate["landing"] = landed(9 if key == "confirm_again" else 2)
    if key == "recheck_finished":
        for finding in was["findings"]:
            finding.update(landing_before=landed(9), landing_now=landed(9))
    if key in ("confirm_again", "recheck_finished"):
        was["notes"] = []
    if key in ("rate_finished", "rate_shown"):
        was["next"] = ["poisson-break hunt"]


@pytest.mark.parametrize("key", WALK)
def test_each_command_says_what_0_3_8_says(walked: tuple[Project, Any, dict[str, Any]], key: str) -> None:
    proj, _, ran = walked
    said = EXPECTED["said"][key]
    assert ran[key].exit == said["exit"] == 0, ran[key]
    was = _comparable(said["out"], proj.folder)
    since(key, was)
    assert _comparable(ran[key].out, proj.folder) == was


def test_what_was_missing_was_run_on_0_3_8_s_own_seeds(walked: tuple[Project, Any, Any]) -> None:
    proj, _, _ = walked
    assert rows(proj) == EXPECTED["rows"]


def test_the_runs_0_3_8_made_stay_as_they_are_and_those_made_since_have_both(
        walked: tuple[Project, dict[str, Any], Any]) -> None:
    from poisson_break.records import RunRecord

    proj, before, _ = walked
    since = 0
    for run, found in records(proj).items():
        without = [one for one in found if "agent_version" not in one and "target" not in one]
        assert sorted(map(json.dumps, without)) == sorted(map(json.dumps, before.get(run, []))), run
        for one in without:
            read = RunRecord.from_dict(one)
            assert (read.agent_version, read.target) == (None, None)
        called = OLD if run == OLD_SIDE else DESK
        rest = [one for one in found if one not in without]
        assert {(one["agent_version"], one["target"]) for one in rest} <= {(VERSION, called)}, run
        since += len(rest)
    assert since == 5 + 9 + 2 + 47, "the rest of the old side, the new side, the search and the rate"


def test_a_recheck_stopped_on_its_old_side_was_finished_and_no_other_begun(walked: tuple[Project, Any, Any]) -> None:
    proj, _, _ = walked
    assert [run for run in store_runs(proj, "desk-1") if "recheck" in run] == ["desk-1-recheck-1-1", OLD_SIDE]
    assert named(proj, OLD_SIDE) == DESK, "a manifest is written once, by the version that began the run"
