"""The example an extension-point page ends on can be run by a reader who followed the page this far.

The page has the reader write or edit a `break.toml` first, and `init` writes no second one over it. So the page's last
commands make a folder of their own and go into it, as `examples/README.md` does, and come back out of it. They are run
here as written, one after another, in a folder that holds the page's own program and what it wrote.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import REPO, guarded_env
from tests.release_docs import blocks, commands_of, python_program

PAGES = {"check.md": "own-check", "fault.md": "own-fault"}


@pytest.mark.parametrize("page", PAGES)
def test_the_page_s_last_commands_run_where_the_page_leaves_its_reader(page: str, tmp_path: Path) -> None:
    path = REPO / "docs" / "extending" / page
    folder, words = tmp_path / "work", tmp_path / "bin"
    folder.mkdir()
    words.mkdir()
    (words / "poisson-break").write_text(f'#!/bin/sh\nexec "{sys.executable}" -m poisson_break "$@"\n', encoding="utf-8")
    (words / "poisson-break").chmod(0o755)
    env = {**guarded_env(), "HOME": str(tmp_path)}
    env["PATH"] = f"{words}{os.pathsep}{env['PATH']}"
    program = python_program(path)
    assert program is not None
    (folder / "example.py").write_text(program.command + "\n", encoding="utf-8")
    subprocess.run([sys.executable, "example.py"], cwd=folder, env=env, check=True, capture_output=True, timeout=120)
    settings = folder / "break.toml"
    if not settings.exists():  # the page has its reader edit one
        settings.write_text("version = 1\n", encoding="utf-8")
    left = settings.read_bytes()
    last = [one for one in blocks(path.read_text(encoding="utf-8"), page) if one.info == "sh"][-1]
    script = "\n".join(["set -e", *(command.command for command in commands_of(last)), "pwd -P"])
    ran = subprocess.run(["sh", "-c", script], cwd=folder, env=env, capture_output=True, text=True, timeout=240)
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert ran.stdout.splitlines()[-1] == str(folder.resolve()), "the page's last commands leave the reader where they were"
    assert settings.read_bytes() == left and list((folder / PAGES[page]).glob("break-runs/*/findings/1.toml"))
