"""A hunt, and the mix it would keep, where there is none to keep or the file that holds it cannot be read.

- BD.48  a hunt with nothing to vary has no mix, and runs as it did before there was one to keep
- BD.49  a new hunt is refused where `[rate] mix` names a file that is missing or bad, in the words `rate` uses
- BD.50  a hunt or a rate that is already there keeps the mix it was made with, so a file lost or spoiled since stops
  none of the commands that read or finish it; only `rate --again`, which needs the file, is refused
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import (Project, cases, cli, errors, files_under, hunt_names, json_document, nexts, notes,
                                    refused_once, store_runs, stored)
from tests.commands_support import project as plain_project
from tests.hunt_commit_support import CONFIRMED_CASES, CONFIRMED_SETTINGS, with_a_finding
from tests.rate_support import (AGAIN, RATE, about, document_of, drawn, expected, hunt_file, module, project, rate, rows,
                                said, script)

NOTHING_TO_VARY: dict[str, dict[str, Any]] = {
    "no fault and no operator": {"vary": {"tools": [], "inputs": []}},
    "every tool off": {"tools": {"lookup_order": "off", "check_policy": "off"}},
}
#: What such a hunt stored before a hunt kept a mix: its control, run twice on each of three cases, and nothing else.
ROWS = [("k1", 1467971249, "failed"), ("k1", 2969759836, "failed"), ("k2", 1766094360, "ok"),
        ("k2", 3593368972, "failed"), ("k3", 2128894129, "failed"), ("k3", 3356718482, "ok")]
#: A mix file that was read once and cannot be now.
SPOILED = {"gone": None, "not a mix": "[weights\n", "a tool the settings do not name": """\
schema = "poisson_break.distribution/1"
[weights]
"tool:send_email#1=error" = 1
"""}
#: What of each file a refusal has to name.
NAMED = {"gone": "mix.toml", "not a mix": "mix.toml", "a tool the settings do not name": "tool:send_email#1=error"}


def spoil(p: Project, how: str) -> None:
    text = SPOILED[how]
    if text is None:
        (p.folder / "mix.toml").unlink()
    else:
        (p.folder / "mix.toml").write_text(text, encoding="utf-8")


def kept(hunt: str, mix: str, draws: int) -> str:
    return f"note: the mix break.toml names cannot be read. {hunt} keeps its own: the mix {mix[:12]}, {draws} draws."


# ---------------------------------------------------------------------------
# BD.48
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("settings", NOTHING_TO_VARY.values(), ids=NOTHING_TO_VARY)
def test_bd48_a_hunt_with_nothing_to_vary_runs_as_it_did(tmp_path: Path, settings: dict[str, Any]) -> None:
    """BD.48. The same verdict, exit code and rows, and a file that says there is no mix."""
    p = plain_project(tmp_path, cases(3, rate=0.5), **settings)
    ran = cli(p, "hunt", "--yes")
    assert ran.exit == 0 and errors(ran) == []
    assert "\nnothing found  no condition failed more than the control in 6 runs\n" in ran.out
    assert store_runs(p, "desk-1") == ["desk-1-control"]
    assert sorted((row["meta"]["poisson_break"]["case"], int(row["seed"]), row["outcome"])
                  for row in stored(p, "desk-1", "control")) == ROWS

    held = hunt_file(p, "desk-1")
    assert (held["kind"], held["distribution"]) == ("hunt", None)
    assert module().distribution_of(p.hunt("desk-1")) is None
    for row in stored(p, "desk-1", "control"):
        answer = module().base_probability(row["meta"]["poisson_break"], p.hunt("desk-1"))
        assert (answer.state, answer.weight, answer.total, answer.distribution, answer.kind, answer.probability_kind) \
            == ("no_mix", None, None, None, None, "not_drawn")


def test_bd48_a_mix_that_is_named_is_kept_with_nothing_to_vary(tmp_path: Path) -> None:
    """BD.48 is for a hunt with no mix named. One of "no change" alone needs nothing to vary."""
    p = project(tmp_path, weights={"no change": "1"}, vary={"tools": []})
    assert cli(p, "hunt", "--yes").exit == 0
    assert hunt_file(p, "desk-1")["distribution"] == document_of({"no change": "1"})


# ---------------------------------------------------------------------------
# BD.49
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("how", SPOILED)
def test_bd49_a_new_hunt_is_refused_without_the_mix_it_would_keep(tmp_path: Path, how: str) -> None:
    """BD.49. Before any run, with no folder left, in the words `rate` has for the same file."""
    p = project(tmp_path)
    spoil(p, how)
    for words in (("--yes",), ("--dry-run",), ("--yes", "--name", "mine")):
        line = refused_once(cli(p, "hunt", *words), 1)
        assert NAMED[how] in line
        assert line == refused_once(rate(p, "--yes"), 1)
    assert p.runs() == [] and hunt_names(p) == []


# ---------------------------------------------------------------------------
# BD.50
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["gone", "a tool the settings do not name"])
def test_bd50_a_hunt_that_is_there_needs_no_mix_file(tmp_path: Path, how: str) -> None:
    """BD.50. Two copies of one hunt, one with its mix file as it was and one without: every command that reads it or
    goes on with it prints and stores the same in both."""
    whole = project(tmp_path / "whole", CONFIRMED_CASES, entry="tests.commands_targets:desk", **CONFIRMED_SETTINGS)
    with_a_finding(whole)
    spoiled = Project(folder=tmp_path / "spoiled" / "project", home=tmp_path / "spoiled" / "home",
                      runs_log=tmp_path / "spoiled" / "runs.jsonl")
    shutil.copytree(tmp_path / "whole", tmp_path / "spoiled")
    spoil(spoiled, how)
    before = hunt_file(whole, "desk-1")["distribution"]
    assert before is not None

    for words in (("findings",), ("findings", "1"), ("replay", "1"), ("confirm",), ("recheck", "1", "--yes"),
                  ("hunt", "--hunt", "desk-1", "--yes"), ("findings", "--hunt", "desk-1")):
        there, here = cli(whole, *words), cli(spoiled, *words)
        assert here.exit == there.exit == 0, here
        assert (here.out, notes(here), errors(here)) == (there.out, notes(there), [])
    assert spoiled.runs() == whole.runs() != []
    assert store_runs(spoiled, "desk-1") == store_runs(whole, "desk-1")
    assert hunt_file(spoiled, "desk-1")["distribution"] == before


@pytest.mark.parametrize("how", SPOILED)
def test_bd50_a_stopped_rate_finishes_under_the_mix_it_keeps(tmp_path: Path, how: str) -> None:
    """BD.50. The rows it would have had, with one note."""
    p = project(tmp_path)
    script(p, stop=[31])
    assert rate(p, "--yes").exit == 130
    mix = hunt_file(p)["distribution"]
    spoil(p, how)
    ran = rate(p, "--yes", "--json")
    assert ran.exit == 0, ran
    note = kept(RATE, mix["id"], 50)
    assert note in notes(ran) and json_document(ran)["notes"] == [note.removeprefix("note: ")]
    assert drawn(p) == expected(p) and len(rows(p)) == 50
    assert hunt_file(p)["distribution"] == mix and about(p)["state"] == "finished"


@pytest.mark.parametrize("how", SPOILED)
def test_bd50_an_ended_rate_is_shown_and_no_new_one_is_made(tmp_path: Path, how: str) -> None:
    """BD.50. The stored result, with one note; `--again` would need the file, and is refused in the words a first rate
    is refused with."""
    p = project(tmp_path)
    first = rate(p, "--yes")
    assert first.exit == 0, first
    mix = hunt_file(p)["distribution"]["id"]
    spoil(p, how)
    before = files_under(p.hunts)
    for words in ((), ("--hunt", RATE)):
        ran = rate(p, *words)
        assert (ran.exit, ran.out.splitlines()) == (0, said(first))
        assert notes(ran) == [kept(RATE, mix, 50)]
    ran = rate(p, "--again", "--yes")
    assert NAMED[how] in refused_once(ran, 1)
    assert AGAIN not in nexts(ran), "the same command would meet the same file"
    assert files_under(p.hunts) == before and len(p.runs()) == 50
