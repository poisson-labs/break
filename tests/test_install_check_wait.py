"""The install check waits for pip's index, and for uv, before it installs a version from PyPI.

Right after an upload PyPI's JSON can list a version a few seconds before the index pip installs
from does, and uv's view of the index can trail pip's by a minute more; an install made in that
gap fails though nothing is wrong with the release. So `scripts/install_check.py` asks pip's
index until it lists the version, and then, when a uv lane is to run, asks uv until it resolves
the exact version with the index read afresh, each for a bounded time:

- `index_lists` reads `pip index versions`' "Available versions:" line, word for word;
- `uv_resolves` asks `uv pip compile --refresh --no-deps` for `poisson-break==X.Y.Z` alone and
  reads the pinned line it prints back, word for word;
- `wait_for_index` and `wait_for_uv` ask once at least, then every `every` seconds, and give up
  once the next ask would pass `seconds`, saying which it was;
- the second form waits for uv only when a uv lane runs, on the same `--wait` as pip's.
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


# ---------------------------------------------------------------------------
# uv's view of the index
# ---------------------------------------------------------------------------


def _fake_uv(folder: Path, out: str, err: str = "", code: int = 0) -> tuple[str, Path]:
    """An executable that records what it was asked and the requirement file it was handed, then prints `out` and
    `err`, as `uv pip compile` would."""
    log = folder / "asked.txt"
    path = folder / "uv"
    path.write_text(f"#!/bin/sh\necho \"$@\" >> '{log}'\ncat \"$3\" >> '{log}'\n"
                    f"cat <<'EOF'\n{out}EOF\ncat <<'EOF' >&2\n{err}EOF\nexit {code}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path), log


@pytest.mark.parametrize("version, resolved", [("0.3.1", True), ("0.3", False), ("0.3.10", False)])
def test_uv_resolves_reads_the_pinned_line_word_for_word(tmp_path: Path, version: str, resolved: bool) -> None:
    uv, _ = _fake_uv(tmp_path, "poisson-break==0.3.1\n")
    assert _script().uv_resolves(version, uv=uv) is resolved


def test_uv_resolves_asks_for_the_exact_version_with_the_index_read_afresh(tmp_path: Path) -> None:
    uv, log = _fake_uv(tmp_path, "poisson-break==0.3.1\n")
    assert _script().uv_resolves("0.3.1", uv=uv, python_version="3.13") is True
    words, requirement = log.read_text(encoding="utf-8").splitlines()
    assert words.split()[:2] == ["pip", "compile"]
    for flag in ("--refresh", "--no-deps"):
        assert flag in words.split()
    assert "--python-version 3.13" in words
    assert requirement == "poisson-break==0.3.1"


def test_uv_resolves_is_false_when_uv_finds_no_such_version(tmp_path: Path,
                                                           capsys: pytest.CaptureFixture[str]) -> None:
    uv, _ = _fake_uv(tmp_path, "", err="  cause: Because there is no version of poisson-break==0.3.2 and you require "
                                       "poisson-break==0.3.2, we can conclude that your requirements are unsatisfiable.\n",
                     code=1)
    assert _script().uv_resolves("0.3.2", uv=uv) is False
    assert "note" not in capsys.readouterr().out


def test_uv_resolves_is_false_and_says_why_when_uv_fails_otherwise(tmp_path: Path,
                                                                  capsys: pytest.CaptureFixture[str]) -> None:
    uv, _ = _fake_uv(tmp_path, "", err="error: Failed to fetch: `https://pypi.org/simple/poisson-break/`\n", code=2)
    assert _script().uv_resolves("0.3.1", uv=uv) is False
    assert "note uv pip compile exited 2" in capsys.readouterr().out


def test_the_uv_wait_ends_when_uv_resolves_the_version(capsys: pytest.CaptureFixture[str]) -> None:
    clock = _Clock()
    answers = iter([False, False, False, True])
    assert _script().wait_for_uv("0.3.1", seconds=600, asked=lambda: next(answers), sleep=clock.sleep,
                                 clock=clock) is True
    assert clock.slept == [15.0, 15.0, 15.0]
    assert "ok   uv resolves poisson-break==0.3.1 after 45 s" in capsys.readouterr().out


def test_the_uv_wait_is_bounded_and_says_it_failed(capsys: pytest.CaptureFixture[str]) -> None:
    clock = _Clock()
    asked: list[float] = []

    def never() -> bool:
        asked.append(clock.now)
        return False

    assert _script().wait_for_uv("0.3.1", seconds=60, asked=never, sleep=clock.sleep, clock=clock) is False
    assert asked == [0.0, 15.0, 30.0, 45.0, 60.0]
    assert "FAIL uv did not resolve poisson-break==0.3.1 within 60 s" in capsys.readouterr().out


class _Run:
    """The install check's `main` with its waits and lanes stood in for: what was asked, in order."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, pip: bool = True, uv: bool = True,
                 uv_on_path: bool = True) -> None:
        self.script = _script()
        self.asked: list[tuple[str, object, object]] = []
        monkeypatch.setattr(self.script, "wait_for_index",
                            lambda version, *, seconds, **_: self.asked.append(("pip", version, seconds)) or pip)
        monkeypatch.setattr(self.script, "wait_for_uv",
                            lambda version, *, seconds, python_version="3.11", **_:
                            self.asked.append(("uv", version, (seconds, python_version))) or uv)
        monkeypatch.setattr(self.script, "beside",
                            lambda lane, *a, **k: self.asked.append(("lane", lane.name, None)))
        monkeypatch.setattr(self.script, "no_trace",
                            lambda lane, *a, **k: self.asked.append(("lane", lane.name, None)))
        real_which = self.script.shutil.which
        monkeypatch.setattr(self.script.shutil, "which",
                            lambda name, *a, **k: ("/bin/uv" if uv_on_path else None) if name == "uv"
                            else real_which(name, *a, **k))

    def __call__(self, monkeypatch: pytest.MonkeyPatch, *words: str) -> int:
        monkeypatch.setattr(sys, "argv", ["install_check.py", *words])
        return int(self.script.main())

    def kinds(self) -> list[str]:
        return [kind for kind, _, _ in self.asked]


def test_after_the_upload_uv_is_waited_for_after_pip_on_the_same_timeout(tmp_path: Path,
                                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    run = _Run(monkeypatch)
    run(monkeypatch, "--version", "0.3.1", "--work", str(tmp_path / "work"), "--wait", "300", "--python", "3.12")
    assert run.asked[:2] == [("pip", "0.3.1", 300.0), ("uv", "0.3.1", (300.0, "3.12"))]
    assert set(run.kinds()[2:]) == {"lane"}


def test_a_uv_wait_that_fails_runs_no_lane(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = _Run(monkeypatch, uv=False)
    assert run(monkeypatch, "--version", "0.3.1", "--work", str(tmp_path / "work")) == 1
    assert run.kinds() == ["pip", "uv"]


def test_a_pip_wait_that_fails_asks_uv_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = _Run(monkeypatch, pip=False)
    assert run(monkeypatch, "--version", "0.3.1", "--work", str(tmp_path / "work")) == 1
    assert run.kinds() == ["pip"]


@pytest.mark.parametrize("words", [
    pytest.param(("--installer", "pip"), id="pip lanes only"),
    pytest.param(("--lane", "oldest"), id="the oldest lane, which is pip's"),
    pytest.param(("--lane", "no-trace", "--python", "3.12"), id="no lane that runs"),
])
def test_uv_is_not_waited_for_when_no_uv_lane_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                  words: tuple[str, ...]) -> None:
    run = _Run(monkeypatch)
    run(monkeypatch, "--version", "0.3.1", "--work", str(tmp_path / "work"), *words)
    assert "uv" not in run.kinds()
    assert run.kinds()[0] == "pip"


def test_uv_is_waited_for_on_the_lowest_python_asked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = _Run(monkeypatch)
    run(monkeypatch, "--version", "0.3.1", "--work", str(tmp_path / "work"), "--python", "3.14", "--python", "3.13")
    assert [asked for kind, _, asked in run.asked if kind == "uv"] == [(600.0, "3.13")]


def test_the_wheel_form_and_a_wait_of_no_time_wait_for_neither(tmp_path: Path,
                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    wheel = tmp_path / "poisson_break-0.3.1-py3-none-any.whl"
    wheel.write_bytes(b"")
    run = _Run(monkeypatch)
    run(monkeypatch, "--wheel", str(wheel), "--work", str(tmp_path / "w1"))
    run(monkeypatch, "--version", "0.3.1", "--wait", "0", "--work", str(tmp_path / "w2"))
    assert set(run.kinds()) == {"lane"}


def test_with_no_uv_on_the_machine_uv_is_not_waited_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = _Run(monkeypatch, uv_on_path=False)
    run(monkeypatch, "--version", "0.3.1", "--work", str(tmp_path / "work"))
    assert run.kinds()[0] == "pip" and "uv" not in run.kinds()


def test_waiting_only_waits_for_pip_s_index(monkeypatch: pytest.MonkeyPatch) -> None:
    run = _Run(monkeypatch)
    assert run(monkeypatch, "--version", "0.3.1", "--wait-only") == 0
    assert run.kinds() == ["pip"]
