"""A finding `recheck --fixed` cannot check turns the build red and says why: a fix taken out could hide there.

- **Known before a run:** its file is gone or cannot be read, a case of it is gone, its tool is off or has no line, or it
  was judged by a check of the team's own that `[fails]` no longer names. The plan says so, no run of it is made, and the
  other findings are checked as ever.
- **Known only after:** its fault landed in no run and Break no longer reaches the tool, for want of a `wrap` line or
  because the code holds the tool where Break cannot replace it. `doctor --run` comes next.
- Each is green when the finding is excepted, and still shown with its reason.
- Cases added, moved or put in another order are fine, and so is a fix that stops calling a tool Break still reaches.

In every repository here the fix is in, so the red is for the reason named and for nothing the agent did.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.commands_support import Project
from tests.fixed_support import (
    BREAKS, BROKEN, FIXED, HOLDS, UNCHECKED, agent, checkout, counts, everywhere, finding, gate, hunted, orders,
    plan_block, put, result_block, screen, swap, tool_file, verdicts)

FILE = "break-runs/desk-1/findings/2.toml"
LINE = '"lookup_order" = { "class" = "read", "at" = "tools:lookup_order" }'
TIMEOUT = "tool:lookup_order#1=timeout"
DOCTOR = ["poisson-break doctor --run"]


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """Two findings on one tool, an error and a timeout, and the fix for both in."""
    made = hunted(tmp_path_factory.mktemp("two"), findings=2, vary={"tools": ["error", "timeout"]})
    put(made, "desk.py", FIXED)
    return made


@pytest.fixture(scope="module")
def wrapped(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """One finding on a tool Break reaches by a `wrap` line, and the fix in."""
    files = {"desk.py": BROKEN, "tools.py": tool_file("lookup_order", wrapped=True)}
    made = hunted(tmp_path_factory.mktemp("wrapped"), files, tools={"lookup_order": "read"})
    put(made, "desk.py", FIXED)
    return made


@pytest.fixture
def clone(two: Project, tmp_path: Path) -> Project:
    return checkout(two, tmp_path / "clone")


def write_cases(clone: Project, *wanted: str, file: str = "cases.jsonl") -> None:
    put(clone, file, "".join(json.dumps(case) + "\n" for case in orders(*wanted)))


# ---------------------------------------------------------------------------
# known before a run
# ---------------------------------------------------------------------------


def file_gone(clone: Project) -> None:
    (clone.folder / FILE).unlink()


def file_unreadable(clone: Project) -> None:
    put(clone, FILE, "number = [\n")


def case_gone(clone: Project) -> None:
    """The finding is of all three orders, and the other one of the two that are left."""
    swap(clone, FILE.replace("2.toml", "1.toml"), 'cases = ["c4821", "c4822", "c4823"]', 'cases = ["c4821", "c4822"]')
    write_cases(clone, "4821", "4822")


BEFORE: dict[str, tuple[Callable[[Project], None], str, str]] = {
    "its file is gone": (file_gone, "its file, findings/2.toml, is gone: put it back, or name 2 in --except",
                         "its file, findings/2.toml, is gone: put it back"),
    "its file cannot be read": (file_unreadable, *['finding 2 of the hunt "desk-1" could not be read from 2.toml'] * 2),
    "a case of it is gone": (case_gone, *["case c4823 is not in cases.jsonl"] * 2),
}


@pytest.mark.parametrize("reason", BEFORE)
def test_one_that_cannot_be_checked_is_red_and_the_other_is_checked(clone: Project, reason: str) -> None:
    change, why, when_excepted = BEFORE[reason]
    change(clone)
    doc = gate(clone, exit="check")
    one = finding(doc, 2)
    assert verdicts(doc) == [HOLDS, UNCHECKED] and one["condition"] == TIMEOUT, doc
    said = one["why"]
    assert said.startswith(why) if reason == "its file cannot be read" else said == why, doc
    assert doc["sentence"] == f"1 of 2 findings could not be checked: {said}" and "next" not in doc, doc
    assert {one[key] for key in ("failed", "counted", "failed_clean", "counted_clean", "landed", "p", "adjusted_p")} == {None}, doc
    held = finding(doc, 1)
    assert held["counted"] == held["counted_clean"] and len(clone.runs()) == 2 * held["counted"], "no run of it is made"

    ran = screen(clone, exit="check")
    row = f"  not checked  2 {TIMEOUT}: {said}"
    assert row in result_block(ran) and row in plan_block(ran), ran
    assert plan_block(ran)[0] == "plan  check that 2 findings stay fixed, on the agent as it is now", ran

    excepted = gate(clone, "--except", "2", exit="done")
    assert excepted["sentence"] == "1 of 1 finding stays fixed" and excepted["notes"] == [], excepted
    assert verdicts(excepted) == [HOLDS, UNCHECKED], excepted
    given = finding(excepted, 2)["why"]
    assert given.startswith(when_excepted) if reason == "its file cannot be read" else given == when_excepted, excepted


def test_every_file_of_the_hunt_s_findings_gone(clone: Project) -> None:
    for number in (1, 2):
        (clone.hunt("desk-1") / "findings" / f"{number}.toml").unlink()
    (clone.hunt("desk-1") / "findings").rmdir()
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [UNCHECKED] * 2 and doc["clean"] == {"failed": 0, "counted": 0} and clone.runs() == [], doc
    assert doc["sentence"].startswith("2 of 2 findings could not be checked"), doc


@pytest.mark.parametrize("line, why", [
    ('"lookup_order" = "off"', f'"{TIMEOUT}" names "lookup_order", which is off: Break never touches it, so the change '
                               'could do nothing'),
    ('"find_order" = "read"', f'"{TIMEOUT}" names "lookup_order", which the settings do not class as read, write or off'),
])
def test_its_tool_is_off_or_has_no_line(clone: Project, line: str, why: str) -> None:
    file_gone(clone)
    swap(clone, FILE.replace("2.toml", "1.toml"), "#1=error", "#1=timeout")
    swap(clone, "break.toml", LINE, line)
    doc = gate(clone, "--except", "2", exit="check")
    assert finding(doc, 1)["why"] == why and doc["sentence"] == f"1 of 1 finding could not be checked: {why}", doc
    assert clone.runs() == [] and "next" not in doc, doc
    assert finding(gate(clone, "--except", "1,2", exit="done"), 1)["why"] == why


def test_the_team_s_own_check_is_gone(tmp_path: Path) -> None:
    """The check itself, and a word of `outcomes` that would fail the same runs, are both beside the point: the finding
    was judged by the check."""
    own = 'def gave_up(run):\n    return "gave_up_here" if run.outcome == "unresolved" else None\n'
    files = {"desk.py": BROKEN, "tools.py": tool_file("lookup_order"), "checks.py": own}
    made = hunted(tmp_path / "made", files, fails={"outcomes": [], "own": "checks:gave_up"})
    clone = checkout(made, tmp_path / "clone")
    assert verdicts(gate(clone, exit="check")) == [BREAKS]
    put(clone, "desk.py", FIXED)
    assert verdicts(gate(clone, exit="done")) == [HOLDS]
    swap(clone, "break.toml", '"own" = "checks:gave_up"\n', "")
    why = "it was judged by your own check, and [fails] names none now: put own back"
    doc = gate(clone, exit="check")
    assert finding(doc, 1)["why"] == why and doc["sentence"] == f"1 of 1 finding could not be checked: {why}", doc
    assert finding(gate(clone, "--except", "1", exit="done"), 1)["why"] == why


@pytest.mark.parametrize("fixed", [True, False])
def test_cases_added_moved_and_put_in_another_order(clone: Project, fixed: bool) -> None:
    """The findings' own cases are run, as often as before, wherever they now are."""
    (clone.folder / "cases.jsonl").unlink()
    write_cases(clone, "4824", "4823", "4820", "4822", "4821", file="more/all_cases.jsonl")
    swap(clone, "break.toml", '"cases" = "cases.jsonl"', '"cases" = "more/all_cases.jsonl"')
    put(clone, "desk.py", FIXED if fixed else BROKEN)
    doc = gate(clone, exit="done" if fixed else "check")
    assert verdicts(doc) == [HOLDS if fixed else BREAKS] * 2, doc
    assert counts(doc) == [(0 if fixed else 15, 15, 0, 15)] * 2 and doc["notes"] == [], doc
    assert {run["order"] for run in clone.runs()} == {"4821", "4822", "4823"}, doc


def test_what_a_new_hunt_may_try_has_no_say(clone: Project) -> None:
    """`[vary]` is for the search: a fault taken out of it is still a fault a finding is held to."""
    swap(clone, "break.toml", '"tools" = ["error", "timeout"]', '"tools" = []')
    put(clone, "desk.py", BROKEN)
    assert verdicts(gate(clone, exit="check")) == [BREAKS, BREAKS]


# ---------------------------------------------------------------------------
# known only after: the tool is out of reach
# ---------------------------------------------------------------------------

NO_WRAP = ("Break no longer reaches lookup_order: no wrap line ran for it, and its line in [tools] has no at, which would "
           "reach it whatever your agent imports")
ELSEWHERE = "no call to lookup_order came through Break, and your code holds it where Break cannot replace it"
OBJECT = "class Tool:\n    def __init__(self, func):\n        self.func = func\n\n\nLOOK = Tool(tools.lookup_order)"
PARTIAL = "import functools\n\nimport tools\n\nLOOK = functools.partial(tools.lookup_order)"


def out_of_reach(clone: Project, why: str, *, place: str = "") -> None:
    doc = gate(clone, exit="check")
    one = finding(doc, 1)
    assert one["verdict"] == UNCHECKED and one["why"].startswith(why) and place in one["why"], doc
    assert place or one["why"] == why, doc
    assert doc["sentence"] == f"1 of 1 finding could not be checked: {one['why']}" and doc["next"] == DOCTOR, doc
    assert (one["landed"], one["failed"], one["counted"]) == (0, 0, 12) and one["adjusted_p"] is None, doc
    assert not any("landed in no run" in note for note in doc["notes"]), "one reason is enough"
    ran = screen(clone, exit="check")
    assert f"  not checked  1 tool:lookup_order#1=error: {one['why']}" in result_block(ran), ran
    excepted = gate(clone, "--except", "1", exit="done")
    assert finding(excepted, 1)["why"] == one["why"] and "next" not in excepted, excepted
    assert not any("--except" in note for note in excepted["notes"]), excepted


def test_its_wrap_line_is_taken_out(wrapped: Project, tmp_path: Path) -> None:
    clone = checkout(wrapped, tmp_path / "clone")
    assert verdicts(gate(clone, exit="done")) == [HOLDS]
    put(clone, "tools.py", tool_file("lookup_order"))
    out_of_reach(clone, NO_WRAP)
    swap(clone, "break.toml", '"lookup_order" = "read"', LINE)
    assert finding(gate(clone, exit="done"), 1)["landed"] == 12, "and with at on its line Break reaches it again"


def test_a_fix_that_stops_importing_the_wrapped_tool_is_red_until_at_says_where_it_is(wrapped: Project, tmp_path: Path) -> None:
    """Break cannot tell it from a `wrap` line taken out."""
    clone = checkout(wrapped, tmp_path / "clone")
    put(clone, "desk.py", agent(tools=(), load=""))
    out_of_reach(clone, NO_WRAP)
    put(clone, "tools.py", tool_file("lookup_order"))
    swap(clone, "break.toml", '"lookup_order" = "read"', LINE)
    doc = gate(clone, exit="done")
    assert verdicts(doc) == [HOLDS] and len(doc["notes"]) == 1 and "landed in no run" in doc["notes"][0], doc


@pytest.mark.parametrize("load, look, place", [
    pytest.param(PARTIAL, "LOOK(order)", "desk:LOOK", id="in a partial"),
    pytest.param(f"import tools\n\n\n{OBJECT}", "LOOK.func(order)", "", id="in an object"),
])
def test_the_code_holds_it_where_break_cannot_replace_it(tmp_path: Path, one: Project, load: str, look: str, place: str) -> None:
    clone = checkout(one, tmp_path / "clone")
    put(clone, "desk.py", agent(load=load, look=look))
    out_of_reach(clone, ELSEWHERE, place=place)


@pytest.fixture(scope="module")
def one(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return hunted(tmp_path_factory.mktemp("one"))


def test_a_place_the_hunt_already_knew_does_not_make_it_red(tmp_path: Path) -> None:
    """The tool was in a partial beside the call the hunt broke. A fix that stops making the call is green, with the note;
    one call moved to a new place of that kind is red."""
    made = hunted(tmp_path / "made", {"desk.py": agent(everywhere("lookup_order"), load=PARTIAL),
                                      "tools.py": tool_file("lookup_order")})
    (reached,) = json.loads((made.hunt("desk-1") / "hunt.json").read_text(encoding="utf-8"))["reached"]
    assert [held["where"] for held in reached["held_elsewhere"]] == ["desk:LOOK"], reached
    clone = checkout(made, tmp_path / "clone")
    put(clone, "desk.py", agent(tools=(), load=PARTIAL))
    doc = gate(clone, exit="done")
    assert verdicts(doc) == [HOLDS] and "next" not in doc, doc
    assert ["landed in no run" in note for note in doc["notes"]] == [True], doc
    put(clone, "desk.py", agent(load=f"{PARTIAL}\nAGAIN = functools.partial(tools.lookup_order)", look="AGAIN(order)"))
    out_of_reach(clone, ELSEWHERE, place="desk:AGAIN")


def test_a_new_place_beside_a_call_break_still_makes_is_nothing(tmp_path: Path, one: Project) -> None:
    """Where the tool is held is asked only when its fault landed in no run."""
    clone = checkout(one, tmp_path / "clone")
    put(clone, "desk.py", agent(load=PARTIAL))
    doc = gate(clone, exit="done")
    assert verdicts(doc) == [HOLDS] and doc["notes"] == [] and finding(doc, 1)["landed"] == 12, doc


def test_one_tool_of_two_out_of_reach(tmp_path: Path) -> None:
    """A finding of two changes: one still lands, and the other's `wrap` line is gone, so they never land together."""
    tools = ("check_policy", "lookup_order")
    made = hunted(tmp_path / "made", {"desk.py": agent(everywhere("lookup_order", "check_policy+lookup_order"), tools=tools),
                                      "tools.py": tool_file(*tools, wrapped=True)}, tools=dict.fromkeys(tools, "read"))
    clone = checkout(made, tmp_path / "clone")
    swap(clone, "break-runs/desk-1/findings/1.toml", '"tool:lookup_order#1=error"',
         '"tool:check_policy#1=error + tool:lookup_order#1=error"')
    assert finding(gate(clone, exit="check"), 1)["landed"] == 12
    put(clone, "desk.py", agent(tools=tools))
    put(clone, "tools.py", tool_file("check_policy") + "\n\n" + tool_file("lookup_order", wrapped=True))
    doc = gate(clone, exit="check")
    assert finding(doc, 1)["why"] == NO_WRAP.replace("lookup_order", "check_policy") and doc["next"] == DOCTOR, doc
