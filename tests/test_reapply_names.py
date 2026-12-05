"""The re-apply module's public names, and what loading it loads.

Invariants held here:
- BK18.1  `poisson_break.reapply.__all__` is exactly its eight names; it has no `session` and no `reapplied`; and
          `conditioned` and `chosen` have exactly their signatures: no `seed` parameter in `conditioned`, `settings`,
          `hunt`, `case` and `prepare` keyword-only with their defaults, `case` keyword-only in `chosen`.
- BK18.2  Break does not know the lab, and loading the module loads little: no file of the package names the lab's
          package or its variables, the module reads no environment; in a fresh child, importing it adds only the
          standard library's modules and Break's own, opens no socket and reads no key-like variable; and the same
          holds after `chosen` on a finding file alone. (The package's own import probe, BK0.5, is not edited.)
"""

from __future__ import annotations

import inspect
from pathlib import Path

from tests.conftest import REPO
from tests.reapply_support import LAB_FINDING, PUBLIC, child, reapply

SRC = REPO / "src" / "poisson_break"


# ---------------------------------------------------------------------------
# BK18.1
# ---------------------------------------------------------------------------


def test_bk18_1_the_module_offers_exactly_its_eight_names() -> None:
    module = reapply()
    assert list(module.__all__) == list(PUBLIC)
    for name in PUBLIC:
        assert hasattr(module, name), name
    assert not hasattr(module, "session")
    assert not hasattr(module, "reapplied")
    assert module.REAPPLIED_SCHEMA == "poisson_break.reapplied/1"
    assert module.REAPPLIED_KEY == "poisson_break_reapplied"
    assert issubclass(module.ReapplyError, ValueError)


def test_bk18_1_conditioned_takes_the_target_and_the_condition_and_no_seed() -> None:
    sig = inspect.signature(reapply().conditioned)
    params = list(sig.parameters.values())
    assert [p.name for p in params] == ["target", "condition", "settings", "hunt", "case", "prepare"]
    assert "seed" not in sig.parameters
    for p in params[:2]:
        assert p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD and p.default is inspect.Parameter.empty, p
    defaults = {"settings": "break.toml", "hunt": None, "case": None, "prepare": None}
    for p in params[2:]:
        assert p.kind is inspect.Parameter.KEYWORD_ONLY, p
        assert p.default == defaults[p.name], p


def test_bk18_1_chosen_takes_the_finding_and_a_case_by_keyword() -> None:
    sig = inspect.signature(reapply().chosen)
    params = list(sig.parameters.values())
    assert [p.name for p in params] == ["finding", "case"]
    assert params[0].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD and params[0].default is inspect.Parameter.empty
    assert params[1].kind is inspect.Parameter.KEYWORD_ONLY and params[1].default is None


# ---------------------------------------------------------------------------
# BK18.2
# ---------------------------------------------------------------------------


def test_bk18_2_no_file_of_the_package_names_the_lab_and_the_module_reads_no_environment() -> None:
    files = sorted(p for p in SRC.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    assert files
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        assert "poisson_labs" not in text and "POISSON_LABS" not in text, path
    source = (SRC / "reapply.py").read_text(encoding="utf-8")
    assert "environ" not in source and "getenv" not in source


PROBE = r'''
import json, os, sys

sockets = []
def hook(event, args):
    if event.startswith("socket."):
        sockets.append(event)
sys.addaudithook(hook)

read = []
_getitem, _contains, _get = os._Environ.__getitem__, os._Environ.__contains__, os._Environ.get
def getitem(self, key):
    read.append(str(key)); return _getitem(self, key)
def contains(self, key):
    read.append(str(key)); return _contains(self, key)
def get(self, key, default=None):
    read.append(str(key)); return _get(self, key, default)
os._Environ.__getitem__ = getitem
os._Environ.__contains__ = contains
os._Environ.get = get

before = set(sys.modules)
import poisson_break.reapply as reapply
after_import = sorted(set(sys.modules) - before)
CHOSEN
after_chosen = sorted(set(sys.modules) - before)
print(json.dumps({"import": after_import, "chosen": after_chosen, "sockets": sockets, "env": sorted(set(read))}))
'''

WORDS = ("POISSON", "KEY", "TOKEN", "SECRET", "PASSWORD")


def _foreign(loaded: list[str]) -> list[str]:
    import sys

    return [m for m in loaded if m.split(".")[0] not in sys.stdlib_module_names and m.split(".")[0] != "poisson_break"]


def test_bk18_2_importing_the_module_loads_only_the_standard_library_and_break(tmp_path: Path) -> None:
    out = child(PROBE.replace("CHOSEN", "pass"), cwd=tmp_path)
    assert _foreign(out["import"]) == []
    for heavy in ("poisson_prove", "numpy", "pandas", "pyarrow"):
        assert not any(m == heavy or m.startswith(heavy + ".") for m in out["import"]), heavy
    assert out["sockets"] == []
    assert [n for n in out["env"] if any(w in n.upper() for w in WORDS)] == []


def test_bk18_2_the_same_after_chosen_on_a_finding_file_alone(tmp_path: Path) -> None:
    path = tmp_path / "pin" / "finding.toml"
    path.parent.mkdir()
    path.write_text(LAB_FINDING, encoding="utf-8")
    out = child(PROBE.replace("CHOSEN", f"got = reapply.chosen({str(path)!r}); assert got.case == 'order-status'"),
                cwd=tmp_path)
    assert _foreign(out["chosen"]) == []
    assert not any(m.startswith("poisson_prove") for m in out["chosen"])
    assert out["sockets"] == []
    assert [n for n in out["env"] if any(w in n.upper() for w in WORDS)] == []
