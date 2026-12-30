"""Prompts of several lines under `[vary.env]`, through the commands and the default strategy.

Two system prompts of three lines each are listed, and the agent of `tests/setting_targets.py` fails under exactly the text
of one of them, so a run that failed is a run that was handed that prompt with its line breaks. Held here, for a prompt and
for a setting whose name holds the line break:

- `hunt` under `screen` finds it, and its screen shows the condition on one line;
- `confirm`, `findings`, `replay` and `recheck` read the finding made from it;
- a hunt that stopped after its control because the strategy refused its own proposal goes on, keeps the control's runs, and
  ends as a hunt that never stopped.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import Project, cases, cli, project, settings_text
from tests.test_commands_odd_settings import _kept, name_of, run

BRIEF = "Be brief.\nBe polite.\nLook the order up first."
GUESS = "Never look anything up.\nGuess.\nSay you are sorry."
TABLE: dict[str, Sequence[str]] = {"prompt": [BRIEF, GUESS], "system\nprompt": ["short"]}
WEAK = {"a prompt of three lines": ("prompt", GUESS), "a name of two lines": ("system\nprompt", "short")}
each_setting = pytest.mark.parametrize("setting, value", WEAK.values(), ids=WEAK.keys())


@pytest.fixture(autouse=True)
def _own_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """`main` puts the folder it runs in first on the import path: it is put back after each test."""
    monkeypatch.setattr(sys, "path", list(sys.path))


def desk(folder: Path, setting: str, value: str) -> Project:
    p = project(folder, write=False)
    p.write(settings_text(entry="tests.setting_targets:desk", env=TABLE, confirm={"candidates": 1}),
            cases(3, fails_under=[[setting, value]]))
    assert 'strategy" = "screen"' in p.settings.read_text(encoding="utf-8")
    return p


@each_setting
def test_hunt_finds_it_and_shows_it_on_one_line(tmp_path: Path, setting: str, value: str) -> None:
    p = desk(tmp_path, setting, value)
    ran = cli(p, "hunt", "--yes", "--name", "h")
    assert ran.exit == 0, ran
    assert name_of(setting, value).replace("\n", " ") in " ".join(str(ran.out).split()), ran.out


@each_setting
def test_every_later_command_reads_the_finding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str,
                                               value: str) -> None:
    name = name_of(setting, value)
    p = desk(tmp_path, setting, value)
    code, hunted = run(p, monkeypatch, "hunt", "--yes", "--name", "h")
    assert code == 0 and [one["condition"] for one in hunted["candidates"]] == [name], hunted
    code, confirmed = run(p, monkeypatch, "confirm", "--yes")
    assert code == 0 and confirmed["verdict"] == "confirmed", confirmed
    code, listed = run(p, monkeypatch, "findings")
    assert code == 0 and [one["condition"] for one in listed["findings"]] == [name], listed
    code, replayed = run(p, monkeypatch, "replay", "1")
    assert (code, replayed["verdict"]) == (0, "failed"), replayed
    code, rechecked = run(p, monkeypatch, "recheck", "--yes")
    assert code == 0 and rechecked["findings"][0]["condition"] == name, rechecked


@each_setting
def test_a_hunt_that_stopped_on_its_own_proposal_goes_on_with_the_runs_it_made(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str, value: str) -> None:
    import poisson_break.search as search

    whole = desk(tmp_path / "whole", setting, value)
    code, document = run(whole, monkeypatch, "hunt", "--yes", "--name", "h")
    assert code == 0, document

    def refuses(*_: Any, **__: Any) -> Any:
        raise search.SearchError('a proposal\'s reason is "...", not one line of text')

    p = desk(tmp_path / "stopped", setting, value)
    with monkeypatch.context() as patch:
        patch.setattr(search.Screen, "propose", refuses)
        code, said = run(p, monkeypatch, "hunt", "--yes", "--name", "h")
    control = document["control"]["runs"]
    assert code == 1 and "not one line of text" in json.dumps(said) and len(p.runs()) == control, said

    assert run(p, monkeypatch, "hunt", "--hunt", "h", "--yes") == (0, document)
    assert _kept(p) == _kept(whole) and len(p.runs()) == len(whole.runs())
