"""`recheck --fixed` at the edges of what a pull request or a folder can hold.

- `over_budget` taken out of `[fails]` with both of its numbers: the word still counts, so a number has to be found for it,
  and it is the hunt's last. Where a number is left in the settings, that one holds.
- The gate's folder is made anew inside the hunt's own. A link in its place, which would empty a folder elsewhere, is
  refused, and what it points to is left as it is.
- A folder of findings with no `hunt.json`, or with one that cannot be read, is refused also where another hunt could be
  held: passed over, its findings would be held by nobody and the build would be green.
- `--except` with nothing after it is a line that lost its numbers, not a line that holds everything.
- Under `--strict` with nothing red but a fault that landed nowhere, the next command shows the calls of that finding.
- An agent that calls a tool `break.toml` does not class stops the gate: nothing was checked.
- Findings confirmed at different counts share the runs with no fault, made as often as the largest count: fewer would
  tell less of the finding that was confirmed on more.
- What an error says is shown and kept nowhere: not in the gate's folder, and not in the log under the home folder.
- The gate empties its own folder and no other: a hunt that somebody keeps in the folder `fixed` is refused by name and
  left as it was. A folder there with no hunt in it is taken.
- A fault that landed in no run where calls of its tool did come through Break: that is said, and not that none did.
- In the folder that hunted, whatever state its store is in, nothing outside `fixed` is written.
- The command that comes after a red build shows a failure: it names the case where `replay` by itself would take one that
  went well.
- What `--help` says of `--hunt` and `--strict` is so with `--fixed` too.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, files_under, json_document, refused_once
from tests.fixed_support import (
    ALWAYS as EVERY_RUN, BREAKS, BROKEN, FIXED, HOLDS, agent, at, checkout, counts, everywhere, gate, hunted, kept, put,
    swap, tool_file, verdicts)

ALWAYS = everywhere("lookup_order")
LOOKS_ON = "for _ in range(6):\n            tools.lookup_order(order)"
OVER = 'also "over_budget" left [fails] after the hunt was made, and still counts as a failure here'


@pytest.fixture(scope="module")
def one(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return hunted(tmp_path_factory.mktemp("one"))


@pytest.fixture
def clone(one: Project, tmp_path: Path) -> Project:
    return checkout(one, tmp_path / "clone")


# ---------------------------------------------------------------------------
# over_budget and its numbers
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def looks_on(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """The finding is an agent that looks seven times where `[fails]` allows three calls."""
    files = {"desk.py": agent(ALWAYS, badly=LOOKS_ON), "tools.py": tool_file("lookup_order")}
    return hunted(tmp_path_factory.mktemp("over"), files, tools=at("lookup_order"),
                  fails={"also": ["over_budget"], "max_tool_calls": 3})


def test_over_budget_that_left_with_its_number_is_held_to_the_hunt_s(looks_on: Project, tmp_path: Path) -> None:
    clone = checkout(looks_on, tmp_path / "clone")
    swap(clone, "break.toml", '"also" = ["over_budget"]', '"also" = []')
    swap(clone, "break.toml", '"max_tool_calls" = 3\n', "")
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [BREAKS] and counts(doc) == [(12, 12, 0, 12)] and doc["notes"] == [OVER], doc
    put(clone, "desk.py", FIXED)
    fixed = gate(clone, exit="done")
    assert verdicts(fixed) == [HOLDS] and fixed["notes"] == [], fixed


def test_over_budget_that_left_with_a_number_kept_is_held_to_that_one(looks_on: Project, tmp_path: Path) -> None:
    clone = checkout(looks_on, tmp_path / "clone")
    swap(clone, "break.toml", '"also" = ["over_budget"]', '"also" = []')
    swap(clone, "break.toml", '"max_tool_calls" = 3', '"max_tool_calls" = 50')
    assert verdicts(gate(clone, exit="done")) == [HOLDS]


# ---------------------------------------------------------------------------
# folders that are not as Break left them
# ---------------------------------------------------------------------------


def test_a_link_in_the_place_of_the_gate_s_folder_is_refused(clone: Project, tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "store").mkdir(parents=True)
    (elsewhere / "store" / "kept.txt").write_text("not Break's", encoding="utf-8")
    (elsewhere / "hunt.json").write_text("{}", encoding="utf-8")
    (clone.hunt("desk-1") / "fixed").symlink_to(elsewhere, target_is_directory=True)
    said = refused_once(cli(clone, "recheck", "--yes", "--fixed"), CODES["refused"])
    assert "fixed" in said and "leads outside" in said, said
    assert (elsewhere / "store" / "kept.txt").read_text(encoding="utf-8") == "not Break's"
    assert (elsewhere / "hunt.json").read_text(encoding="utf-8") == "{}" and clone.runs() == []


@pytest.mark.parametrize("file", [None, "{", '{"schema": "something/9"}'], ids=["gone", "half", "another"])
def test_findings_whose_hunt_file_is_no_hunt_s_are_not_passed_over(clone: Project, file: str | None) -> None:
    """Beside a hunt that would pass by itself, since its fix is in."""
    put(clone, "desk.py", FIXED)
    shutil.copytree(clone.hunt("desk-1"), clone.hunts / "desk-2")
    broken = clone.hunts / "desk-2" / "hunt.json"
    if file is None:
        broken.unlink()
    else:
        broken.write_text(file, encoding="utf-8")
    before = kept(clone)
    said = refused_once(cli(clone, "recheck", "--yes", "--fixed"), CODES["refused"])
    assert "desk-2" in said and clone.runs() == [] and kept(clone) == before, said
    assert verdicts(gate(clone, "--hunt", "desk-1", exit="done")) == [HOLDS], "named on the line, the whole one is held"


# ---------------------------------------------------------------------------
# the line
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("nothing", ["", " ", ","])
def test_except_with_no_number_is_refused(clone: Project, nothing: str) -> None:
    said = refused_once(cli(clone, "recheck", "--yes", "--fixed", "--except", nothing), CODES["refused"])
    assert said == "error: --except takes the numbers of findings with commas between, as in --except 2,5"
    assert clone.runs() == []


def test_strict_and_a_fault_that_landed_nowhere_names_the_replay_next(clone: Project) -> None:
    put(clone, "desk.py", agent(look='"answered from what it knew"'))
    doc = gate(clone, "--strict", exit="check")
    assert verdicts(doc) == [HOLDS] and doc["sentence"] == "the fault of 1 of 1 finding landed in no run", doc
    assert doc["next"] == ["poisson-break replay 1 --hunt desk-1"], doc
    assert "next" not in gate(clone, exit="done")


def test_a_tool_nobody_classed_stops_it(clone: Project) -> None:
    put(clone, "tools.py", tool_file("lookup_order") + "\n\nfrom poisson_break.apply import wrap\n\n\ndef _pay(order):\n"
        '    return "paid"\n\n\npay = wrap("pay", _pay)\n')
    put(clone, "desk.py", agent(look="getattr(tools, tool)(order), tools.pay(order)"))
    ran = cli(clone, "recheck", "--yes", "--fixed", "--json")
    assert ran.exit == CODES["stopped"], ran
    doc = json_document(ran)
    assert doc["verdict"] == "stopped" and "pay" in doc["sentence"] and doc.get("passed") is not True, doc


def test_what_an_error_says_is_kept_in_no_file(clone: Project) -> None:
    """The agent falls over under the fault, and then a check of the team's own falls over on every run."""
    private = "zanzibar"
    put(clone, "desk.py", agent(ALWAYS, badly='raise RuntimeError("zanzi".ljust(6, "b") + "ar")'))
    swap(clone, "break.toml", '"outcomes" = ["unresolved"]', '"outcomes" = ["unresolved"]\n"checks" = ["crashed"]')
    assert verdicts(gate(clone, exit="check")) == [BREAKS]

    def held() -> list[str]:
        return [name for folder in (clone.folder, clone.home) for name, text in files_under(folder).items()
                if private.encode() in text]

    assert (clone.hunt("desk-1") / "fixed" / "store").is_dir() and held() == []
    put(clone, "checks.py", 'def ok(run):\n    raise ValueError("zanzi".ljust(6, "b") + "ar")\n')
    swap(clone, "break.toml", '"run_seconds" = 30', '"run_seconds" = 30\n"own" = "checks:ok"')
    ran = cli(clone, "recheck", "--yes", "--fixed")
    assert ran.exit == CODES["stopped"] and private in ran.out, "the person at the screen is told"
    assert held() == [], "and no file is"


def test_findings_of_different_counts_share_the_runs_with_no_fault(tmp_path: Path) -> None:
    """The second finding was confirmed at 8 runs of an order and the first at 3, which two findings raise to 5."""
    made = hunted(tmp_path / "made", findings=2, vary={"tools": ["error", "timeout"]})
    clone = checkout(made, tmp_path / "clone")
    file = "break-runs/desk-1/findings/2.toml"
    (line,) = [one for one in (clone.folder / file).read_text(encoding="utf-8").splitlines() if one.startswith("repeats = ")]
    swap(clone, file, f"\n{line}\n", "\nrepeats = 8\n")
    doc = gate(clone, exit="check")
    assert counts(doc) == [(15, 15, 0, 24), (24, 24, 0, 24)] and len(clone.runs()) == 24 + 15 + 24, doc


# ---------------------------------------------------------------------------
# the folder the runs are kept in
# ---------------------------------------------------------------------------


def a_hunt(clone: Project) -> None:
    """Somebody's `[output] folder` named the hunt's own folder, and a hunt there was called `fixed`."""
    put(clone, "desk.py", BROKEN)
    swap(clone, "break.toml", '"folder" = "break-runs"', '"folder" = "break-runs/desk-1"')
    assert cli(clone, "hunt", "--yes", "--name", "fixed").exit == CODES["done"]
    swap(clone, "break.toml", '"folder" = "break-runs/desk-1"', '"folder" = "break-runs"')
    put(clone, "desk.py", FIXED)


def a_hunt_of_an_older_break(clone: Project) -> None:
    a_hunt(clone)
    path = clone.hunt("desk-1") / "fixed" / "hunt.json"
    held = json.loads(path.read_text(encoding="utf-8"))
    del held["kind"]
    path.write_text(json.dumps(held), encoding="utf-8")


def a_hunt_that_cannot_be_read(clone: Project) -> None:
    put(clone, "break-runs/desk-1/fixed/hunt.json", "{")
    put(clone, "break-runs/desk-1/fixed/store/kept.txt", "a run")


def a_hunt_called_store(clone: Project) -> None:
    put(clone, "break-runs/desk-1/fixed/store/hunt.json", (clone.hunt("desk-1") / "hunt.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("there", [a_hunt, a_hunt_of_an_older_break, a_hunt_that_cannot_be_read, a_hunt_called_store])
def test_a_hunt_in_the_place_of_the_gate_s_folder_is_left_as_it_is(clone: Project, there: Callable[[Project], None]) -> None:
    there(clone)
    before, runs = kept(clone), len(clone.runs())
    for words in ((), ("--dry-run",)):
        said = refused_once(cli(clone, "recheck", "--yes", "--fixed", *words), CODES["refused"])
        assert "break-runs/desk-1/fixed" in said and "move the hunt" in said, said
    assert kept(clone) == before and len(clone.runs()) == runs


def test_a_folder_there_with_no_hunt_in_it_is_taken(clone: Project) -> None:
    """As a kill leaves it, between emptying the folder and writing its file."""
    put(clone, "desk.py", FIXED)
    put(clone, "break-runs/desk-1/fixed/store/desk-1-recheck-1/manifest.json", "{")
    put(clone, "break-runs/desk-1/fixed/notes.txt", "somebody's")
    for _ in range(2):
        assert verdicts(gate(clone, exit="done")) == [HOLDS]
    assert (clone.hunt("desk-1") / "fixed" / "notes.txt").read_text(encoding="utf-8") == "somebody's"


def partial_control(proj: Project, manifest: Path) -> None:
    """As a kill between the control's last run and its last line leaves it."""
    held = json.loads(manifest.read_text(encoding="utf-8"))
    manifest.write_text(json.dumps({**held, "status": "partial"}), encoding="utf-8")


def no_manifest(proj: Project, manifest: Path) -> None:
    manifest.unlink()


def broken_manifest(proj: Project, manifest: Path) -> None:
    manifest.write_text("{", encoding="utf-8")


def as_it_was(proj: Project, manifest: Path) -> None:
    pass


@pytest.mark.parametrize("state", [as_it_was, partial_control, no_manifest, broken_manifest])
def test_the_hunt_s_own_store_is_only_read(tmp_path: Path, one: Project, state: Callable[[Project, Path], None]) -> None:
    whole = Project(folder=tmp_path / "whole", home=one.home, runs_log=tmp_path / "runs.jsonl", env=dict(one.env))
    shutil.copytree(one.folder, whole.folder)
    put(whole, "desk.py", FIXED)
    state(whole, whole.hunt("desk-1") / "store" / "desk-1-control" / "manifest.json")

    def outside() -> dict[str, bytes]:
        return {name: held for name, held in kept(whole).items() if not name.startswith("break-runs/desk-1/fixed/")}

    before = outside()
    dry = cli(whole, "recheck", "--fixed", "--dry-run")
    assert dry.exit == CODES["done"] and outside() == before, dry
    assert ("from the control stage" in dry.out) is (state in (as_it_was, partial_control)), dry
    assert verdicts(gate(whole, exit="done")) == [HOLDS] and outside() == before


# ---------------------------------------------------------------------------
# a fault that landed in no run
# ---------------------------------------------------------------------------


def test_a_call_that_came_through_break_is_not_denied(tmp_path: Path) -> None:
    """The finding is of the second look-up, which is gone, and a tool of the same function is held in a partial that
    nobody calls. The first look-up came through Break in every run."""
    twice = "(tools.lookup_order(order), tools.lookup_order(order))"
    made = hunted(tmp_path / "made", {"desk.py": agent({"lookup_order": dict.fromkeys(("4821", "4822", "4823"), EVERY_RUN)},
                                                       look=twice), "tools.py": tool_file("lookup_order")})
    clone = checkout(made, tmp_path / "clone")
    swap(clone, "break-runs/desk-1/findings/1.toml", '"tool:lookup_order#1=error"', '"tool:lookup_order#2=error"')
    assert verdicts(gate(clone, exit="check")) == [BREAKS]
    put(clone, "desk.py", agent(load="import functools\n\nimport tools\n\nEXPORT = functools.partial(tools.lookup_order)"))
    doc = gate(clone, exit="done")
    assert verdicts(doc) == [HOLDS] and doc["findings"][0]["landed"] == 0, doc
    (note,) = doc["notes"]
    assert note.startswith("finding 1 (tool:lookup_order#2=error): the fault landed in no run"), doc
    assert "landed in no run" in gate(clone, "--strict", exit="check")["sentence"]


# ---------------------------------------------------------------------------
# the command after a red build
# ---------------------------------------------------------------------------


def only(order: str, runs: int = EVERY_RUN, **others: int) -> str:
    """The fix is out for this order, and for the others as often as it says."""
    return agent({"lookup_order": {order: runs, **{name[1:]: count for name, count in others.items()}}})


def flag(clone: Project, *cases: str) -> None:
    """Trace flagged these cases when the finding was confirmed."""
    file = "break-runs/desk-1/findings/1.toml"
    (line,) = [one for one in (clone.folder / file).read_text(encoding="utf-8").splitlines() if one.startswith("flagged = ")]
    swap(clone, file, f"\n{line}\n", f"\nflagged = {json.dumps(cases)}\n")


@pytest.mark.parametrize("cases", [("c4822", "c4821", "c4823"), ("c4822",), ()], ids=["all", "one", "none"])
def test_the_next_command_is_of_a_case_that_failed(clone: Project, cases: tuple[str, ...]) -> None:
    """Whichever cases Trace flagged, and also where the one that fails now is none of them."""
    flag(clone, *cases)
    put(clone, "desk.py", only("4823"))
    (line,) = gate(clone, exit="check")["next"]
    assert line == "poisson-break replay 1 --hunt desk-1 --case c4823"
    ran = cli(clone, *line.split()[1:])
    assert ran.exit == CODES["done"] and ran.out.startswith("failed  finding 1 on case c4823"), ran


def test_the_next_command_names_the_case_that_failed_most(clone: Project) -> None:
    """None where the case `replay` takes by itself failed too, whether or not it failed most; the first of two that failed
    as often."""
    flag(clone, "c4821", "c4822")
    for desk, named in ((only("4823", o4822=2), " --case c4823"), (only("4823", o4822=EVERY_RUN), " --case c4822"),
                        (only("4823", o4821=1), "")):
        put(clone, "desk.py", desk)
        assert gate(clone, exit="check")["next"] == [f"poisson-break replay 1 --hunt desk-1{named}"], desk


def test_the_next_command_in_the_folder_that_hunted(tmp_path: Path) -> None:
    """There `replay` takes the case that failed most when the finding was confirmed, here the last one, and not the first
    that Trace flagged."""
    made = hunted(tmp_path / "made", {"desk.py": agent({"lookup_order": {"4821": 5, "4822": 5, "4823": EVERY_RUN}}),
                                      "tools.py": tool_file("lookup_order")}, confirm={"repeats": 6})
    flag(made, "c4821", "c4823")
    put(made, "desk.py", only("4823"))
    assert gate(made, exit="check")["next"] == ["poisson-break replay 1 --hunt desk-1"]
    put(made, "desk.py", only("4821"))
    (line,) = gate(made, exit="check")["next"]
    assert line == "poisson-break replay 1 --hunt desk-1 --case c4821"
    assert cli(made, *line.split()[1:]).out.startswith("failed  finding 1 on case c4821")


# ---------------------------------------------------------------------------
# the help
# ---------------------------------------------------------------------------


def test_the_help_is_true_of_a_gate(clone: Project) -> None:
    said = " ".join(cli(clone, "recheck", "--help").out.split())
    assert "the latest hunt when left out, and with --fixed the only one that has findings" in said, said
    assert ("left out, only a finding that fails more fails it, and with --fixed one that breaks the agent or could not be "
            "checked") in said, said
    assert "with --fixed the only one" not in " ".join(cli(clone, "confirm", "--help").out.split())
