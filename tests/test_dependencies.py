"""What Break depends on, and at what version.

Invariants pinned here (Break — Plan, release compatibility):
- BK17.1  Prove and Trace are floors, not pins. In `pyproject.toml` and in the built wheel's and
          sdist's `Requires-Dist`, the requirement on Prove is exactly `poisson-prove>=0.6.0` and on
          Trace exactly `poisson-trace>=0.1.0; python_version < "3.14"`: no `==` and no upper bound
          on either. Rich, questionary and prompt_toolkit keep their floors, and there are five
          runtime requirements in all.
- BK17.2  Break's Prove floor is no lower than Trace's own, read from both packages' installed
          metadata, never from a constant, so every Prove Break takes, Trace takes too.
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
import subprocess
import sys
import tarfile
import tomllib
import zipfile

import pytest

from tests.conftest import REPO

PROVE = "poisson-prove>=0.6.0"
TRACE = 'poisson-trace>=0.1.0; python_version < "3.14"'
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
    want = sorted(_same(r) for r in (PROVE, TRACE, *LOOK))
    assert runtime == want, f"{where}: {runtime}"
    for requirement in runtime:
        assert "==" not in requirement and "<" not in requirement.split(";", 1)[0], (where, requirement)


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> dict[str, list[str]]:
    """The `Requires-Dist` of the wheel and of the sdist built from this tree."""
    out = tmp_path_factory.mktemp("dist")
    done = subprocess.run([sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-t", "sdist", "-d", str(out)],
                          cwd=REPO, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stdout + done.stderr
    (wheel,) = out.glob("*.whl")
    (sdist,) = out.glob("*.tar.gz")
    with zipfile.ZipFile(wheel) as z:
        name = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
        wheel_meta = email.parser.Parser().parsestr(z.read(name).decode("utf-8"))
    with tarfile.open(sdist) as t:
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
    """Five runtime requirements, and no extra brings in a second requirement on Prove or Trace."""
    requires = built[kind]
    assert len(_ordinary(requires)) == 5, requires
    on_tools = [r for r in requires if _name(r) in ("poisson-prove", "poisson-trace")]
    assert sorted(_same(r) for r in on_tools) == sorted(_same(r) for r in (PROVE, TRACE)), on_tools


# ---------------------------------------------------------------------------
# BK17.2  Break's Prove floor is no lower than Trace's
# ---------------------------------------------------------------------------


def _prove_floor_of(distribution: str) -> str:
    try:
        declared = importlib.metadata.requires(distribution) or []
    except importlib.metadata.PackageNotFoundError:
        pytest.fail(f"{distribution} is not installed, so its metadata cannot be read")
    found = [r for r in _ordinary(declared) if _name(r) == "poisson-prove"]
    assert len(found) == 1, f"{distribution} declares {found} on poisson-prove"
    match = FLOOR.match(found[0].split(";", 1)[0].replace(" ", ""))
    assert match, f"{distribution} does not declare a floor on poisson-prove: {found[0]!r}"
    return match["version"]


def test_breaks_prove_floor_is_no_lower_than_the_one_trace_declares() -> None:
    """Read from both packages' installed metadata: whatever Trace is installed, Break asks no less
    of Prove than Trace does, so one environment holds one Prove that both take."""
    def key(version: str) -> tuple[int, ...]:
        return tuple(int(part) for part in version.split("."))

    assert key(_prove_floor_of("poisson-break")) >= key(_prove_floor_of("poisson-trace"))


def test_breaks_prove_floor_is_0_6_0() -> None:
    """The floor held on its own: 0.6.0 is the first Prove whose stability page promises
    `poisson_prove.store.config_hash`, the cell key Break reads and writes."""
    assert _prove_floor_of("poisson-break") == "0.6.0"


# ---------------------------------------------------------------------------
# BK17.3  the names Break imports from Prove, in every lane
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("module, names", [
    ("poisson_prove", ("Episode",)),
    ("poisson_prove.store", ("Store", "StoreError", "EpisodeRecord", "RunManifest", "config_hash")),
    ("poisson_prove.executor", ("plan", "Plan")),
    ("poisson_prove.sampler", ("SweepSpec",)),
    ("poisson_prove.stats", ("bh", "holm")),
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
            ("poisson_prove.sampler", "SweepSpec"), ("poisson_prove.stats", "bh"), ("poisson_prove.stats", "holm")}
    held |= {("poisson_prove.store", n) for n in ("Store", "StoreError", "EpisodeRecord", "RunManifest", "config_hash")}
    found = set()
    for path in sorted((REPO / "src" / "poisson_break").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "poisson_prove":
                found |= {(node.module, alias.name) for alias in node.names}
    assert found, "Break imports nothing from Prove"
    assert found <= held, sorted(found - held)
