"""A recheck of an agent that now ends runs as "failed" does not read as good news while `[fails] outcomes` lists no such word.

- The first line says how many of the new runs ended "failed" and are not counted as failures, and an `outcomes` row under
  the table gives the count and the line to set. `--json` has `outcomes_counted_ok`, and no such key where there is none.
- It counts the runs made on the agent as it is now. Runs of the reference, or of the agent `--old` names, that ended so are
  not among them, and alone they are not mentioned. The new runs of a finding that ran and had no case to compare are
  counted with the rest.
- The line, put in as printed, makes the next recheck count them. It does not where reference runs ended so too: those stay
  as they were counted, so the row sends the reader back to a hunt on the agent as it was. With `--old` both sides run now.
- No phrase, no rate and no exit code is another than it was, under `--check` and `--strict` too.

The desk ends exactly the shares of an arm's 48 runs that `ends.json` gives for the arm's fault with the words it gives, the
same runs each time, so nothing here hangs on a draw.
"""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cases, cli, detail, json_document, project, result_of
from tests.look_support import TERMINALS, Ran, strip

DESK = '''
import json
import signal
from collections import Counter
from pathlib import Path

from poisson_prove import Episode

runs = Counter()


def look_up(order):
    return order


def answer(cfg, ends):
    word = "done"
    try:
        look_up(cfg["id"])
    except Exception as wrong:
        # the nth of the four runs of each of twelve cases, spread over the arm
        at = ((int(cfg["id"][1:]) - 1) * 4 + runs[cfg["id"], wrong.kind] % 4) * 29 % 48
        runs[cfg["id"], wrong.kind] += 1
        for ended, share in ends[wrong.kind].items():
            if 0 <= at < share * 48:
                word = ended
            at -= share * 48
    if ends.get("stops at") == [cfg["id"], runs[cfg["id"], "timeout"]]:
        signal.raise_signal(signal.SIGINT)
    return Episode(outcome=word, t=0.0, horizon=1.0, meta={"reply": "done"})


def desk(cfg, seed):
    return answer(cfg, json.loads(Path("ends.json").read_text(encoding="utf-8")))


def before(cfg, seed):
    return answer(cfg, json.loads(Path("before.json").read_text(encoding="utf-8")))
'''
KINDS = ("error", "timeout")
RUNS = 96  # two findings, twelve cases, four repeats
#: `unresolved` is the word the settings list.
HALF = {"unresolved": 0.5}
CAUGHT = {"failed": 1.0}
MENDED: Mapping[str, float] = {}
SAID = ', with {} of 96 new runs that ended "failed" not counted as failures'
LINE = 'outcomes = ["unresolved", "failed"]'
ROW = '{} of 96 new runs ended "failed", which is counted as no failure; if it is one, set ' f"{LINE} under [fails] in break.toml and "


def ends(proj: Project, error: Mapping[str, float], timeout: Mapping[str, float], file: str = "ends.json", **more: Any) -> None:
    (proj.folder / file).write_text(json.dumps({"error": error, "timeout": timeout, **more}), encoding="utf-8")


def searched(folder: Path, error: Mapping[str, float], timeout: Mapping[str, float]) -> Project:
    """Two candidates, each a fault under which the desk ended so when it was hunted."""
    proj = project(folder, cases(12), entry="desk:desk", confirm={"repeats": 4}, vary={"tools": list(KINDS)},
                   search={"cases_per_condition": 12, "runs": 100}, tools={"look_up": {"class": "read", "at": "desk:look_up"}})
    (proj.folder / "desk.py").write_text(DESK, encoding="utf-8")
    ends(proj, error, timeout)
    ran = cli(proj, "hunt", "--yes")
    assert ran.exit == CODES["done"] and "found  2 candidates in " in ran.out, ran
    return proj


def hunted(folder: Path, error: Mapping[str, float], timeout: Mapping[str, float]) -> Project:
    """The same two, confirmed on the same desk."""
    proj = searched(folder, error, timeout)
    ran = cli(proj, "confirm", "--yes")
    assert ran.exit == CODES["done"] and ran.out.count("  confirmed  ") == 2, ran
    return proj


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """A desk that failed half its runs under each fault, as the settings count a failure, and ended none "failed"."""
    return hunted(tmp_path_factory.mktemp("made"), HALF, HALF)


@pytest.fixture(scope="module")
def made_too(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """The same, with a quarter of the runs under each fault ended "failed" already."""
    return hunted(tmp_path_factory.mktemp("made-too"), *[{**HALF, "failed": 0.25}] * 2)


@pytest.fixture
def desk(made: Project, tmp_path: Path) -> Project:
    return copied(made, tmp_path)


@pytest.fixture
def desk_too(made_too: Project, tmp_path: Path) -> Project:
    return copied(made_too, tmp_path)


def copied(made: Project, tmp_path: Path) -> Project:
    shutil.copytree(made.folder, tmp_path / "project")
    shutil.copytree(made.home, tmp_path / "home")
    return Project(folder=tmp_path / "project", home=tmp_path / "home", runs_log=tmp_path / "runs.jsonl")


def recheck(proj: Project, *words: str, code: str = "done") -> Ran:
    ran = cli(proj, "recheck", "--yes", *words)
    assert ran.exit == CODES[code], ran
    return ran


def first(ran: Ran) -> str:
    return result_of(ran, "rechecked")[0]


def row(ran: Ran) -> str | None:
    """What the `outcomes` row says. It stands directly under the table."""
    lines = detail(result_of(ran, "rechecked"))
    found = [at for at, line in enumerate(lines) if line.split()[:1] == ["outcomes"]]
    assert len(found) <= 1, ran
    if not found:
        return None
    assert re.match(r"  2  tool:", lines[found[0] - 1]), ran
    return lines[found[0]].split(None, 1)[1]


def listing(proj: Project) -> None:
    text = proj.settings.read_text(encoding="utf-8")
    assert text.count('"outcomes" = ["unresolved"]') == 1, text
    proj.settings.write_text(text.replace('"outcomes" = ["unresolved"]', LINE), encoding="utf-8")


def test_the_first_line_and_a_row_say_which_new_runs_were_not_counted(desk: Project) -> None:
    ends(desk, CAUGHT, CAUGHT)
    ran = recheck(desk, "--check", "--strict")
    assert first(ran) == "rechecked  2 of 2 findings now fail less" + SAID.format(96)
    assert row(ran) == ROW.format(96) + "recheck again"
    document = json_document(recheck(desk, "--check", "--json"))
    assert document["sentence"] == "2 of 2 findings now fail less" + SAID.format(96)
    assert document["outcomes_counted_ok"] == [{"outcome": "failed", "runs": 96}]
    assert document["passed"] is True
    assert [(one["phrase"], one["rate_before"], one["rate_now"]) for one in document["findings"]] == [("fails less", 0.5, 0.0)] * 2

    listing(desk)
    again = recheck(desk, "--check", code="check")
    assert first(again) == "rechecked  2 of 2 findings now fail more, 0 fail less" and row(again) is None, again
    assert "outcomes_counted_ok" not in json_document(recheck(desk, "--json"))


@pytest.mark.parametrize(("error", "timeout", "begins", "runs", "code"), [
    pytest.param({"failed": 0.25}, MENDED, "2 of 2 findings now fail less", 12, "done", id="some, of one finding"),
    pytest.param({"unresolved": 1.0}, CAUGHT, "1 of 2 findings now fails more, 1 fails less", 48, "check", id="beside one that fails more"),
    pytest.param({**HALF, "failed": 0.5}, HALF, "0 of 2 findings now fail less", 24, "done", id="where none fails less"),
])
def test_it_is_said_after_whatever_the_line_counts(desk: Project, error: Mapping[str, float], timeout: Mapping[str, float],
                                                  begins: str, runs: int, code: str) -> None:
    ends(desk, error, timeout)
    ran = recheck(desk, "--check", code=code)
    assert first(ran) == f"rechecked  {begins}{SAID.format(runs)}"
    said = row(ran)
    assert said is not None and said.startswith(f'{runs} of 96 new runs ended "failed", which is counted as no failure'), ran


@pytest.mark.parametrize("now", [
    pytest.param(MENDED, id="mended"),
    pytest.param({"escalated": 1.0}, id="another word"),
])
def test_with_no_run_ended_failed_nothing_is_said(desk: Project, now: Mapping[str, float]) -> None:
    ends(desk, now, now)
    ran = recheck(desk, "--check")
    assert first(ran) == "rechecked  2 of 2 findings now fail less" and row(ran) is None, ran
    assert "outcomes_counted_ok" not in json_document(recheck(desk, "--json"))


def test_a_reference_run_that_ended_so_is_not_said_to_be_new(desk_too: Project) -> None:
    ends(desk_too, MENDED, MENDED)
    ran = recheck(desk_too)
    assert first(ran) == "rechecked  2 of 2 findings now fail less" and row(ran) is None and '"failed"' not in ran.out, ran
    assert "outcomes_counted_ok" not in json_document(recheck(desk_too, "--json"))


def test_where_reference_runs_ended_so_too_the_row_asks_for_a_new_hunt(desk_too: Project) -> None:
    """With the line set, a recheck compares runs counted by it with a reference that was not, and an agent that nobody
    changed fails more."""
    ends(desk_too, CAUGHT, {"failed": 0.5})
    ran = recheck(desk_too)
    assert first(ran) == "rechecked  2 of 2 findings now fail less" + SAID.format(72)
    assert row(ran) == ROW.format(72) + ("hunt again with the agent as it was before the fix, then confirm and recheck, since 24 of 96 "
                                         "reference runs ended so too")
    assert json_document(recheck(desk_too, "--json"))["outcomes_counted_ok"] == [{"outcome": "failed", "runs": 72}]

    ends(desk_too, *[{**HALF, "failed": 0.25}] * 2)
    listing(desk_too)
    held = json_document(recheck(desk_too, "--json"))["findings"]
    assert [(one["rate_before"], one["rate_now"]) for one in held] == [(0.5, 0.75)] * 2


@pytest.mark.parametrize(("before", "now", "runs"), [
    pytest.param(HALF, CAUGHT, 96, id="the new side alone"),
    pytest.param({**HALF, "failed": 0.25}, MENDED, 0, id="the old side alone"),
    pytest.param({**HALF, "failed": 0.25}, {"failed": 0.5}, 48, id="both"),
])
def test_beside_the_old_agent_the_new_side_alone_is_counted(desk_too: Project, before: Mapping[str, float], now: Mapping[str, float],
                                                           runs: int) -> None:
    """Both sides run now, so a recheck again counts both by the line, whatever the reference holds."""
    ends(desk_too, before, before, file="before.json")
    ends(desk_too, now, now)
    ran = recheck(desk_too, "--old", "desk:before")
    assert first(ran) == "rechecked  2 of 2 findings now fail less" + (SAID.format(runs) if runs else "")
    assert row(ran) == (ROW.format(runs) + "recheck again" if runs else None), ran
    held = json_document(recheck(desk_too, "--old", "desk:before", "--json"))
    assert held.get("outcomes_counted_ok") == ([{"outcome": "failed", "runs": runs}] if runs else None)


@pytest.mark.parametrize(("which", "again"), [("desk", "recheck"), ("desk_too", "hunt")])
def test_a_recheck_taken_up_after_the_line_is_set_says_what_counts_them(which: str, again: str, request: pytest.FixtureRequest) -> None:
    """The runs it holds keep the outcome they were stored with: here the first finding's. A new recheck counts them, or a new
    hunt where reference runs ended so too."""
    desk = request.getfixturevalue(which)
    ends(desk, CAUGHT, CAUGHT, **{"stops at": ["k1", 1]})
    recheck(desk, code="interrupted")
    ends(desk, CAUGHT, CAUGHT)
    listing(desk)
    ran = recheck(desk)
    assert SAID.format(48) in first(ran), ran
    assert row(ran) == ('48 of 96 new runs ended "failed", counted as no failure when they were made; break.toml lists it now, so a '
                        f"new {again} counts it")


HALVES = '''
import json
from collections import Counter
from pathlib import Path

from poisson_prove import Episode

runs = Counter()


def look_up(order):
    return order


def answer(cfg, half):
    """Under `error` it ends the runs of one half of the cases "failed" and hands back nothing on the other."""
    try:
        look_up(cfg["id"])
    except Exception as wrong:
        runs[wrong.kind] += 1
        if wrong.kind == "error" and (half or runs["error"] > Path("reference").exists() * 6 > 0):
            return Episode(outcome="failed", t=0.0, horizon=1.0) if (int(cfg["id"][1:]) > 3) == (half != "first") else None
        return Episode(outcome="unresolved", t=0.0, horizon=1.0)
    return Episode(outcome="done", t=0.0, horizon=1.0)


def desk(cfg, seed):
    return answer(cfg, "first" if Path("now").exists() else "")


def before(cfg, seed):
    return answer(cfg, "last")
'''


@pytest.mark.parametrize("beside_old", [True, False])
def test_the_new_runs_of_a_finding_with_no_case_to_compare_are_counted(tmp_path: Path, beside_old: bool) -> None:
    """The old agent, or the reference run where there is none, has a counted run on the last three cases alone, and the new
    one on the first three alone: three runs of six, beside the twelve of the two findings that were compared."""
    proj = project(tmp_path, cases(6), entry="halves:desk", confirm={"repeats": 1}, search={"cases_per_condition": 6},
                   tools={"look_up": {"class": "read", "at": "halves:look_up"}})
    (proj.folder / "halves.py").write_text(HALVES, encoding="utf-8")
    assert cli(proj, "hunt", "--yes").exit == CODES["done"]
    if not beside_old:
        (proj.folder / "reference").touch()
    ran = cli(proj, "confirm", "--yes")
    assert ran.exit == CODES["done"] and "\nconfirmed  3 of 3" in ran.out, ran
    (proj.folder / "now").touch()
    old = ("--old", "halves:before") if beside_old else ()
    ran = recheck(proj, *old)
    assert first(ran) == ('rechecked  0 of 2 findings now fail less, with 3 of 18 new runs that ended "failed" not counted as '
                          "failures"), ran
    (said,) = [line.split(None, 1)[1] for line in detail(result_of(ran, "rechecked")) if line.split()[0] == "outcomes"]
    assert said == ('3 of 18 new runs ended "failed", which is counted as no failure; if it is one, set '
                    f"{LINE} under [fails] in break.toml and " + (
                        "recheck again" if beside_old else "hunt again with the agent as it was before the fix, then confirm and "
                        "recheck, since 3 of 18 reference runs ended so too"))
    held = json_document(recheck(proj, *old, "--json"))
    assert held["outcomes_counted_ok"] == [{"outcome": "failed", "runs": 3}]
    assert [one["condition"] for one in held["not_rechecked"]] == ["tool:look_up#1=error"]


def test_at_a_terminal_the_same(desk: Project) -> None:
    ends(desk, CAUGHT, MENDED)
    out = " ".join(strip(cli(desk, "recheck", "--yes", streams=TERMINALS).out).split())
    assert "2 of 2 findings now fail less" + SAID.format(48) in out and "and recheck again" in out, out


def test_the_page_quotes_the_line() -> None:
    page = " ".join((Path(__file__).parents[1] / "docs" / "recheck.md").read_text(encoding="utf-8").split())
    assert f"`3 of 3 findings now fail less{SAID.replace('96', '{}').format(54, 54)}`" in page


def test_from_python_each_finding_has_both_sides(desk_too: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_break.confirm import recheck as recheck_them
    from poisson_break.hunt import load_target, open_hunt
    from poisson_break.settings import load, read_cases

    ends(desk_too, CAUGHT, MENDED)
    monkeypatch.chdir(desk_too.folder)
    monkeypatch.syspath_prepend(str(desk_too.folder))
    settings = load(Path("break.toml"))
    hunt = open_hunt(settings, target=load_target(settings), cases=read_cases(Path("cases.jsonl")), name="desk-1", existing=True)
    done = {one.condition: (one.ended_failed_before, one.ended_failed_now) for one in recheck_them(hunt)}
    assert done == {"tool:look_up#1=error": (12, 48), "tool:look_up#1=timeout": (12, 0)}
