"""The confirm module's names, and what its source may and may not do.

Break computes no statistic. Any test, interval, detection limit or adjustment comes from Trace's command or from a
function of Prove. The public names are held here too. Trace is a command, run as `python -m poisson_trace`, never
imported.

The behaviour that shows the numbers are read and not computed is in `test_confirm_numbers.py`; here the source.
"""

from __future__ import annotations

import ast
import importlib.metadata
from pathlib import Path

from tests.confirm_support import PUBLIC_NAMES, confirm_module
from tests.release_compat_support import TRACE_RUNS_HERE, held_trace_is_left_out

SRC = Path(__file__).resolve().parents[1] / "src" / "poisson_break"
CONFIRM = SRC / "confirm.py"

# Names a module would reach for to compute a p-value, an interval or a correction of its own, beyond the package
# check's list (tests/test_package.py): the arithmetic of a test or a score interval, and ranking p-values.
COMPUTING = frozenset({"sqrt", "isqrt", "erf", "erfc", "lgamma", "gamma", "log1p", "expm1", "comb", "factorial",
                       "NormalDist", "argsort", "cumsum", "accumulate", "minimum", "maximum"})
STATISTICS = ("scipy", "statsmodels", "sklearn", "pingouin", "statistics")


def _tree() -> ast.Module:
    return ast.parse(CONFIRM.read_text(encoding="utf-8"), filename=str(CONFIRM))


def test_the_public_names_are_there() -> None:
    module = confirm_module()
    missing = [name for name in PUBLIC_NAMES if not hasattr(module, name)]
    assert missing == []
    assert set(PUBLIC_NAMES) <= set(module.__all__)


def test_confirm_error_is_a_value_error() -> None:
    """The module's one refusal is a `ValueError`; each refusal's `.reason` is held where it is raised."""
    assert issubclass(confirm_module().ConfirmError, ValueError)


def test_the_installed_trace_is_at_or_above_trace_version() -> None:
    """`TRACE_VERSION` is the oldest Trace this module reads, and the Trace installed beside Break is that one or
    later, compared as PEP 440 orders versions (`packaging`, a dev requirement, is the reference here; Break itself
    does not depend on it). Red while no Trace is installed on a Python Trace runs on, as the other tests that read
    Trace are; on a later one, Break's requirement leaves Trace out, and that is held."""
    from packaging.version import Version

    if not TRACE_RUNS_HERE:
        held_trace_is_left_out()
        return
    floor = confirm_module().TRACE_VERSION
    assert Version(importlib.metadata.version("poisson-trace")) >= Version(floor)


def test_no_module_imports_trace() -> None:
    """Trace declares its command and JSON as its surface; Break calls the command."""
    hits = []
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(a.name.split(".")[0] == "poisson_trace" for a in node.names):
                hits.append(path.name)
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "poisson_trace":
                hits.append(path.name)
    assert hits == []


def test_only_the_confirm_module_names_trace_s_command() -> None:
    """`ask_trace` is "the one place Trace's command is called" (BK7): no other module names it."""
    naming = sorted(p.name for p in SRC.rglob("*.py")
                    if "poisson_trace" in p.read_text(encoding="utf-8") and p.name != "confirm.py")
    assert naming == []
    assert "poisson_trace" in CONFIRM.read_text(encoding="utf-8")


def test_the_module_imports_no_statistics_library_and_nothing_that_computes_one() -> None:
    """No `scipy`, no `statistics` and none of the others: nothing here tests, ranks or transforms p-values."""
    bad = []
    for node in ast.walk(_tree()):
        if isinstance(node, ast.Import):
            bad += [a.name for a in node.names if a.name.split(".")[0] in STATISTICS]
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in STATISTICS:
            bad.append(node.module or "")
    assert bad == []


def test_the_module_names_no_arithmetic_of_a_test_an_interval_or_a_correction() -> None:
    names: set[str] = set()
    for node in ast.walk(_tree()):
        if isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.alias):
            names.add(node.name.split(".")[-1])
    assert sorted(names & COMPUTING) == []


def test_the_adjustment_is_prove_s() -> None:
    """The p-values are adjusted with Prove's public adjustment: the module takes `bh` from `poisson_prove.stats`,
    where Prove lists it, and nothing from `poisson_prove.diff`, which Prove keeps private."""
    found = False
    for node in ast.walk(_tree()):
        if isinstance(node, ast.ImportFrom) and node.module == "poisson_prove.stats":
            found = found or any(a.name == "bh" for a in node.names)
        if isinstance(node, ast.ImportFrom) and node.module == "poisson_prove":
            found = found or any(a.name == "stats" for a in node.names)
            assert not any(a.name == "diff" for a in node.names)
        if isinstance(node, ast.ImportFrom):
            assert node.module != "poisson_prove.diff"
        if isinstance(node, ast.Import):
            found = found or any(a.name == "poisson_prove.stats" for a in node.names)
            assert not any(a.name == "poisson_prove.diff" for a in node.names)
    assert found
