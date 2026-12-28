"""An agent may name its outcomes with an enum of strings. The word is the string, wherever a command names or compares it.

- `class Result(str, Enum)` and `StrEnum` read as the plain string does: every command prints the same screen and the same
  document for the three, in a hunt as it is made and in one opened again.
- The advice printed, put into `break.toml` as it stands, counts the runs.
- A check of the user's own is still handed the outcome as the agent gave it.
- An outcome that is no string is no word: none is named for it, and `[fails] outcomes` cannot list it.
"""

from __future__ import annotations

import dataclasses
import enum
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cases, cli, detail, project, result_of
from tests.hunt_support import case, hunt, settings_for
from tests.hunt_support import desk as hunt_desk

DESK = '''
import enum
import os

from poisson_prove import Episode


class Mixed(str, enum.Enum):
    DONE = "done"
    FAILED = "failed"


class Strings(enum.StrEnum):
    DONE = "done"
    FAILED = "failed"


class Own(str):
    """A string that is equal to itself alone, as a class of the user's own may be."""

    __eq__ = object.__eq__
    __hash__ = object.__hash__


class Owned:
    DONE = Own("done")
    FAILED = Own("failed")


class Plain:
    DONE = "done"
    FAILED = "failed"


class Numbers(enum.Enum):
    DONE = 1
    FAILED = 2


Result = {"mixed": Mixed, "strings": Strings, "plain": Plain, "own": Owned, "numbers": Numbers}[os.environ["KIND"]]


def look_up(order):
    return order


def desk(cfg, seed):
    how = os.environ.get("HOW", "catches")
    try:
        look_up(cfg["id"])
    except Exception:
        if how == "crashes":
            raise
        return Episode(outcome=Result.FAILED, t=0.0, horizon=1.0, meta={"reply": "sorry"})
    ended = Result.FAILED if how == "always" else Result.DONE
    return Episode(outcome=ended, t=0.0, horizon=1.0, meta={"reply": "done"})


def check(run):
    return None if type(run.outcome) is Mixed else "another_type"
'''
KINDS = ("plain", "strings", "mixed", "own")
MIX = 'schema = "poisson_break.distribution/1"\nname = "a mix"\n\n[weights]\n"tool:look_up#1=error" = 1\n'
SECONDS = re.compile(r"\b\d+(\.\d+)? s\b")


def desk(folder: Path, kind: str, **settings: object) -> Project:
    settings.setdefault("fails", {"outcomes": []})
    proj = project(folder, cases(6), entry="desk:desk", tools={"look_up": {"class": "read", "at": "desk:look_up"}},
                   **settings)  # type: ignore[arg-type]
    (proj.folder / "desk.py").write_text(DESK, encoding="utf-8")
    proj.env["KIND"] = kind
    return proj


def say(proj: Project, *words: str, how: str = "catches", code: str = "done") -> str:
    proj.env["HOW"] = how
    ran = cli(proj, *words)
    assert ran.exit == CODES[code], ran
    return SECONDS.sub("some s", ran.out)


def screens(folder: Path, kind: str) -> dict[str, str]:
    """What every command that names or compares an outcome prints, of an agent whose runs end "failed"."""
    caught = desk(folder / "caught", kind)
    said = {"doctor": say(caught, "doctor", "--run", "--yes", how="always")}
    for words in (("hunt", "--yes"), ("hunt", "--hunt", "desk-1", "--yes"), ("hunt", "--hunt", "desk-1", "--yes", "--json")):
        said[" ".join(words)] = say(caught, *words)
    crashed = desk(folder / "crashed", kind)
    say(crashed, "hunt", "--yes", how="crashes")
    for words in (("confirm", "--yes"), ("replay", "1"), ("replay", "1", "--json"), ("recheck", "--yes")):
        said[" ".join(words)] = say(crashed, *words, how="crashes" if words[0] == "confirm" else "catches")
    late = desk(folder / "late", kind)
    say(late, "hunt", "--yes", how="crashes")
    said["confirm, late"] = say(late, "confirm", "--yes")
    rated = desk(folder / "rate", kind)
    with rated.settings.open("a", encoding="utf-8") as file:
        file.write('\n[rate]\nmix = "mix.toml"\ndraws = 50\n')
    (rated.folder / "mix.toml").write_text(MIX, encoding="utf-8")
    said["rate"] = say(rated, "rate", "--yes")
    return said


@pytest.fixture(scope="module")
def plain(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    return screens(tmp_path_factory.mktemp("plain"), "plain")


@pytest.mark.parametrize("kind", ["mixed", "strings"])
def test_every_command_says_what_it_says_of_the_plain_string(kind: str, plain: dict[str, str], tmp_path: Path) -> None:
    assert [name for name, out in plain.items() if '"failed"' not in out and "'failed'" not in out] == ["confirm --yes"]
    assert screens(tmp_path, kind) == plain


@pytest.mark.parametrize("kind", KINDS)
def test_the_line_put_in_as_printed_counts_the_runs(kind: str, tmp_path: Path) -> None:
    proj = desk(tmp_path, kind)
    out = say(proj, "hunt", "--yes")
    assert re.search(r'^nothing found  .* runs, with 6 that ended "failed" not counted as failures$', out, re.M), out
    line = re.search(r"set (outcomes = \[.*?\]) under \[fails\]", out)
    assert line is not None and tomllib.loads(line[1]) == {"outcomes": ["failed"]}, out
    text = proj.settings.read_text(encoding="utf-8")
    proj.settings.write_text(text.replace('"outcomes" = []', line[1]), encoding="utf-8")
    again = say(proj, "hunt", "--yes")
    assert "\nfound  3 candidates" in again and again.count("2 of 2 failed") == 3 and '"failed"' not in again, again


def test_an_agent_that_ends_every_run_so_and_lists_the_word_fails_every_run(tmp_path: Path) -> None:
    out = say(desk(tmp_path, "mixed", fails={"outcomes": ["failed"]}), "hunt", "--yes", how="always")
    assert "\nnothing found  the agent failed 12 of 12 runs with nothing changed, so there was nothing to compare\n" in out, out


def test_a_check_of_the_user_s_own_is_handed_what_the_agent_gave(tmp_path: Path) -> None:
    ran = cli(desk(tmp_path, "mixed", fails={"outcomes": [], "own": "desk:check"}), "doctor", "--run", "--yes")
    assert ran.exit == CODES["done"] and "  run    k1: ok" in ran.out.replace("      k1", "    k1"), ran


def test_from_python_an_outcome_that_is_no_string_has_no_word(tmp_path: Path) -> None:
    """A rollout agent's is refused as it is made; a way in of another kind may hand one back."""
    class Numbers(enum.Enum):
        FAILED = 2

    class Way(type(hunt_desk())):  # type: ignore[misc]
        def run(self, *args: Any, **over: Any) -> Any:
            return dataclasses.replace(super().run(*args, **over), outcome=Numbers.FAILED)

    row = hunt().run_once(settings_for(tmp_path), target=Way("gives_up"), case=case("c1"))
    assert (row.outcome, row.reported) == ("ok", None), row


def test_an_outcome_that_is_no_string_has_no_word(tmp_path: Path) -> None:
    ran = cli(desk(tmp_path, "numbers"), "hunt", "--yes")
    assert ran.exit == CODES["done"] and not [one for one in detail(result_of(ran, "nothing found")) if "outcomes" in one], ran
