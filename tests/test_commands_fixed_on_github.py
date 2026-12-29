"""An exception that is out of date is said outside the log on GitHub, where nobody opens the log of a green build.

- Where GitHub says the job is its own (`GITHUB_ACTIONS` is `true`), each finding whose note says that it can come off
  `--except` is also a warning in GitHub's form, a line of its own on stderr. With any other value, or none, there is none.
- It is given for that note alone: not for a finding that still breaks the agent, that a few runs more failed, whose fault
  landed in no run, that could not be checked, or that is held.
- Nothing else moves for it: stdout is the same byte for byte, `--json` one document, and the exit code the same, red or green.
- A condition can hold text of the user's own. It is escaped as GitHub's documents say, so it is one command and one line,
  and GitHub reads back the text as it was.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, err_lines, json_document
from tests.fixed_support import (
    BREAKS, BROKEN, FIXED, HOLDS, SMALL, UNCHECKED, agent, checkout, everywhere, hunted, put, tool_file, verdicts)
from tests.look_support import Ran

ERROR, TIMEOUT = "tool:lookup_order#1=error", "tool:lookup_order#1=timeout"


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """Two findings on one tool: 1 is an error and 2 a timeout."""
    return hunted(tmp_path_factory.mktemp("two"), findings=2, vary={"tools": ["error", "timeout"]})


@pytest.fixture
def clone(two: Project, tmp_path: Path) -> Project:
    return checkout(two, tmp_path / "clone")


def gate(proj: Project, *words: str, github: str | None = "true") -> Ran:
    return cli(proj, "recheck", "--yes", "--fixed", *words, GITHUB_ACTIONS=github)


def commands(ran: Ran) -> list[str]:
    """Every line a runner of GitHub's takes for a command of its own, on either stream."""
    return [line for line in [*ran.out.splitlines(), *ran.err.splitlines()] if line.lstrip().startswith("::") or "##[" in line]


def warning(number: int, condition: str) -> str:
    return f"::warning::poisson-break: take {number} off --except: finding {number} ({condition}) no longer breaks the agent"


@pytest.mark.parametrize("json_too", [False, True])
def test_one_warning_for_each_that_can_come_off_and_nothing_else_moves(clone: Project, json_too: bool) -> None:
    put(clone, "desk.py", FIXED)
    words = ("--except", "1,2", *(["--json"] if json_too else []))
    there, here = gate(clone, *words), gate(clone, *words, github=None)
    assert there.exit == here.exit == CODES["done"], there
    assert commands(there) == [warning(1, ERROR), warning(2, TIMEOUT)] and commands(here) == [], (there, here)
    assert there.out == here.out, "stdout is the same, and the warnings are on stderr"
    assert [line for line in err_lines(there) if not line.startswith("::")] == err_lines(here), "the notes stay as they are"
    assert sum("take" in line and line.startswith("note: ") for line in err_lines(there)) == 2, there
    if json_too:
        assert json_document(there)["notes"] == json_document(here)["notes"] and len(json_document(there)["notes"]) == 2


def test_a_red_build_has_it_too_and_stays_red(clone: Project) -> None:
    """Finding 1 can come off, and the fix of finding 2, which is held, is out."""
    put(clone, "desk.py", agent(everywhere("lookup_order"), only="timeout"))
    ran = gate(clone, "--except", "1", "--json")
    assert ran.exit == CODES["check"] and verdicts(json_document(ran)) == [HOLDS, BREAKS], ran
    assert commands(ran) == [warning(1, ERROR)], ran


@pytest.mark.parametrize("value", [None, "", "false", "1", "True"])
def test_only_where_github_says_the_job_is_its_own(clone: Project, value: str | None) -> None:
    put(clone, "desk.py", FIXED)
    ran = gate(clone, "--except", "1,2", github=value)
    assert ran.exit == CODES["done"] and commands(ran) == [] and "take 1 off --except" in ran.err, ran


def test_an_agent_that_clears_the_variable_does_not_hide_it(clone: Project) -> None:
    put(clone, "desk.py", FIXED + '\nos.environ.pop("GITHUB_ACTIONS", None)\n')
    assert commands(gate(clone, "--except", "1")) == [warning(1, ERROR)]


def file_gone(clone: Project) -> None:
    put(clone, "desk.py", FIXED)
    for number in (1, 2):
        (clone.hunt("desk-1") / "findings" / f"{number}.toml").unlink()


QUIET = {
    BREAKS: lambda clone: put(clone, "desk.py", BROKEN),
    SMALL: lambda clone: put(clone, "desk.py", agent({"lookup_order": {"4821": 1}})),
    "landed in no run": lambda clone: put(clone, "desk.py", agent(tools=())),
    UNCHECKED: file_gone,
}


@pytest.mark.parametrize("why", QUIET)
def test_no_warning_for_one_that_is_not_shown_to_be_fixed(clone: Project, why: str) -> None:
    QUIET[why](clone)
    ran = gate(clone, "--except", "1,2")
    assert ran.exit == CODES["done"] and why in ran.out + ran.err and commands(ran) == [], ran


def test_no_warning_for_a_finding_that_is_held(clone: Project) -> None:
    put(clone, "desk.py", FIXED)
    assert commands(gate(clone)) == [] and commands(gate(clone, "--except", "2")) == [warning(2, TIMEOUT)]


#: A prompt of the user's own: a line that would be a command by itself, the sign GitHub escapes with, and its own escapes.
PROMPT = "Take 50% off, always.\n::error::not a command\r\nSay %0A and %25: as they are ::warning::"


def test_a_setting_s_own_text_is_escaped(tmp_path: Path) -> None:
    weak = agent().replace("if ended_badly(order, hit):", 'if cfg.get("prompt"):')
    assert weak != agent()
    made = hunted(tmp_path / "made", {"desk.py": weak, "tools.py": tool_file("lookup_order")}, vary={"tools": []},
                  env={"prompt": ["PROMPT"]})
    for name in ("break.toml", "break-runs/desk-1/findings/1.toml"):  # the same finding, of a longer prompt
        text = (made.folder / name).read_text(encoding="utf-8")
        assert text.count("PROMPT") == 1, text
        put(made, name, text.replace("PROMPT", json.dumps(PROMPT)[1:-1]))
    clone = checkout(made, tmp_path / "clone")
    put(clone, "desk.py", FIXED)
    ran = gate(clone, "--except", "1")
    assert ran.exit == CODES["done"], ran
    (line,) = commands(ran)
    assert line in ran.err.split("\n"), "a line of its own, whole"
    assert re.findall(r"%(?!25|0D|0A)", line) == [] and "50%25 off" in line and "%2525: as" in line, line
    # what the runner does with it: these three back, and the per cent sign last
    assert urllib.parse.unquote(line) == warning(1, f"env:prompt={PROMPT}"), line
