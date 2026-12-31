"""A `commands.json` that is there and cannot be read stops a command before its first run, and stays as it is.

It is not the same as no file. What it says of the other commands would be lost for good by a new one written over it, and
running those commands again does not bring it back. So where it may not be read, is a pipe or is a folder, the command is
refused in one line that names it. A file with nothing in it that Break wrote is another matter, and is taken for none
(`tests/test_ended_files.py`); and one that is a link is read, and written as the hunt's other files are.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.commands_support import CODES, cases, errors, nexts, refused_once
from tests.ended_support import (
    BETWEEN, COMMAND, FILE, HUNT, UNSAID, Desk, Starts, answer, at, desk, said, start)

__all__ = ["start"]


def no_permission(path: Path) -> None:
    path.chmod(0)


def a_pipe(path: Path) -> None:
    path.unlink()
    os.mkfifo(path)


def a_folder(path: Path) -> None:
    path.unlink()
    path.mkdir()


UNREAD: dict[str, Callable[[Path], None]] = {"no permission": no_permission, "a pipe": a_pipe, "a folder": a_folder}
as_a_user = pytest.mark.skipif(os.geteuid() == 0, reason="root may read any file")
KINDS = [pytest.param(kind, marks=as_a_user) if kind == "no permission" else kind for kind in UNREAD]


def mended(path: Path, text: bytes) -> None:
    if path.is_dir():
        path.rmdir()
    else:
        path.chmod(0o644)
        path.unlink()
    path.write_bytes(text)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("command", COMMAND)
def test_a_command_is_refused_before_its_first_run(command: str, kind: str, start: Starts, tmp_path: Path) -> None:
    """Each command is taken up where it was cut, so that each has a file; `confirm` has the hunt's entry to lose."""
    one = COMMAND[command]
    made = start(one.start, tmp_path / "desk")
    made.cut(*one.words.split(), at=at(start.writes(command), BETWEEN))
    path, text, runs = made.folder / FILE, made.file, made.runs
    assert text is not None
    UNREAD[kind](path)
    was = path.lstat()
    ran = made.run(*one.again.split(), exit=CODES["refused"])
    (line,), (_,) = errors(ran), nexts(ran)
    assert str(path.name) in line and "could not be read" in line and "written" not in line
    assert "Traceback" not in ran.err
    now = path.lstat()
    assert made.runs == runs and (now.st_mode, now.st_ino, now.st_size) == (was.st_mode, was.st_ino, was.st_size)
    mended(path, text)
    made.run(*one.again.split())
    word, how = answer(made.folder)
    assert word == "ended" and set(how.values()) == {"done"}, "nothing that was said is lost"


@pytest.mark.parametrize("kind", KINDS)
def test_confirm_with_no_candidate_names_the_file_and_not_a_new_hunt(kind: str, tmp_path: Path) -> None:
    """Whether the hunt has finished is in the file, so nothing else can be said."""
    made = desk(tmp_path, cases(3))
    made.run("hunt", "--yes")
    UNREAD[kind](made.folder / FILE)
    ran = made.did("confirm", "--yes")
    assert FILE in refused_once(ran, CODES["refused"])
    assert nexts(ran) == [f"poisson-break confirm --hunt {HUNT}"]


@as_a_user
def test_a_command_whose_file_can_no_longer_be_read_as_it_ends_still_answers(start: Starts, tmp_path: Path) -> None:
    made = start("hunted", tmp_path / "desk")
    running = made.start("confirm", "--yes", do=[{"what": "hold", "at": start.writes("confirm").rows[-1]}])
    running.until_held()
    text = made.file
    (made.folder / FILE).chmod(0)
    ran = running.let_go()
    assert ran.exit == 0 and "Traceback" not in ran.err
    (made.folder / FILE).chmod(0o644)
    assert made.file == text and answer(made.folder) == ("cut", ["confirm"])


@pytest.mark.parametrize("kind", KINDS)
def test_a_finished_command_asked_again_answers_and_leaves_it(kind: str, start: Starts, tmp_path: Path) -> None:
    """It has no run to make, so there is nothing to refuse."""
    made = start("confirmed", tmp_path / "desk")
    path = made.folder / FILE
    UNREAD[kind](path)
    was = path.lstat()
    assert "Traceback" not in made.run("confirm", "--yes").err
    assert path.lstat() == was


def test_a_link_is_read_and_a_file_takes_its_place(start: Starts, tmp_path: Path) -> None:
    made: Desk = start("hunted", tmp_path / "desk")
    path, kept = made.folder / FILE, tmp_path / "kept.json"
    path.rename(kept)
    path.symlink_to(kept)
    text = kept.read_bytes()
    made.cut("confirm", "--yes", at=at(start.writes("confirm"), UNSAID))
    made.run("confirm", "--yes")
    assert not path.is_symlink() and kept.read_bytes() == text
    assert said(made.folder)["hunt"]["how"] == "done" and answer(made.folder)[0] == "ended"
