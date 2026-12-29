"""`replay` in a copy that holds none of the hunt's runs, at the edges.

- What fails the run is the same whichever way the hunt was opened, from Python or by the command: what `recheck --fixed`
  counts.
- The note on the runs that are not there names the case, where one was asked for.
- A folder that is there and holds nothing of a run, as one kept for a `.gitkeep`, is no stored run. One that holds a part
  of a run is damaged, and refused.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, child_env, cli
from tests.fixed_support import FIXED, agent, checkout, everywhere, hunted, put, said_notes, swap

NOTE = "this folder holds none of the hunt's runs"
OPENED = """\
from poisson_break.confirm import replay
from poisson_break.hunt import load_target, open_held, open_hunt
from poisson_break.settings import load, read_cases

settings = load("break.toml")
given = dict(target=load_target(settings), cases=read_cases(settings.target.cases), name="desk-1")
for hunt in (open_hunt(settings, existing=True, **given), open_held(settings, **given)):
    done = replay(hunt, 1)
    print(done.outcome, done.kind, done.case)
"""


@pytest.fixture(scope="module")
def one(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return hunted(tmp_path_factory.mktemp("one"))


@pytest.fixture
def clone(one: Project, tmp_path: Path) -> Project:
    return checkout(one, tmp_path / "clone")


def from_python(proj: Project) -> list[str]:
    ran = subprocess.run([sys.executable, "-c", OPENED], cwd=proj.folder, env=child_env(proj), capture_output=True,
                         text=True, timeout=120)
    assert ran.returncode == 0, ran
    return ran.stdout.splitlines()


def test_from_python_it_counts_what_the_command_counts(clone: Project) -> None:
    """The desk ends a run as "failed", which `[fails]` does not list; then in a word that left the list."""
    put(clone, "desk.py", agent(everywhere("lookup_order"), word="failed"))
    assert cli(clone, "replay", "1").out.startswith("failed  finding 1 on case c4821")
    assert from_python(clone) == ["failed failed c4821"] * 2
    put(clone, "desk.py", agent(everywhere("lookup_order")))
    swap(clone, "break.toml", '"outcomes" = ["unresolved"]', '"outcomes" = []')
    assert from_python(clone) == ["failed failed c4821"] * 2
    put(clone, "desk.py", FIXED)
    assert from_python(clone) == ["ok None c4821"] * 2


def test_from_python_in_the_folder_that_hunted_it_goes_by_the_settings(one: Project) -> None:
    """There the first opening is by `[fails]` as it is now, as it was before."""
    before = (one.folder / "desk.py").read_text(encoding="utf-8")
    put(one, "desk.py", agent(everywhere("lookup_order"), word="failed"))
    try:
        assert from_python(one)[0].startswith("ok None ")
    finally:
        put(one, "desk.py", before)


def test_the_note_names_the_case_that_was_asked_for(clone: Project) -> None:
    for case in ("c4821", "c4822", "c4823"):
        ran = cli(clone, "replay", "1", "--case", case)
        assert ran.out.startswith(f"failed  finding 1 on case {case}"), ran
        assert said_notes(ran) == [f"{NOTE}, so this is case {case} on its first seed"], ran


ARM = "break-runs/desk-1/store/desk-1-confirm-1"


@pytest.mark.parametrize("files", [(".gitkeep",), ("episodes/.gitkeep",), ("README.md",), ("manifest.json.tmp", "episodes/.gitkeep")],
                         ids=["gitkeep", "in_episodes", "a_word_on_it", "half_made"])
def test_a_folder_with_nothing_of_a_run_in_it_is_no_run(clone: Project, files: tuple[str, ...]) -> None:
    for name in files:
        put(clone, f"{ARM}/{name}", "")
    ran = cli(clone, "replay", "1")
    assert ran.exit == CODES["done"] and ran.out.startswith("failed  finding 1 on case c4821"), ran
    (said,) = said_notes(ran)
    assert said.startswith(NOTE), ran


def rows_alone(clone: Project, arm: Path) -> None:
    (clone.folder / ARM / "manifest.json").unlink()


def manifest_alone(clone: Project, arm: Path) -> None:
    for path in (clone.folder / ARM / "episodes").iterdir():
        path.unlink()


def a_file_in_its_place(clone: Project, arm: Path) -> None:
    for path in sorted((clone.folder / ARM).rglob("*"), reverse=True):
        path.rmdir() if path.is_dir() else path.unlink()
    (clone.folder / ARM).rmdir()
    put(clone, ARM, "")


@pytest.mark.parametrize("damage", [rows_alone, manifest_alone, a_file_in_its_place])
def test_a_run_that_is_damaged_is_refused_as_before(one: Project, clone: Project,
                                                    damage: Callable[[Project, Path], None]) -> None:
    arm = one.folder / ARM
    for path in arm.rglob("*"):
        if path.is_file():
            (clone.folder / ARM / path.relative_to(arm)).parent.mkdir(parents=True, exist_ok=True)
            (clone.folder / ARM / path.relative_to(arm)).write_bytes(path.read_bytes())
    assert said_notes(cli(clone, "replay", "1")) == [], "the runs are there"
    damage(clone, arm)
    runs = len(clone.runs())
    ran = cli(clone, "replay", "1")
    assert ran.exit == CODES["refused"] and said_notes(ran) == [] and ran.out == "", ran
    assert "error: finding 1 cannot be replayed: " in ran.err and len(clone.runs()) == runs, ran
