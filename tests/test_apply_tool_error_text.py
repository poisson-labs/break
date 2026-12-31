"""An agent gets the error its own tool raised, also when the text of that error cannot be read.

Break keeps what each call raised, by its type and its text. Reading that text is Break's doing and no part of the
agent's run, so a text that raises, exits or is cancelled as it is read changes nothing for the agent: it catches the
error its tool raised, and the run ends as it would with no Break around it. The call's record has the error's type and an
empty text. Ctrl-C while the text is read is still Ctrl-C, and the run's time limit still ends the run.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from poisson_break.apply import RunOutOfTime, Session
from poisson_break.changes import parse
from tests.commands_support import Project, cases, cli, json_document, project

#: What reading the text does, in the words of the module the command runs and as the error it raises here.
ODD = {"raises": ("raise RuntimeError('no text')", RuntimeError("no text")), "exits": ("raise SystemExit(17)", SystemExit(17)),
       "cancelled": ("raise asyncio.CancelledError", asyncio.CancelledError())}


def _raising(as_read: BaseException) -> tuple[type[Exception], Any]:
    class Odd(Exception):
        def __str__(self) -> str:
            raise as_read

    def tool() -> str:
        raise Odd

    return Odd, tool


@pytest.mark.parametrize("condition", ["", "tool:look_up#2=error"], ids=["nothing changed", "a fault on another call"])
@pytest.mark.parametrize("as_read", [one for _, one in ODD.values()], ids=ODD)
def test_the_agent_gets_the_error_its_tool_raised(as_read: BaseException, condition: str) -> None:
    odd, tool = _raising(as_read)
    session = Session(parse(condition), seed=1, tools={"look_up": "read"})
    with session, pytest.raises(odd) as got:
        session.call("look_up", {}, tool)
    assert type(got.value) is odd
    (seen,) = session.seen
    assert seen.error is not None and (seen.error.kind, seen.error.message) == ("Odd", "")
    (call,) = session.calls
    assert (call.tool, call.change, call.real_ran) == ("look_up", None, True)


@pytest.mark.parametrize("as_read", [KeyboardInterrupt(), RunOutOfTime("the run passed its limit")],
                         ids=["Ctrl-C", "the time limit"])
def test_what_ends_a_run_still_ends_it(as_read: BaseException) -> None:
    _, tool = _raising(as_read)
    session = Session(parse(""), seed=1, tools={"look_up": "read"})
    with session, pytest.raises(type(as_read)):
        session.call("look_up", {}, tool)


def test_an_error_whose_text_can_be_read_is_kept_with_it() -> None:
    def tool() -> str:
        raise KeyError("no order\n 4821")

    session = Session(parse(""), seed=1, tools={"look_up": "read"})
    with session, pytest.raises(KeyError):
        session.call("look_up", {}, tool)
    (seen,) = session.seen
    assert seen.error is not None and seen.error.kind == "KeyError" and "no order" in seen.error.message


AGENT = """
import asyncio

from poisson_prove import Episode


class Odd(Exception):
    def __str__(self):
        {does}


def look_up(order):
    raise Odd


def desk(cfg, seed):
    try:
        look_up(cfg["id"])
    except {catches}:
        return Episode(outcome="done", t=0.0, horizon=1.0, meta={{"reply": "I could not look that up."}})
"""


def _desk(folder: Path, does: str, catches: str) -> Project:
    proj = project(folder, cases(1), entry="agent:desk", tools={"look_up": {"class": "read", "at": "agent:look_up"}})
    (proj.folder / "agent.py").write_text(AGENT.format(does=does, catches=catches), encoding="utf-8")
    return proj


@pytest.mark.parametrize("does", [text for text, _ in ODD.values()], ids=ODD)
def test_a_run_whose_agent_catches_it_is_ok(tmp_path: Path, does: str) -> None:
    run = json_document(cli(_desk(tmp_path, does, "Odd"), "doctor", "--run", "--yes", "--json"))["run"]
    assert run == {"case": "k1", "outcome": "ok", "kind": None}


def test_a_run_whose_agent_does_not_catch_it_names_the_tools_error(tmp_path: Path) -> None:
    run = json_document(cli(_desk(tmp_path, ODD["exits"][0], "KeyError"), "doctor", "--run", "--yes", "--json"))["run"]
    assert (run["outcome"], run["kind"]) == ("failed", "crashed") and run["error"].startswith("Odd ("), run
