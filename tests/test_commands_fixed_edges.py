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
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, files_under, json_document, refused_once
from tests.fixed_support import (
    BREAKS, FIXED, HOLDS, agent, at, checkout, counts, everywhere, gate, hunted, kept, put, swap, tool_file, verdicts)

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
