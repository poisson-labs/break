"""What Break depends on, and at what version.

Invariants pinned here (release compatibility):
- BK17.1  Prove and Trace are floors, not pins. In `pyproject.toml` and in the built wheel's and
          sdist's `Requires-Dist`, the requirement on Prove is exactly `poisson-prove>=0.7.1`, and on
          Trace exactly `poisson-trace>=0.1.0; python_version < "3.14"` and
          `poisson-trace>=0.5.1; python_version >= "3.14"`, the first Trace that runs on 3.14: no
          `==` and no upper bound on either. Rich, questionary and prompt_toolkit keep their floors,
          and there are six runtime requirements in all.
- BK17.2  Break's Prove floor is no lower than the one the oldest Trace it accepts declares, and in
          every lane the installed Prove is at or above the floor of both Break and the installed
          Trace, read from installed metadata. A newer Trace may ask for a newer Prove than Break
          does: that is the installer's to settle, and no failure of Break's. The oldest Trace Break
          accepts is the floor for the Python it runs on, 3.14 among them, where Trace is installed
          too.
- BK17.3  (the part that runs in every CI lane) at whatever Prove is installed, at the floor or the
          newest, the names Break imports from Prove's store, planner, sampler and adjustment are
          there, under modules whose names do not start with an underscore.

Why floors: one environment holds one Prove, and Break must install beside every Trace and Prove
release the resolver can pair, never narrowing what Trace admits. A Trace that changes what Break
reads changes its schema number, which the confirm module's check refuses; a Prove that moves a
name Break imports is met by the import test below, in every lane.
"""

from __future__ import annotations

import email.parser
import importlib
import importlib.metadata
import re
import sys
import tarfile
import tomllib
import zipfile

import pytest
from packaging.requirements import Requirement
from packaging.version import Version

from tests.conftest import REPO, Dist
from tests.release_compat_support import TRACE_FLOOR, TRACE_FLOOR_3_14, held_trace_is_installed, trace_floor

PROVE = "poisson-prove>=0.7.1"
TRACE = (f'poisson-trace>={TRACE_FLOOR}; python_version < "3.14"',
         f'poisson-trace>={TRACE_FLOOR_3_14}; python_version >= "3.14"')
# The three look packages, as on main, by their floors.
LOOK = ("rich>=14.2.0", "questionary>=2.1.1", "prompt_toolkit>=3.0.53")
FLOOR = re.compile(r"^(?P<name>[A-Za-z0-9_.-]+)>=(?P<version>[0-9][0-9A-Za-z.]*)$")


def _name(requirement: str) -> str:
    """The requirement's distribution name, normalised as an index normalises it."""
    return re.sub(r"[-_.]+", "-", re.split(r"[\s=<>!~\[;(]", requirement.strip(), maxsplit=1)[0]).lower()


def _same(requirement: str) -> str:
    """A requirement written so that two spellings of the same one compare equal: no spaces, one
    kind of quote, and the name normalised."""
    text = requirement.replace(" ", "").replace("'", '"')
    return _name(text) + text[len(re.split(r"[=<>!~\[;(]", text, maxsplit=1)[0]):]


def _ordinary(requirements: list[str]) -> list[str]:
    """The runtime requirements: every one that is not under an extra."""
    return [r for r in requirements if "extra" not in r.split(";", 1)[-1] or ";" not in r]


def _check_floors(requirements: list[str], where: str) -> None:
    runtime = sorted(_same(r) for r in _ordinary(requirements))
    want = sorted(_same(r) for r in (PROVE, *TRACE, *LOOK))
    assert runtime == want, f"{where}: {runtime}"
    for requirement in runtime:
        assert "==" not in requirement and "<" not in requirement.split(";", 1)[0], (where, requirement)


@pytest.fixture(scope="module")
def built(dist: Dist) -> dict[str, list[str]]:
    """The `Requires-Dist` of the wheel and of the sdist built from this tree."""
    with zipfile.ZipFile(dist.wheel) as z:
        name = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
        wheel_meta = email.parser.Parser().parsestr(z.read(name).decode("utf-8"))
    with tarfile.open(dist.sdist) as t:
        member = next(m for m in t.getmembers() if m.name.count("/") == 1 and m.name.endswith("/PKG-INFO"))
        handle = t.extractfile(member)
        assert handle is not None
        sdist_meta = email.parser.Parser().parsestr(handle.read().decode("utf-8"))
    return {"wheel": wheel_meta.get_all("Requires-Dist") or [], "sdist": sdist_meta.get_all("Requires-Dist") or []}


# ---------------------------------------------------------------------------
# BK17.1  floors, not pins
# ---------------------------------------------------------------------------


def test_pyproject_requires_prove_and_trace_as_floors_with_the_look_packages_as_on_main() -> None:
    declared = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    _check_floors(list(declared), "pyproject.toml")


@pytest.mark.parametrize("kind", ["wheel", "sdist"])
def test_the_built_metadata_requires_the_same_floors(built: dict[str, list[str]], kind: str) -> None:
    _check_floors(built[kind], kind)


@pytest.mark.parametrize("kind", ["wheel", "sdist"])
def test_no_new_runtime_requirement_and_none_on_prove_or_trace_under_an_extra(built: dict[str, list[str]],
                                                                              kind: str) -> None:
    """Six runtime requirements, and no extra brings in another requirement on Prove or Trace."""
    requires = built[kind]
    assert len(_ordinary(requires)) == 6, requires
    on_tools = [r for r in requires if _name(r) in ("poisson-prove", "poisson-trace")]
    assert sorted(_same(r) for r in on_tools) == sorted(_same(r) for r in (PROVE, *TRACE)), on_tools


# ---------------------------------------------------------------------------
# BK17.2  Break's Prove floor, the oldest Trace's, and the Prove installed
# ---------------------------------------------------------------------------

# The oldest Trace Break accepts on each Python, and the lowest Prove that release declares on PyPI. A
# published release's metadata never changes, so this is written once for each; it moves only when one of
# Break's lowest Traces does.
OLDEST_TRACE_PROVE_FLOOR = {"0.1.0": "0.4.0", "0.5.1": "0.4.0", "0.5.2": "0.7.1"}


def _declared_on(distribution: str, tool: str) -> list[Requirement]:
    """What the installed `distribution` requires of `tool` on any Python, outside any extra."""
    try:
        declared = importlib.metadata.requires(distribution) or []
    except importlib.metadata.PackageNotFoundError:
        pytest.fail(f"{distribution} is not installed, so its metadata cannot be read")
    return [Requirement(r) for r in _ordinary(declared) if _name(r) == tool]


def _requirements_on(distribution: str, tool: str) -> list[Requirement]:
    """What the installed `distribution` requires of `tool` on this Python, outside any extra."""
    return [r for r in _declared_on(distribution, tool) if r.marker is None or r.marker.evaluate()]


def _floor_of(distribution: str, tool: str, *, here: bool = True) -> str:
    """The lowest `tool` the installed `distribution` declares, when it declares that and nothing more. With `here`,
    what it declares for this Python; without, whatever Python its marker names."""
    found = _requirements_on(distribution, tool) if here else _declared_on(distribution, tool)
    assert len(found) == 1, f"{distribution} declares {[str(r) for r in found]} on {tool}"
    match = FLOOR.match(f"{found[0].name}{found[0].specifier}")
    assert match, f"{distribution} does not declare a floor on {tool}: {str(found[0])!r}"
    return match["version"]


def test_breaks_prove_floor_is_no_lower_than_the_one_the_oldest_trace_declares() -> None:
    """Break asks no less of Prove than the oldest Trace it accepts does, on 3.11 to 3.13 and on 3.14 and later.
    That Trace is installed only in the lanes that hold the lowest versions, so the floor it declares is written
    above; where it is installed, what is written is held to its metadata. A newer Trace may ask for a newer Prove
    than Break does: an installer then picks a Prove that suits both, which the next test holds."""
    held_trace_is_installed()
    here = _floor_of("poisson-break", "poisson-trace")
    assert here == trace_floor(".".join(map(str, sys.version_info[:2])))
    if Version(importlib.metadata.version("poisson-trace")) == Version(here):
        assert _floor_of("poisson-trace", "poisson-prove") == OLDEST_TRACE_PROVE_FLOOR[here]
    for oldest in (TRACE_FLOOR, TRACE_FLOOR_3_14):
        assert Version(_floor_of("poisson-break", "poisson-prove")) >= Version(OLDEST_TRACE_PROVE_FLOOR[oldest])


@pytest.mark.parametrize("distribution", ["poisson-break", "poisson-trace"])
def test_the_installed_prove_is_one_that_break_and_the_installed_trace_both_accept(distribution: str) -> None:
    """One environment holds one Prove, and the one under test is at or above the floor of each tool, read
    from that tool's installed metadata, on every Python."""
    held_trace_is_installed()
    prove = importlib.metadata.version("poisson-prove")
    refused = [str(r) for r in _requirements_on(distribution, "poisson-prove")
               if not r.specifier.contains(prove, prereleases=True)]
    assert refused == [], f"poisson-prove {prove} is installed, and {distribution} asks for {refused}"


def test_breaks_prove_floor_is_0_7_1() -> None:
    """The floor held on its own: 0.7.1 is the first Prove that documents as public every Prove name Break
    imports. `poisson_prove.sampler.SweepSpec` and `poisson_prove.executor.plan` were private before it."""
    assert _floor_of("poisson-break", "poisson-prove") == "0.7.1"


# ---------------------------------------------------------------------------
# BK17.3  the names Break imports from Prove, in every lane
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("module, names", [
    ("poisson_prove", ("Episode",)),
    ("poisson_prove.store", ("Store", "StoreError", "EpisodeRecord", "RunManifest", "config_hash")),
    ("poisson_prove.executor", ("plan", "Plan")),
    ("poisson_prove.sampler", ("SweepSpec",)),
    ("poisson_prove.stats", ("bh", "holm", "wilson")),
])
def test_prove_store_planner_sampler_and_adjustment_import_from_public_modules(module: str,
                                                                               names: tuple[str, ...]) -> None:
    """At the installed Prove, the modules Break imports for storing runs, planning, sampling and
    the correction across candidates exist under non-underscored names. No pin holds Prove at one
    release, so a Prove release that moves one is met here, in every lane, not in a hunt."""
    assert not any(part.startswith("_") for part in module.split(".")), module
    loaded = importlib.import_module(module)
    for name in names:
        assert hasattr(loaded, name), f"{module} has no {name}"


def test_the_import_test_names_every_prove_name_the_package_imports() -> None:
    """Each `from poisson_prove... import X` in Break's source is among the names held above, so a
    name Break starts importing is held too."""
    import ast

    held = {("poisson_prove", "Episode"), ("poisson_prove.executor", "plan"), ("poisson_prove.executor", "Plan"),
            ("poisson_prove.sampler", "SweepSpec"), ("poisson_prove.stats", "bh"), ("poisson_prove.stats", "holm"),
            ("poisson_prove.stats", "wilson")}
    held |= {("poisson_prove.store", n) for n in ("Store", "StoreError", "EpisodeRecord", "RunManifest", "config_hash")}
    found = set()
    for path in sorted((REPO / "src" / "poisson_break").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "poisson_prove":
                found |= {(node.module, alias.name) for alias in node.names}
    assert found, "Break imports nothing from Prove"
    assert found <= held, sorted(found - held)
