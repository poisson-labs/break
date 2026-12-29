"""The first line, the exit code, the documents and the command that comes next, for each thing `recheck --fixed` can say.

One hunt of four findings stands for all of them: one whose fault breaks the agent, one Break can no longer check, one
that failed by too few runs to tell, and one whose fault lands in no run. They are mended one at a time. `gate` holds the
exit code, `verdict` and `passed` to each other in every step.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, json_document, nexts
from tests.fixed_support import (
    ALWAYS, BREAKS, HOLDS, ORDERS, SMALL, UNCHECKED, agent, at, checkout, everywhere, finding, gate, hunted, numbered, options,
    put, result_block, said_notes, screen, table, tool_file, verdicts)

BROKEN, OUT, FEW, IDLE = TOOLS = ("broken", "out", "few", "idle")
WHY = "Break no longer reaches out: no wrap line ran for it, and its line in [tools] has no at, which would reach it whatever your agent imports"
SKIPS_IDLE = 'getattr(tools, tool)(order) if tool != "idle" else None'


def tools_file(*wrapped: str) -> str:
    return "\n\n".join(tool_file(name, wrapped=name in wrapped) for name in TOOLS)


@pytest.fixture(scope="module")
def four(tmp_path_factory: pytest.TempPathFactory) -> Project:
    lines = {**at(BROKEN, FEW, IDLE), OUT: "read"}
    return hunted(tmp_path_factory.mktemp("four"), {"desk.py": agent(everywhere(*TOOLS), tools=TOOLS), "tools.py": tools_file(OUT)},
                  findings=4, tools=lines, search={"runs": 120})


@pytest.fixture
def clone(four: Project, tmp_path: Path) -> Project:
    clone = checkout(four, tmp_path / "clone")
    put(clone, "tools.py", tools_file())
    return clone


def test_every_thing_it_can_say_one_mended_after_another(clone: Project) -> None:
    number = {name: numbered(clone)[f"tool:{name}#1=error"] for name in TOOLS}
    wrong = {BROKEN: {order: ALWAYS for order in ORDERS}, FEW: {"4821": 1}}

    def said(gives_up: dict[str, dict[str, int]], look: str, *words: str, exit: str) -> dict[str, object]:
        put(clone, "desk.py", agent(gives_up, tools=TOOLS, look=look))
        return gate(clone, *words, exit=exit)

    breaks = "1 of 4 findings breaks the agent"
    unchecked = f"1 of 4 findings could not be checked: {WHY}"
    few = "1 of 4 findings fails more with the fault, by too few runs to tell"
    idle = "the fault of 1 of 4 findings landed in no run"

    all_four = said(wrong, SKIPS_IDLE, exit="check")
    assert {name: finding(all_four, number[name])["verdict"] for name in TOOLS} == \
        {BROKEN: BREAKS, OUT: UNCHECKED, FEW: SMALL, IDLE: HOLDS}, all_four
    assert all_four["sentence"] == f"{breaks}; {unchecked}", all_four
    assert all_four["next"] == [f"poisson-break replay {number[BROKEN]} --hunt desk-1"], all_four
    strict = said(wrong, SKIPS_IDLE, "--strict", exit="check")
    assert strict["sentence"] == f"{breaks}; {unchecked}; {few}; {idle}" and strict["next"] == all_four["next"], strict
    assert result_block(screen(clone, "--strict", exit="check"))[0] == f"failed  {strict['sentence']}"

    wrong.pop(BROKEN)
    three = said(wrong, SKIPS_IDLE, "--strict", exit="check")
    assert three["sentence"] == f"{unchecked}; {few}; {idle}" and three["next"] == ["poisson-break doctor --run"], three
    assert said(wrong, SKIPS_IDLE, exit="check")["sentence"] == unchecked

    put(clone, "tools.py", tools_file(OUT))
    two = said(wrong, SKIPS_IDLE, "--strict", exit="check")
    assert two["sentence"] == f"{few}; {idle}", two
    assert [options(line)["--repeats"] for line in two["next"]] == ["10"], two  # type: ignore[attr-defined]
    green = said(wrong, SKIPS_IDLE, exit="done")
    assert green["sentence"] == "no finding breaks the agent; 1 of 4 findings fails more with the fault, by too few runs to tell", green

    wrong.pop(FEW)
    assert said(wrong, SKIPS_IDLE, "--strict", exit="check")["sentence"] == idle
    last = said(wrong, SKIPS_IDLE, exit="done")
    assert last["sentence"] == "4 of 4 findings stay fixed" and "next" not in last, last
    clean = said(wrong, "getattr(tools, tool)(order)", "--strict", exit="done")
    assert clean["sentence"] == "4 of 4 findings stay fixed" and clean["notes"] == [], clean


def test_all_of_it_excepted(clone: Project) -> None:
    """Every one of the four is wrong in its own way, shown with the words it would have, and nothing is red."""
    put(clone, "desk.py", agent({BROKEN: {order: ALWAYS for order in ORDERS}, FEW: {"4821": 1}}, tools=TOOLS, look=SKIPS_IDLE))
    doc = gate(clone, "--except", "1,2,3,4", "--strict", exit="done")
    assert sorted(verdicts(doc)) == sorted([BREAKS, UNCHECKED, SMALL, HOLDS]) and "next" not in doc, doc
    assert doc["sentence"] == "every finding is excepted, so none was held", doc
    ran = screen(clone, "--except", "1,2,3,4", "--strict", exit="done")
    assert all(phrase.endswith(", excepted") for _, _, phrase, _, _ in table(ran)) and len(table(ran)) >= 3, ran
    assert [f"finding {numbered(clone)['tool:idle#1=error']} (tool:idle#1=error): the fault landed in no run, so these runs do "
            "not show what your agent does when it lands"] == said_notes(ran), ran


def test_the_commands_it_prints_are_in_the_name_it_was_run_under(four: Project, tmp_path: Path) -> None:
    ran = cli(checkout(four, tmp_path / "clone"), "recheck", "--yes", "--fixed", prog="poisson break")
    assert ran.exit == CODES["check"] and nexts(ran) == ["poisson break replay 1 --hunt desk-1"], ran


@pytest.mark.parametrize("fixed", [True, False])
def test_check_beside_it_changes_nothing(four: Project, tmp_path: Path, fixed: bool) -> None:
    clone = checkout(four, tmp_path / "clone")
    put(clone, "desk.py", agent(None if fixed else everywhere(*TOOLS), tools=TOOLS))
    exit = "done" if fixed else "check"
    assert gate(clone, "--check", exit=exit) == gate(clone, exit=exit)
    with_it, without = screen(clone, "--check", exit=exit), screen(clone, exit=exit)
    assert (with_it.out, with_it.err) == (without.out, without.err)


def test_the_plan_s_document_and_a_plan_alone(four: Project, tmp_path: Path) -> None:
    clone = checkout(four, tmp_path / "clone")
    ran = cli(clone, "recheck", "--fixed", "--dry-run", "--json")
    assert ran.exit == CODES["done"] and clone.runs() == [], ran
    doc = json_document(ran)
    assert doc["schema"] == "poisson_break.fixed-plan/1" and doc["verdict"] == "plan", doc
    assert doc["sentence"] == "check that 4 findings stay fixed, on the agent as it is now", doc
    assert (doc["hunt"], doc["runs"], doc["estimate"]) == ("desk-1", 75, "75 runs"), doc
    assert not (clone.hunt("desk-1") / "fixed").exists(), "a plan makes no folder"
