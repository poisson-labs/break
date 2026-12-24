"""Nothing an agent read, sent or said reaches the disk through the line of a run that was not counted.

A stored run holds no prompt, no reply, no argument and no tool result, and a run that was not counted carries one line
saying why. That line is written from an error, and an error's text often quotes what it choked on. So the store keeps
the type of the error, or of what was handed over, and the text shows on the terminal while the run is made.

Each way the text can come is a project of its own here: a hunt whose every run is not counted for that reason, made
through the command. `PRIVATE` stands for what the agent handled. After the hunt it is looked for in every file under
the hunts' folder and under the home folder, where the log of unexpected failures is.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import Project, Ran, cases, cli, project, stored, strip

PRIVATE = "zanzibar"

AGENT = f'''
from poisson_break.apply import ToolFailure, wrap
from poisson_prove import Episode

import faults

def _lookup(order):
    return {{"status": "shipped to {PRIVATE}"}}

def _refund(note):
    return {{"ok": True}}

lookup_order = wrap("lookup_order", _lookup)
refund = wrap("refund", _refund)

def desk(cfg, seed):
    try:
        got = str(lookup_order(cfg["id"]))
    except ToolFailure:
        got = "nothing"
    refund("for {PRIVATE}")
    reply = f"It is {{got}}, {PRIVATE}"
    return Episode(outcome="ok", t=1.0, horizon=1.0, meta={{"reply": reply}})

def says_text(cfg, seed):
    return "It is for {PRIVATE}"
'''

CHECKS = '''
class Mute(Exception):
    def __str__(self):
        raise RuntimeError(self.args[0])

def passes(run):
    return None

def raises(run):
    raise ValueError(f"cannot read {run.reply}")

def exits(run):
    raise SystemExit(f"cannot read {run.reply}")

def raises_what_cannot_be_read(run):
    raise Mute(run.reply)

def returns_the_reply(run):
    return run.reply

def returns_a_number(run):
    return 48217733
'''

FAKES = '''
def refund(note):
    return {"ok": True}

def refuses(note):
    raise KeyError(f"no fake for {note}")
'''

FAULTS = '''
from poisson_break.changes import register

class Raises:
    name = "scrambled"
    description = "raises on what the tool returned"
    surface = "tool"
    parameters = {}
    real_runs = True

    def apply(self, call, *, real, params, rng):
        raise ValueError(f"cannot scramble {real()}")

class HandsBackText:
    name = "bare"
    description = "hands back the result with nothing around it"
    surface = "tool"
    parameters = {}
    real_runs = True

    def apply(self, call, *, real, params, rng):
        return str(real())

register(Raises())
register(HandsBackText())
'''


def desk(folder: Path, *, own: str = "checks:passes", entry: str = "agent:desk", stand_in: str = "fakes:refund",
         vary: tuple[str, ...] = ("error",), n: int = 5) -> Project:
    proj = project(folder, cases(n), entry=entry, fails={"own": own}, vary={"tools": list(vary)},
                   tools={"lookup_order": "read", "refund": {"class": "write", "stand_in": stand_in}})
    for name, text in {"agent.py": AGENT, "checks.py": CHECKS, "fakes.py": FAKES, "faults.py": FAULTS}.items():
        (proj.folder / name).write_text(text, encoding="utf-8")
    return proj


def files_holding(proj: Project, word: str) -> list[str]:
    """The files under the hunts' folder and the home folder that hold a word, in their bytes or their names."""
    found = [path for top in (proj.hunts, proj.home) for path in sorted(top.rglob("*"))]
    return [str(path) for path in found
            if word in path.name or (path.is_file() and word.encode() in path.read_bytes())]


def lines(proj: Project, arm: str) -> set[str]:
    """The line of each run of an arm that was not counted, read through the store."""
    rows = [row for row in stored(proj, "desk-1", arm) if row["outcome"] is None]
    assert rows
    return {row["error"] for row in rows}


def printed(ran: Ran) -> str:
    """What was printed, on one line: a sentence is wrapped to the terminal."""
    return " ".join(strip(ran.out + ran.err).split())


WAYS: list[Any] = [
    pytest.param({"own": "checks:raises"}, "your check raised ValueError", "cannot read It is", id="a check raises"),
    pytest.param({"own": "checks:exits"}, "your check raised SystemExit", "cannot read It is", id="a check exits"),
    pytest.param({"own": "checks:raises_what_cannot_be_read"}, "your check raised Mute", None,
                 id="a check raises an error that cannot be read"),
    pytest.param({"own": "checks:returns_the_reply"},
                 "your check returned a str, which is not a failure kind: one word of letters, digits, _ and -, 64 at most",
                 "It is {'status'", id="a check returns text"),
    pytest.param({"stand_in": "fakes:refuses"}, 'the stand-in for "refund" raised KeyError', "no fake for for",
                 id="a stand-in raises"),
]


@pytest.mark.parametrize("way, line, shown", WAYS)
def test_the_store_keeps_the_type_and_the_terminal_shows_the_text(tmp_path: Path, way: dict[str, str], line: str,
                                                                 shown: str | None) -> None:
    proj = desk(tmp_path, **way)
    ran = cli(proj, "hunt", "--yes")
    assert ran.exit == 3, ran
    assert lines(proj, "control") == {line}
    assert files_holding(proj, PRIVATE) == []
    if shown is not None:
        assert shown in printed(ran) and PRIVATE in printed(ran), ran
    assert "could not be counted" in printed(ran) and line.split(",")[0].split(" a str")[0] in printed(ran), ran


def test_a_target_that_hands_back_its_reply_as_text_leaves_none_of_it(tmp_path: Path) -> None:
    proj = desk(tmp_path, entry="agent:says_text")
    ran = cli(proj, "hunt", "--yes", "--name", "desk-1")
    assert ran.exit == 3, ran
    assert lines(proj, "control") == {"the target handed back a str, and a Prove target hands back an Episode"}
    assert files_holding(proj, PRIVATE) == []
    assert f'the target handed back "It is for {PRIVATE}"' in printed(ran), ran


@pytest.mark.parametrize("fault, line", [
    ("scrambled", 'the fault "scrambled" raised ValueError'),
    ("bare", 'the fault "bare" returned a str, not a Result or a ToolError'),
])
def test_a_fault_that_goes_wrong_on_a_result_leaves_none_of_it(tmp_path: Path, fault: str, line: str) -> None:
    proj = desk(tmp_path, vary=(fault,))
    ran = cli(proj, "hunt", "--yes")
    assert ran.exit in (0, 3), ran
    assert lines(proj, "search") == {line}
    assert files_holding(proj, PRIVATE) == []


def test_a_number_a_check_returned_is_not_kept(tmp_path: Path) -> None:
    proj = desk(tmp_path, own="checks:returns_a_number")
    ran = cli(proj, "hunt", "--yes")
    assert ran.exit == 3, ran
    assert lines(proj, "control") == {"your check returned an int, where it returns None or a failure kind"}
    assert files_holding(proj, "48217733") == []
    assert "your check returned 48217733" in printed(ran), ran


def test_a_replay_shows_the_text_and_keeps_none(tmp_path: Path) -> None:
    """A replay stores nothing, so what it prints is the only place the text can be read."""
    proj = desk(tmp_path, own="checks:passes", n=6)
    checks = proj.folder / "checks.py"
    said = 'def passes(run):\n    return "gave_nothing" if "nothing" in run.reply else None\n'
    checks.write_text(said, encoding="utf-8")
    assert cli(proj, "hunt", "--yes").exit == 0
    assert cli(proj, "confirm", "--yes").exit == 0
    checks.write_text('def passes(run):\n    raise ValueError(f"cannot read {run.reply}")\n', encoding="utf-8")
    ran = cli(proj, "replay", "1")
    assert ran.exit == 3, ran
    assert f"your check raised ValueError: cannot read It is nothing, {PRIVATE}" in printed(ran), ran
    assert files_holding(proj, PRIVATE) == []
