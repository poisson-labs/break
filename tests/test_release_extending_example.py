"""The example a page shows can be run by a reader who followed the pages this far.

An extension-point page has the reader write or edit a `break.toml` first, a reader of any other page has one from the
page before, and `init` writes no second one over it. So the commands that write an example make a folder of their own and
go into it, as `examples/README.md` does. On a page that goes on to something else they come back out of it. They are run
here as written, one after another, in a folder that holds the page's own program, where it has one, and a `break.toml`.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import REPO, guarded_env
from tests.release_docs import blocks, commands_of, python_program

PAGES = {"extending/check.md": "own-check", "extending/fault.md": "own-fault", "ways-in/rollout.md": "stand-in"}
#: A page that is about its one example from its first command to its last, and stays in the folder it makes.
STAYS = {"findings.md": "desk-findings", "rate.md": "desk-rate", "recheck.md": "desk-recheck"}


def _example_of(page: str) -> str:
    """The page's one block that writes an example, as a script that says last which folder it ended in."""
    (block,) = [one for one in blocks((REPO / "docs" / page).read_text(encoding="utf-8"), page)
                if one.info == "sh" and any("init --example" in line for line in one.lines)]
    return "\n".join(["set -e", *(command.command for command in commands_of(block)), "pwd -P"])


def _reader(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    """The folder a reader works in, and an environment whose `poisson-break` is this tree's."""
    folder, words = tmp_path / "work", tmp_path / "bin"
    folder.mkdir()
    words.mkdir()
    (words / "poisson-break").write_text(f'#!/bin/sh\nexec "{sys.executable}" -m poisson_break "$@"\n', encoding="utf-8")
    (words / "poisson-break").chmod(0o755)
    env = {**guarded_env(), "HOME": str(tmp_path)}
    env["PATH"] = f"{words}{os.pathsep}{env['PATH']}"
    return folder, env


@pytest.mark.parametrize("page", PAGES)
def test_the_page_s_example_runs_where_the_page_leaves_its_reader(page: str, tmp_path: Path) -> None:
    folder, env = _reader(tmp_path)
    if page.startswith("extending/"):
        program = python_program(REPO / "docs" / page)
        assert program is not None
        (folder / "example.py").write_text(program.command + "\n", encoding="utf-8")
        subprocess.run([sys.executable, "example.py"], cwd=folder, env=env, check=True, capture_output=True, timeout=120)
    settings = folder / "break.toml"
    if not settings.exists():  # the page has its reader edit one
        settings.write_text("version = 1\n", encoding="utf-8")
    left = settings.read_bytes()
    ran = subprocess.run(["sh", "-c", _example_of(page)], cwd=folder, env=env, capture_output=True, text=True, timeout=240)
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert ran.stdout.splitlines()[-1] == str(folder.resolve()), "the page's commands leave the reader where they were"
    assert settings.read_bytes() == left and list((folder / PAGES[page]).glob("break-runs/*/findings/1.toml"))


def test_a_page_about_one_example_runs_it_wherever_its_reader_is(tmp_path: Path) -> None:
    folder, env = _reader(tmp_path)
    (folder / "break.toml").write_text("version = 1\n", encoding="utf-8")
    for page, name in STAYS.items():
        left = (folder / "break.toml").read_bytes()
        ran = subprocess.run(["sh", "-c", _example_of(page)], cwd=folder, env=env, capture_output=True, text=True, timeout=240)
        assert ran.returncode == 0, (page, ran.stdout + ran.stderr)
        assert ran.stdout.splitlines()[-1] == str((folder / name).resolve()), page
        assert (folder / "break.toml").read_bytes() == left, page
        folder = folder / name  # a reader goes on to the next page from where this one leaves them
