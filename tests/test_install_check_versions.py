"""The versions of Prove and Trace the install check installs beside Break.

`scripts/install_check.py` writes the versions it installs, as a script run on its own must. Held here:

- its lowest versions are the floors `pyproject.toml` declares, Trace's for Python 3.11 to 3.13 and
  for 3.14 alike, so a floor that rises there rises in the script in the same change;
- the `oldest` lanes, one on 3.11 and one on 3.14, install the floors of their own Python together,
  and the `beside` lanes, one for each Python and installer, both of the newest. A lane that mixed
  the two, the lowest Prove with the newest Trace, could not be installed once that Trace asked for a
  newer Prove than Break does.
"""

from __future__ import annotations

import importlib.util
import sys
import tomllib
from pathlib import Path
from types import ModuleType

import pytest
from packaging.requirements import Requirement

from tests.conftest import REPO


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("break_install_check_versions", REPO / "scripts" / "install_check.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _floors(python: str) -> dict[str, str]:
    """The lowest version `pyproject.toml` declares of Prove and of Trace on `python`."""
    declared = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    ours = [r for r in map(Requirement, declared) if r.name in ("poisson-prove", "poisson-trace")
            and (r.marker is None or r.marker.evaluate({"python_version": python}))]
    floors = {r.name: str(r.specifier).removeprefix(">=") for r in ours}
    assert sorted(floors) == ["poisson-prove", "poisson-trace"] and len(ours) == 2, declared
    return floors


def _installed_by(script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                  lane: str) -> list[dict[str, str]]:
    """What each environment of `lane` is asked to hold of Prove and Trace, with no environment made: the
    `name==version` words of its install line."""
    lines: list[list[str]] = []

    def install(self: object, requirements: list[str]) -> bool:
        lines.append(requirements)
        return False

    monkeypatch.setattr(script.Lane, "make", lambda self, given: True)
    monkeypatch.setattr(script.Lane, "install", install)
    wheel = tmp_path / "poisson_break-9.9.9-py3-none-any.whl"
    wheel.write_bytes(b"")
    monkeypatch.setattr(sys, "argv", ["install_check.py", "--wheel", str(wheel), "--work", str(tmp_path / "work"),
                                      "--lane", lane])
    script.main()
    assert lines, f"the {lane} lane installed nothing"
    return [dict(word.split("==") for word in line if word.startswith(("poisson-prove==", "poisson-trace==")))
            for line in lines]


def test_the_lowest_versions_are_the_floors_the_project_declares() -> None:
    script = _script()
    assert {"poisson-prove": script.OLDEST_PROVE, "poisson-trace": script.OLDEST_TRACE} == _floors("3.11")
    assert {"poisson-prove": script.OLDEST_PROVE, "poisson-trace": script.OLDEST_TRACE_3_14} == _floors("3.14")


def test_the_oldest_lanes_install_the_floors_of_their_python_together(tmp_path: Path,
                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    assert _installed_by(_script(), monkeypatch, tmp_path, "oldest") == [_floors("3.11"), _floors("3.14")]


def test_the_beside_lanes_install_the_newest_prove_and_trace_the_script_names(tmp_path: Path,
                                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    script = _script()
    newest = {"poisson-prove": script.PROVE, "poisson-trace": script.TRACE}
    assert _installed_by(script, monkeypatch, tmp_path, "beside") == [newest] * 8


def test_the_alone_lanes_install_break_alone_on_3_14(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A plain install of Break on 3.14, as a user types it: the requirement, not the line, brings Trace there."""
    assert _installed_by(_script(), monkeypatch, tmp_path, "alone") == [{}, {}]
