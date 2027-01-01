"""A plain `recheck` in a folder with the hunt's files and none of its runs, as a clone is.

It compares with the runs the finding was confirmed on, and those are not committed. So it says that this folder has none
and that a clone leaves them out, and its `next:` line is the command that needs none, `recheck --fixed`, with `--yes` and
`--strict` where they were given. It writes nothing. The same holds once `--old` has run there, which leaves runs of its
own. A reference run that is there in part is another matter, and is said as it was.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, files_under, nexts, refused_once, store_runs, stored
from tests.fixed_support import FIXED, checkout, hunted, put

WHY = ("error: this folder holds none of the hunt's runs, which are left out of a clone, so there is nothing to compare "
       "with: run recheck --fixed, which needs none, or recheck with the old agent side by side")
CUT = ("error: the reference run of finding 1 has runs missing, and the agent as it is now cannot finish it: finish it on "
       "the agent the finding was confirmed on, or recheck with the old agent side by side")


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return hunted(tmp_path_factory.mktemp("made"))


@pytest.fixture
def clone(made: Project, tmp_path: Path) -> Project:
    clone = checkout(made, tmp_path / "clone")
    put(clone, "desk.py", FIXED)
    return clone


@pytest.mark.parametrize("words, then", [
    ((), "poisson-break recheck --fixed --hunt desk-1"),
    (("--dry-run",), "poisson-break recheck --fixed --hunt desk-1"),
    (("--yes", "--check", "--strict"), "poisson-break recheck --fixed --yes --hunt desk-1 --strict"),
], ids=["as typed", "a dry run", "as a build types it"])
def test_it_says_so_and_names_the_command_that_works_there(clone: Project, words: tuple[str, ...], then: str) -> None:
    before = files_under(clone.hunts)
    ran = cli(clone, "recheck", *words)
    assert refused_once(ran, CODES["refused"]) == WHY and nexts(ran) == [then], ran
    assert files_under(clone.hunts) == before and clone.runs() == []


def test_the_command_it_names_ends_there(clone: Project) -> None:
    (then,) = nexts(cli(clone, "recheck", "--yes"))
    ran = cli(clone, *then.split()[1:])
    assert ran.exit == CODES["done"] and ran.out.count("passed  1 of 1 finding stays fixed") == 1, ran


def test_it_says_the_same_once_the_old_agent_ran_there(made: Project, clone: Project) -> None:
    put(clone, "old_desk.py", (made.folder / "desk.py").read_text(encoding="utf-8"))
    assert cli(clone, "recheck", "--yes", "--old", "old_desk:desk").exit == CODES["done"]
    assert store_runs(clone, "desk-1") == ["desk-1-recheck-1-1", "desk-1-recheck-1-1-old"]
    ran = cli(clone, "recheck")
    assert refused_once(ran, CODES["refused"]) == WHY and nexts(ran) == ["poisson-break recheck --fixed --hunt desk-1"], ran


def test_a_reference_run_that_was_cut_keeps_its_words(made: Project, tmp_path: Path) -> None:
    import shutil

    cut = Project(folder=tmp_path / "cut", home=tmp_path / "home", runs_log=tmp_path / "runs.jsonl", env=dict(made.env))
    cut.home.mkdir()
    shutil.copytree(made.folder, cut.folder)
    held = len(stored(cut, "desk-1", "reference-1"))
    path = cut.folder / "break-runs/desk-1/findings/1.toml"
    text = path.read_text(encoding="utf-8")
    repeats = next(line for line in text.splitlines() if line.startswith("repeats = "))
    # a reference run asked for more than the store holds of it
    path.write_text(text.replace(repeats, f"repeats = {int(repeats.split()[-1]) + 1}"), encoding="utf-8")
    ran = cli(cut, "recheck", "--yes")
    assert held and refused_once(ran, CODES["refused"]) == CUT, ran
    assert nexts(ran) == ["poisson-break findings --hunt desk-1"], json.dumps(nexts(ran))
