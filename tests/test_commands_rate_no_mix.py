"""A hunt, and the mix it would keep, where there is none to keep or the file that holds it cannot be read.

- BD.48  a hunt with nothing to vary would try nothing, so it is refused before any run, and `doctor` is not ready;
  one that is already there still opens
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
from tests.commands_support import settings_text
from tests.hunt_commit_support import CONFIRMED_CASES, CONFIRMED_SETTINGS, with_a_finding
from tests.rate_support import (AGAIN, RATE, WEIGHTS, about, document_of, drawn, expected, hunt_file, project, rate, rows,
                                said, script)

NOTHING_TO_VARY: dict[str, dict[str, Any]] = {
    "no fault and no operator": {"vary": {"tools": [], "inputs": []}},
    "every tool off": {"tools": {"lookup_order": "off", "check_policy": "off"}},
}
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
def test_bd48_a_hunt_with_nothing_to_vary_is_refused(tmp_path: Path, settings: dict[str, Any]) -> None:
    """BD.48. Before any run, with no folder left, and `doctor` says the same and is not ready."""
    p = plain_project(tmp_path, cases(3, rate=0.5), **settings)
    for words in (("--yes",), ("--dry-run",), ("--yes", "--name", "mine")):
        ran = cli(p, "hunt", *words)
        line = refused_once(ran, 1)
        assert "[vary]" in line and "nothing found" not in ran.out, ran
        assert nexts(ran) == ["poisson-break doctor"]
    assert p.runs() == [] and hunt_names(p) == []
    asked = cli(p, "doctor")
    assert asked.exit == 4, asked
    assert f"not ready  {line.removeprefix('error: ')}\n" in asked.out


@pytest.mark.parametrize("vary", [{"tools": ["error"], "inputs": []}, {"tools": [], "inputs": ["typos"]}],
                         ids=["one fault", "one operator"])
def test_bd48_one_thing_to_vary_is_enough(tmp_path: Path, vary: dict[str, Any]) -> None:
    p = plain_project(tmp_path, cases(3, rate=0.5), vary=vary)
    assert cli(p, "doctor").exit == 0
    assert cli(p, "hunt", "--dry-run").exit == 0


def test_bd48_a_hunt_that_is_there_still_opens_with_nothing_to_vary(tmp_path: Path) -> None:
    """Everything is turned off after the hunt has ended: it says what it found, and runs nothing."""
    p = plain_project(tmp_path, cases(3, weak_to=["error"]), vary={"tools": ["error"], "inputs": []})
    first = cli(p, "hunt", "--yes")
    assert first.exit == 0 and "\nfound  1 candidate" in first.out, first
    made = len(p.runs())
    p.write(settings_text(vary={"tools": [], "inputs": []}))
    again = cli(p, "hunt", "--hunt", "desk-1", "--yes")
    assert again.exit == 0 and "\nfound  1 candidate" in again.out, again
    assert len(p.runs()) == made


def test_bd48_a_named_mix_with_nothing_to_vary_is_for_a_rate_alone(tmp_path: Path) -> None:
    """A mix of "no change" alone needs nothing to vary, so `rate` measures it; a hunt would still try nothing."""
    p = project(tmp_path, weights={"no change": "1"}, vary={"tools": []})
    assert "[vary]" in refused_once(cli(p, "hunt", "--yes"), 1)
    assert rate(p, "--yes").exit == 0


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


def test_bd50_a_hunt_that_is_there_needs_no_mix_file(tmp_path: Path) -> None:
    """BD.50. One hunt gone on with twice from the same start, once with its mix file as it was and once without: every
    command that reads it or goes on with it prints and stores the same both times. It is put back in the same folder,
    since a finding's file and Trace's line name the store by its whole path."""
    p = project(tmp_path, CONFIRMED_CASES, entry="tests.commands_targets:desk", **CONFIRMED_SETTINGS)
    with_a_finding(p)
    before = hunt_file(p, "desk-1")["distribution"]
    assert before is not None
    start = tmp_path / "start"
    shutil.copytree(p.folder, start)
    assert not p.runs_log.exists(), "the runs made so far were made in this process, and noted nowhere"

    def all_of_them() -> tuple[list[tuple[Any, ...]], list[dict[str, Any]], list[str]]:
        said = []
        for words in (("findings",), ("findings", "1"), ("replay", "1"), ("confirm",), ("recheck", "--yes"),
                      ("findings", "--hunt", "desk-1")):
            ran = cli(p, *words)
            assert ran.exit == 0 and errors(ran) == [], ran
            said.append((words, ran.out, notes(ran)))
        return said, p.runs(), store_runs(p, "desk-1")

    whole = all_of_them()
    shutil.rmtree(p.folder)
    shutil.copytree(start, p.folder)
    p.runs_log.unlink()
    spoil(p, "gone")
    assert all_of_them() == whole
    assert hunt_file(p, "desk-1")["distribution"] == before


def test_bd50_a_stopped_hunt_goes_on_with_no_mix_file(tmp_path: Path) -> None:
    """BD.50. `hunt --hunt`, on a hunt stopped in its search: the file it was made beside is gone, and it ends with the
    rows of one that was never stopped."""
    searches: dict[str, Any] = {"search": {"runs": 20, "control_repeats": 2, "cases_per_condition": 2}}
    whole, stopped = project(tmp_path / "whole", **searches), project(tmp_path / "stopped", **searches)
    script(stopped, stop=[7])
    assert cli(whole, "hunt", "--yes").exit == 0 and cli(stopped, "hunt", "--yes").exit == 130
    mix = hunt_file(stopped, "desk-1")["distribution"]
    spoil(stopped, "gone")
    ran = cli(stopped, "hunt", "--hunt", "desk-1", "--yes")
    assert ran.exit == 0 and errors(ran) == [], ran
    made = [sorted((row["meta"]["poisson_break"]["case"], row["meta"]["poisson_break"]["condition"]["name"],
                    int(row["seed"])) for row in stored(p, "desk-1", "search")) for p in (whole, stopped)]
    assert made[0] == made[1] != []
    assert hunt_file(stopped, "desk-1")["distribution"] == mix == document_of(WEIGHTS)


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
