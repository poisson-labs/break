"""The Trace check before any run of `confirm` or `recheck`: Trace 0.1.0 and later is taken, and its schema is read.

Invariants held here (Break — Plan, release compatibility):
- BK17.4  A Trace at or above the floor is taken: with the stand-in answering `--version` as each of `0.1.0`, `0.1`,
          `0.1.0.post1`, `0.1.1`, `0.2.0rc1` and `1.0.0`, and the probe as `poisson-trace.fix-check/2`, the check
          passes and the stage starts.
- BK17.5  Below it, or unreadable, is refused: as each of `0.1.0a1`, `0.1.0rc2`, `0.1.0.dev1`, `0.0.1`,
          `0.1.0+local`, `v0.1.0` and a word that is not a version, a `ConfirmError` with reason `trace version`,
          before any run, nothing stored, one line carrying the version found and `TRACE_VERSION`; from the command,
          exit 1 with one `error:` line and its `next:`.
- BK17.6  Versions are ordered as PEP 440 orders them, for the forms Break reads: release parts of unequal length
          (`0.1` equals `0.1.0`), `.devN` before `aN` before `bN` before `rcN` before the release before `.postN`,
          and numbers compared as numbers (`0.10.0` above `0.9.0`).
- BK17.7  Another schema is refused: the probe answering `poisson-trace.fix-check/3` or `/1` is `trace schema`,
          before any run, at an accepted version later than the floor, as at the floor.
- BK17.8  No new dependency: the package imports nothing outside the standard library, Prove and the three look
          packages, and no `packaging`.

And `TRACE_VERSION`, a public name kept: `"0.1.0"`, the oldest Trace this module reads, still in `__all__`.

**How the order is read without a public function for it.** Break adds no public name, so BK17.6 is read from the
check itself: `TRACE_VERSION` is set (on the module, as the check reads it when it runs) to one version and the
stand-in says the other, and the probe answers with another schema. A version the check takes goes on to the probe
and is refused as `trace schema`; one it does not take is refused as `trace version`. Both come before any run. The
table is also held to `packaging`'s order, which the tests have through hatchling and Break does not use.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path
from typing import Any

import pytest

from tests import confirm_targets as targets
from tests.commands_support import CODES, MIXED, MIXED_CANDIDATES, MIXED_SETTINGS, errors, nexts, prepared, project
from tests.confirm_support import (
    PLANTED,
    SCHEMA,
    calls,
    confirm_module,
    hunt_module,
    ready,
    refused,
    stand_in,
)
from tests.conftest import REPO
from tests.release_compat_support import files_of, run

TAKEN = ("0.1.0", "0.1", "0.1.0.post1", "0.1.1", "0.2.0rc1", "1.0.0")
REFUSED = ("0.1.0a1", "0.1.0rc2", "0.1.0.dev1", "0.0.1", "0.1.0+local", "v0.1.0", "unknown")
OTHER_SCHEMA = {"*": {"set": {"schema": "poisson-trace.fix-check/3"}}}

#: Pairs, the lower first.
BELOW = (
    ("0.1", "0.1.1"), ("0.9", "0.9.0.1"), ("1", "1.0.1"),
    ("0.1.0.dev1", "0.1.0a1"), ("0.1.0a1", "0.1.0b1"), ("0.1.0b1", "0.1.0rc1"), ("0.1.0rc1", "0.1.0"),
    ("0.1.0", "0.1.0.post1"), ("0.1.0.dev1", "0.1.0"), ("0.1.0a1.dev1", "0.1.0a1"), ("0.1.0rc1.post1", "0.1.0"),
    ("0.1.0.post1.dev1", "0.1.0.post1"), ("0.1.0", "0.1.0.post1.dev1"), ("0.1.0.post1", "0.1.1.dev1"),
    ("0.9.0", "0.10.0"), ("1.9", "1.10"), ("0.1.0a2", "0.1.0a10"), ("0.1.0rc9", "0.1.0rc10"),
    ("0.1.0.post9", "0.1.0.post10"), ("0.1.0.dev9", "0.1.0.dev10"), ("0.2.0rc1", "0.2.0"), ("0.1.9", "0.2.0a1"),
)
#: Pairs that are the same version.
EQUAL = (("0.1", "0.1.0"), ("1", "1.0.0"), ("0.1.0", "0.1.0.0"), ("2.0a1", "2.0.0a1"))


def _confirm_arms(h: Any) -> list[str]:
    from poisson_prove.store import Store

    return [r for r in Store(h.store).runs() if "-confirm-" in r]


@pytest.fixture
def h(tmp_path: Path) -> Any:
    return ready(tmp_path / "hunts", PLANTED)


def test_trace_version_is_0_1_0_and_still_public() -> None:
    module = confirm_module()
    assert module.TRACE_VERSION == "0.1.0"
    assert "TRACE_VERSION" in module.__all__


def test_trace_version_s_docstring_says_it_is_the_oldest_trace_read() -> None:
    """Its meaning changed from the one version to the oldest; the string under it says which."""
    tree = ast.parse((REPO / "src" / "poisson_break" / "confirm.py").read_text(encoding="utf-8"))
    body = tree.body
    at = next(i for i, node in enumerate(body) if isinstance(node, ast.AnnAssign | ast.Assign)
              and "TRACE_VERSION" in ast.unparse(node.targets[0] if isinstance(node, ast.Assign) else node.target))
    doc = body[at + 1]
    assert isinstance(doc, ast.Expr) and isinstance(doc.value, ast.Constant), "TRACE_VERSION has no docstring"
    assert "oldest" in doc.value.value.lower(), doc.value.value


# ---------------------------------------------------------------------------
# BK17.4  at or above the floor is taken
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("version", TAKEN)
def test_a_trace_at_or_above_the_floor_is_taken_and_the_stage_starts(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, h: Any, version: str) -> None:
    log = stand_in(monkeypatch, tmp_path, version=version, patch={"*": {"set": {"schema": SCHEMA}}})
    runs = h.target.runs
    done = confirm_module().confirm(h)
    assert len(done.tested) == len(PLANTED.candidates)
    assert h.target.runs > runs
    assert [c["argv"] for c in calls(log)][:1] == [["--version"]]


@pytest.mark.parametrize("version", ["0.1.0", "1.0.0"])
def test_recheck_takes_a_trace_at_or_above_the_floor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, h: Any,
                                                    version: str) -> None:
    stand_in(monkeypatch, tmp_path, version="0.1.0")
    assert confirm_module().confirm(h).findings
    stand_in(monkeypatch, tmp_path / "again", version=version)
    again = hunt_module().open_hunt(h.settings, target=targets.Coin(weak=targets.MENDED), cases=PLANTED.cases,
                                    name=h.name, existing=True)
    (found,) = confirm_module().recheck(again)
    assert found.phrase == "fails less"


# ---------------------------------------------------------------------------
# BK17.5  below it, or unreadable, is refused
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("version", REFUSED)
def test_a_trace_below_the_floor_or_unreadable_is_refused_before_any_run(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, h: Any, version: str) -> None:
    log = stand_in(monkeypatch, tmp_path, version=version)
    runs = h.target.runs
    before = files_of(Path(h.folder))
    error = refused(confirm_module().confirm, h)
    assert error.reason == "trace version"
    message = str(error)
    assert "\n" not in message
    assert version in message and confirm_module().TRACE_VERSION in message, message
    assert h.target.runs == runs
    assert _confirm_arms(h) == []
    assert files_of(Path(h.folder)) == before
    assert [c["argv"] for c in calls(log)] == [["--version"]]


@pytest.mark.parametrize("version", ["0.1.0a1", "v0.1.0"])
def test_recheck_refuses_a_trace_below_the_floor_or_unreadable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                              h: Any, version: str) -> None:
    stand_in(monkeypatch, tmp_path, version="0.1.0")
    assert confirm_module().confirm(h).findings
    stand_in(monkeypatch, tmp_path / "again", version=version)
    again = hunt_module().open_hunt(h.settings, target=targets.Coin(), cases=PLANTED.cases, name=h.name,
                                    existing=True)
    assert refused(confirm_module().recheck, again).reason == "trace version"
    assert again.target.runs == 0


@pytest.mark.parametrize("version", ["0.1.0a1", "0.1.0+local", "unknown"])
def test_the_command_refuses_a_trace_below_the_floor_in_one_line_with_a_next(tmp_path: Path, version: str) -> None:
    proj = project(tmp_path, MIXED, **MIXED_SETTINGS)
    prepared(proj, MIXED_CANDIDATES)
    before = files_of(proj.hunt("desk-1"))
    ran = run(proj, ["confirm", "--yes"], tmp_path / "trace", trace=version)
    assert ran.exit == CODES["refused"], ran
    assert "Traceback" not in ran.err
    (line,) = errors(ran)
    assert version in line, line
    assert len(nexts(ran)) == 1, ran
    assert files_of(proj.hunt("desk-1")) == before


# ---------------------------------------------------------------------------
# BK17.6  the order is PEP 440's
# ---------------------------------------------------------------------------


def test_the_table_is_pep_440_s_order() -> None:
    from packaging.version import Version

    assert all(Version(low) < Version(high) for low, high in BELOW)
    assert all(Version(a) == Version(b) for a, b in EQUAL)


def _taken(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, h: Any, *, floor: str, found: str) -> bool:
    """Whether the check takes Trace `found` with `TRACE_VERSION` set to `floor`: taken goes on to the probe, which
    answers with another schema; not taken stops at the version."""
    monkeypatch.setattr(confirm_module(), "TRACE_VERSION", floor)
    stand_in(monkeypatch, tmp_path, version=found, patch=OTHER_SCHEMA)
    reason = refused(confirm_module().confirm, h).reason
    assert reason in ("trace schema", "trace version"), reason
    return bool(reason == "trace schema")


@pytest.mark.parametrize("low, high", BELOW, ids=[f"{a}<{b}" for a, b in BELOW])
def test_a_version_below_the_floor_is_refused_and_one_above_it_taken(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, h: Any, low: str, high: str) -> None:
    runs = h.target.runs
    assert _taken(monkeypatch, tmp_path / "up", h, floor=low, found=high)
    assert not _taken(monkeypatch, tmp_path / "down", h, floor=high, found=low)
    assert h.target.runs == runs


@pytest.mark.parametrize("a, b", EQUAL, ids=[f"{a}={b}" for a, b in EQUAL])
def test_the_same_version_written_two_ways_is_taken_either_way(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                               h: Any, a: str, b: str) -> None:
    assert _taken(monkeypatch, tmp_path / "ab", h, floor=a, found=b)
    assert _taken(monkeypatch, tmp_path / "ba", h, floor=b, found=a)


# ---------------------------------------------------------------------------
# BK17.7  another schema is refused, at a later Trace too
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("version", [None, "0.2.0rc1", "1.0.0"])
@pytest.mark.parametrize("schema", ["poisson-trace.fix-check/3", "poisson-trace.fix-check/1"])
def test_another_schema_is_refused_before_any_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, h: Any,
                                                   version: str | None, schema: str) -> None:
    stand_in(monkeypatch, tmp_path, version=version, patch={"*": {"set": {"schema": schema}}})
    runs = h.target.runs
    assert refused(confirm_module().confirm, h).reason == "trace schema"
    assert h.target.runs == runs
    assert _confirm_arms(h) == []


def test_recheck_refuses_another_schema_at_a_later_trace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                        h: Any) -> None:
    stand_in(monkeypatch, tmp_path)
    assert confirm_module().confirm(h).findings
    stand_in(monkeypatch, tmp_path / "again", version="1.0.0", patch=OTHER_SCHEMA)
    again = hunt_module().open_hunt(h.settings, target=targets.Coin(), cases=PLANTED.cases, name=h.name,
                                    existing=True)
    assert refused(confirm_module().recheck, again).reason == "trace schema"
    assert again.target.runs == 0


# ---------------------------------------------------------------------------
# BK17.8  no new dependency
# ---------------------------------------------------------------------------

#: What the package may import beside the standard library and itself.
ALLOWED = {"poisson_prove", "rich", "questionary", "prompt_toolkit"}


def test_the_package_imports_only_the_standard_library_prove_and_the_look_packages() -> None:
    found: dict[str, set[str]] = {}
    for path in sorted((REPO / "src" / "poisson_break").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                found.setdefault(name.split(".")[0], set()).add(path.name)
    outside = {top: files for top, files in found.items()
               if top not in sys.stdlib_module_names and top not in ALLOWED and top != "poisson_break"}
    assert outside == {}
    assert "packaging" not in found
