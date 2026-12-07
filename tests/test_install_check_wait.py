"""The install check waits for pip's index before it installs a version from PyPI.

Right after an upload PyPI's JSON can list a version a few seconds before the index pip installs
from does, and an install made in that gap fails though nothing is wrong with the release. So
`scripts/install_check.py` asks pip's index until it lists the version, for a bounded time:

- `index_lists` reads `pip index versions`' "Available versions:" line, word for word;
- `wait_for_index` asks once at least, then every `every` seconds, and gives up once the next
  ask would pass `seconds`, saying which it was.
"""

from __future__ import annotations

import importlib.util
import stat
import sys
from pathlib import Path
from types import ModuleType

import pytest

from tests.conftest import REPO


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("break_install_check", REPO / "scripts" / "install_check.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _fake_python(folder: Path, out: str, code: int = 0) -> str:
    """An executable that prints `out` whatever it is asked, as `python -m pip index versions` would."""
    path = folder / "python"
    path.write_text(f"#!/bin/sh\ncat <<'EOF'\n{out}EOF\nexit {code}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


LISTED = "poisson-break (0.3.0)\nAvailable versions: 0.3.0, 0.2.0, 0.1.1\n"


@pytest.mark.parametrize("version, listed", [("0.3.0", True), ("0.2.0", True), ("0.3", False), ("0.3.1", False)])
def test_index_lists_reads_the_available_versions_line_word_for_word(tmp_path: Path, version: str,
                                                                     listed: bool) -> None:
    assert _script().index_lists(version, python=_fake_python(tmp_path, LISTED)) is listed


def test_index_lists_is_false_when_pip_lists_nothing(tmp_path: Path) -> None:
    assert _script().index_lists("0.3.0", python=_fake_python(tmp_path, "", code=1)) is False


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def test_the_wait_ends_when_the_index_lists_the_version(capsys: pytest.CaptureFixture[str]) -> None:
    clock = _Clock()
    answers = iter([False, False, True])
    assert _script().wait_for_index("0.3.1", seconds=600, asked=lambda: next(answers), sleep=clock.sleep,
                                    clock=clock) is True
    assert clock.slept == [15.0, 15.0]
    assert "ok   pip's index lists poisson-break 0.3.1 after 30 s" in capsys.readouterr().out


def test_the_wait_is_bounded_and_says_it_failed(capsys: pytest.CaptureFixture[str]) -> None:
    clock = _Clock()
    asked: list[float] = []

    def never() -> bool:
        asked.append(clock.now)
        return False

    assert _script().wait_for_index("0.3.1", seconds=60, asked=never, sleep=clock.sleep, clock=clock) is False
    assert asked == [0.0, 15.0, 30.0, 45.0, 60.0]
    assert clock.now <= 60
    assert "FAIL pip's index did not list poisson-break 0.3.1 within 60 s" in capsys.readouterr().out


def test_a_wait_of_no_time_still_asks_once() -> None:
    clock = _Clock()
    asked: list[float] = []
    assert _script().wait_for_index("0.3.1", seconds=0, asked=lambda: asked.append(clock.now) or True,
                                    sleep=clock.sleep, clock=clock) is True
    assert asked == [0.0] and clock.slept == []
