"""What `recheck --fixed` refuses, word for word: exit 1, no run made, and no file or folder written.

The options that go with `--fixed` are refused without it, for a line that lost the word `--fixed` would otherwise answer
another question and pass.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, refused_once
from tests.fixed_support import FIXED, checkout, hunted, kept, put, tool_file

TWO_QUESTIONS = ("--fixed and --old answer two questions: --fixed runs the agent as it is now with each fault and with none, "
                 "--old compares it with another agent. Give one of them")
NUMBERS = "--except takes the numbers of findings with commas between, as in --except 2,5"
REPEATS = "--repeats is a whole number of 1 or more"


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> Project:
    made = hunted(tmp_path_factory.mktemp("two"), findings=2, vary={"tools": ["error", "timeout"]})
    put(made, "desk.py", FIXED)
    return made


def refused(proj: Project, *words: str) -> str:
    """The refusal's sentence, the same on a screen and under `--json`, and with nothing done."""
    before = kept(proj)
    (said,) = {refused_once(cli(proj, "recheck", *words, *more), CODES["refused"]) for more in ((), ("--yes",), ("--json", "--yes"))}
    assert proj.runs() == [] and kept(proj) == before
    return said.removeprefix("error: ")


@pytest.mark.parametrize("words, sentence", [
    (("--except", "1"), "--except goes with --fixed"),
    (("--except", "1", "--check"), "--except goes with --fixed"),
    (("--repeats", "5"), "--repeats goes with --fixed"),
    (("--fixed", "--old", "desk:desk"), TWO_QUESTIONS),
    (("--fixed", "--except", "9"), "--except 9 names no finding of desk-1, which has 1 and 2"),
    (("--fixed", "--except", "1,9"), "--except 9 names no finding of desk-1, which has 1 and 2"),
    (("--fixed", "--except", "one"), NUMBERS),
    (("--fixed", "--except", "1;2"), NUMBERS),
    (("--fixed", "--except", "1,,2"), NUMBERS),
    (("--fixed", "--except", "1-2"), NUMBERS),
    (("--fixed", "--except", "tool:lookup_order#1=error"), NUMBERS),
    (("--fixed", "--repeats", "0"), REPEATS),
    (("--fixed", "--repeats=-3"), REPEATS),
], ids=lambda given: " ".join(given) if isinstance(given, tuple) else "")
def test_a_refusal(two: Project, tmp_path: Path, words: tuple[str, ...], sentence: str) -> None:
    assert refused(checkout(two, tmp_path / "clone"), *words) == sentence


def test_a_number_whose_file_is_gone_is_still_the_hunt_s(two: Project, tmp_path: Path) -> None:
    """The refusal of a number the hunt never had counts the finding whose file was taken away."""
    clone = checkout(two, tmp_path / "clone")
    (clone.hunt("desk-1") / "findings" / "2.toml").unlink()
    assert refused(clone, "--fixed", "--except", "3") == "--except 3 names no finding of desk-1, which has 1 and 2"


def test_a_hunt_with_no_finding(tmp_path: Path) -> None:
    made = hunted(tmp_path / "made", {"desk.py": FIXED, "tools.py": tool_file("lookup_order")}, findings=0)
    clone = checkout(made, tmp_path / "clone")
    for words in (("--fixed",), ("--fixed", "--hunt", "desk-1")):
        assert refused(clone, *words) == 'the hunt "desk-1" has no finding to check'


def test_no_hunt_at_all_is_never_a_pass(two: Project, tmp_path: Path) -> None:
    clone = checkout(two, tmp_path / "clone")
    shutil.rmtree(clone.hunts)
    refused(clone, "--fixed")
    assert "desk-1" in refused(clone, "--fixed", "--hunt", "desk-1")
