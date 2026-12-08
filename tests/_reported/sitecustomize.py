"""What a child the release-compatibility tests start is told about its own interpreter and packages.

Put first on `PYTHONPATH` by `tests/release_compat_support.py`, before the network guard's folder. Python imports
only the first `sitecustomize` it finds, so this one runs the guard's first, then:

- `BREAK_TEST_HIDDEN` (distribution names, comma-separated): `importlib.metadata` finds no metadata for them, as
  when they are not installed.
- `BREAK_TEST_BLOCKED` (top-level module names, comma-separated): importing them fails as a missing module does.
- `BREAK_TEST_PYTHON` (for example `3.14.0`): the interpreter reports that version. `sys.version_info` and
  `sys.version` say it, and so `platform.python_version()`, which reads `sys.version`, says it too. CI has no
  Python 3.14, and this is how the tests show what Break does on one: everything else in the child is the real
  interpreter. The packages Break imports that are not its own (Prove, and through it NumPy, pandas, pyarrow and
  SciPy; Rich, questionary and prompt_toolkit) are imported first, under the real version: SciPy takes another path
  on 3.14, one that needs 3.14's own standard library. Break's own modules load after, under the version reported.
"""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.metadata
import os
import sys
from pathlib import Path
from typing import Any

_GUARD = Path(__file__).resolve().parents[1] / "_guard" / "sitecustomize.py"
exec(compile(_GUARD.read_text(encoding="utf-8"), str(_GUARD), "exec"))  # the guard, as it runs alone


def _normal(name: str) -> str:
    return name.replace("_", "-").replace(".", "-").lower()


_hidden = {_normal(n) for n in os.environ.get("BREAK_TEST_HIDDEN", "").split(",") if n.strip()}
if _hidden:
    _from_name = importlib.metadata.Distribution.from_name.__func__  # type: ignore[attr-defined]

    def _hiding(cls: Any, name: str) -> Any:
        if _normal(name) in _hidden:
            raise importlib.metadata.PackageNotFoundError(name)
        return _from_name(cls, name)

    importlib.metadata.Distribution.from_name = classmethod(_hiding)  # type: ignore[assignment, method-assign]

_blocked = {n.strip() for n in os.environ.get("BREAK_TEST_BLOCKED", "").split(",") if n.strip()}


class _Blocked(importlib.abc.MetaPathFinder):
    def find_spec(self, name: str, path: Any, target: Any = None) -> None:
        if name.split(".")[0] in _blocked:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
        return None


if _blocked:
    sys.meta_path.insert(0, _Blocked())


class _VersionInfo(tuple):  # type: ignore[type-arg]
    """A tuple with `sys.version_info`'s five names."""

    major = property(lambda self: self[0])
    minor = property(lambda self: self[1])
    micro = property(lambda self: self[2])
    releaselevel = property(lambda self: self[3])
    serial = property(lambda self: self[4])


_FIRST = ("poisson_prove", "poisson_prove.store", "poisson_prove.executor", "poisson_prove.sampler",
          "poisson_prove.stats", "rich", "rich.console", "rich.table", "rich.text", "rich.live", "questionary",
          "prompt_toolkit")

_python = os.environ.get("BREAK_TEST_PYTHON")
if _python:
    for _name in _FIRST:
        try:
            importlib.import_module(_name)
        except ImportError:
            pass  # blocked, or not installed: Break meets that itself
    _parts = (tuple(int(part) for part in _python.split(".")) + (0, 0, 0))[:3]
    sys.version_info = _VersionInfo((*_parts, "final", 0))  # type: ignore[assignment]
    sys.version = _python + " " + sys.version.split(" ", 1)[1]
