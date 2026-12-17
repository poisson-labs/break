"""Python 3.14, and `--version`'s first two words.

Invariants held here (release compatibility):
- BK17.9   Trace on every Python: the wheel requires Trace on every Python Break installs on, from 0.1.0 on Python
           3.11 to 3.13 and from the first Trace that runs on 3.14 on 3.14 and later, each line under a
           `python_version` marker for its own Pythons; no other runtime requirement carries a Python marker, and
           in the dev extra only mypy does, held at a later version on 3.14 where the newest numpy's type stubs
           need it. Break's own `Requires-Python` stays `>=3.11` with no cap, and its classifiers name 3.11, 3.12
           and 3.13 only, the Pythons every Poisson Labs tool supports. (Real installs on 3.14 are the release's
           install check.)
- BK17.10  What a user on Python 3.14 or later sees is what a user on 3.13 sees. With Trace, `confirm` and `recheck`
           run and store their findings. With no Trace (Break installed without its requirements), both refuse
           before any run, exit 1, with the one `error:` line and the one `next:` line Break gives on 3.13 with no
           Trace, which name no Python, and nothing is stored; the library's refusal is the same. `init`, `doctor`,
           `hunt`, `findings`, `replay` and `catalog` with no Trace give what they give on the same interpreter with
           Trace; for `doctor` that is the same verdict, exit code, rows and every `--json` key but `trace`, with the
           one note of `tests/test_release_compat_doctor.py` added.
- BK17.12  `poisson-break --version` prints one line, exits 0, and its first two words are `poisson-break` and
           `poisson_break.__version__`, with Trace installed, with Trace's metadata absent, with Prove's absent, and on
           3.14 with no Trace. The lab's start check reads those two words.

How a child is reported as 3.14, with Trace or with none: `tests/release_compat_support.py`. A refusal is pinned by its exit
code, its one `error:` line and the facts it carries, never by its sentence.
"""

from __future__ import annotations

import email.parser
import json
import platform
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest
from packaging.requirements import Requirement

from tests.commands_support import (
    CODES,
    MIXED,
    MIXED_CANDIDATES,
    MIXED_SETTINGS,
    Project,
    cli,
    errors,
    json_document,
    nexts,
    notes,
    out_lines,
    prepared,
    project,
)
from tests.release_compat_support import RECORDED, env, files_of, run, trace_floor

#: A document Trace printed: `different`, failed more in the new run. With it the stand-in answers every check the
#: commands ask of it, whatever the counts, so a project here gets its findings with no model and no real Trace.
ANSWER = next(json.loads(line)["stdout"] for line in RECORDED.read_text(encoding="utf-8").splitlines()
              if json.loads(line)["made_from"] == "planted: confirm-control against confirm-1")
WITH_TRACE: dict[str, Any] = {"patch": {"*": {"stdout": ANSWER, "exit": 0}}}
NO_TRACE: dict[str, Any] = {"trace": "missing"}


@pytest.fixture(scope="module")
def found(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """A project whose hunt `desk-1` holds three findings with their reference arms, and whose hunt `desk-2` holds
    its candidates and no confirm stage."""
    tmp = tmp_path_factory.mktemp("found")
    proj = project(tmp, MIXED, **MIXED_SETTINGS)
    prepared(proj, MIXED_CANDIDATES)
    ran = run(proj, ["confirm", "--yes", "--hunt", "desk-1"], tmp / "setup", **WITH_TRACE)
    assert ran.exit == CODES["done"], ran
    assert sorted(p.name for p in (proj.hunt("desk-1") / "findings").iterdir()) == ["1.toml", "2.toml", "3.toml"]
    prepared(proj, MIXED_CANDIDATES, name="desk-2")
    return proj


# ---------------------------------------------------------------------------
# BK17.9  the marker, and Break's own Python
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def wheel_metadata(wheel: Path) -> email.message.Message:
    with zipfile.ZipFile(wheel) as z:
        name = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
        return email.parser.Parser().parsestr(z.read(name).decode("utf-8"))


@pytest.mark.parametrize("python", ["3.11", "3.12", "3.13", "3.14", "3.15"])
def test_trace_is_required_on_every_python_from_the_floor_there(wheel_metadata: email.message.Message,
                                                                 python: str) -> None:
    requires = [Requirement(r) for r in wheel_metadata.get_all("Requires-Dist") or []]
    marked = [r for r in requires if r.marker is not None and "python_version" in str(r.marker)]
    assert {r.name for r in marked if "extra" not in str(r.marker)} == {"poisson-trace"}, [str(r) for r in requires]
    assert {r.name for r in marked if "extra" in str(r.marker)} == {"mypy"}, [str(r) for r in requires]
    here = [r for r in requires if r.name == "poisson-trace"
            and (r.marker is None or r.marker.evaluate({"python_version": python, "extra": ""}))]
    assert [str(r.specifier) for r in here] == [f">={trace_floor(python)}"], [str(r) for r in here]


def test_breaks_own_python_is_3_11_or_later_uncapped_and_tested_on_3_11_to_3_13(
        wheel_metadata: email.message.Message) -> None:
    assert wheel_metadata["Requires-Python"].replace(" ", "") == ">=3.11"
    pythons = sorted(c.rsplit("::", 1)[1].strip() for c in wheel_metadata.get_all("Classifier") or []
                     if re.fullmatch(r"Programming Language :: Python :: 3\.\d+", c))
    assert pythons == ["3.11", "3.12", "3.13"]


# ---------------------------------------------------------------------------
# BK17.10  confirm and recheck on 3.14 as on 3.13
# ---------------------------------------------------------------------------

REFUSED = [pytest.param(["confirm", "--yes", "--hunt", "desk-2"], "desk-2", id="confirm"),
           pytest.param(["recheck", "--yes", "--hunt", "desk-1"], "desk-1", id="recheck")]


@pytest.mark.parametrize("python", ["3.14.0", "3.15.2"])
@pytest.mark.parametrize("words, hunt", REFUSED)
def test_on_3_14_or_later_with_no_trace_the_refusal_is_the_one_on_3_13(
        found: Project, tmp_path: Path, words: list[str], hunt: str, python: str) -> None:
    before = files_of(found.hunt(hunt))
    ran = run(found, words, tmp_path / "later", python=python, **NO_TRACE)
    on_313 = run(found, words, tmp_path / "3.13", python="3.13.0", **NO_TRACE)
    assert ran.exit == on_313.exit == CODES["refused"], (ran, on_313)
    assert "Traceback" not in ran.err
    (line,) = errors(ran)
    assert (errors(ran), nexts(ran)) == (errors(on_313), nexts(on_313))
    assert python not in line and "3.13" not in line, line
    assert files_of(found.hunt(hunt)) == before


@pytest.mark.parametrize("python", ["3.13.0", "3.14.0"])
@pytest.mark.parametrize("words, hunt", REFUSED)
def test_reported_as_another_python_with_no_trace_the_refusal_is_the_one_on_the_real_interpreter(
        found: Project, tmp_path: Path, words: list[str], hunt: str, python: str) -> None:
    """Which Python Break runs on does not change the refusal: reported as 3.13 or as 3.14, it is the line Break gives
    on the real interpreter, which names no Python."""
    reported = run(found, words, tmp_path / "reported", python=python, **NO_TRACE)
    real = run(found, words, tmp_path / "real", **NO_TRACE)
    assert reported.exit == real.exit == CODES["refused"], (reported, real)
    assert len(errors(reported)) == 1, reported
    assert (errors(reported), nexts(reported)) == (errors(real), nexts(real))
    assert platform.python_version() not in errors(real)[0] and python not in errors(reported)[0], real


@pytest.mark.parametrize("python", ["3.14.0", "3.15.2"])
def test_on_3_14_or_later_with_trace_confirm_and_recheck_run(tmp_path: Path, python: str) -> None:
    """A project of its own, so the hunts the refusals above hold unchanged are not touched."""
    proj = project(tmp_path / "project", MIXED, **MIXED_SETTINGS)
    prepared(proj, MIXED_CANDIDATES)
    confirmed = run(proj, ["confirm", "--yes", "--hunt", "desk-1"], tmp_path / "confirm", python=python,
                    **WITH_TRACE)
    assert confirmed.exit == CODES["done"], confirmed
    assert errors(confirmed) == [], confirmed
    assert sorted(p.name for p in (proj.hunt("desk-1") / "findings").iterdir()) == ["1.toml", "2.toml", "3.toml"]
    rechecked = run(proj, ["recheck", "--yes", "--hunt", "desk-1"], tmp_path / "recheck", python=python,
                    **WITH_TRACE)
    assert rechecked.exit == CODES["done"], rechecked
    assert errors(rechecked) == [], rechecked


def test_the_library_refuses_confirm_with_no_trace_alike_on_every_python(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The confirm module's own refusal, under the command: `trace missing`, before any run, and the same words on the
    real interpreter, reported as 3.13 and reported as 3.14, none of them naming a Python."""
    from tests.confirm_support import PLANTED, confirm_module, ready, refused, stand_in

    stand_in(monkeypatch, tmp_path, missing=True)
    h = ready(tmp_path / "hunts", PLANTED)
    runs = h.target.runs
    real = refused(confirm_module().confirm, h)

    class Info(tuple):  # type: ignore[type-arg]
        major = property(lambda self: self[0])
        minor = property(lambda self: self[1])
        micro = property(lambda self: self[2])

    rest = sys.version.split(" ", 1)[1]
    with monkeypatch.context() as patched:
        patched.setattr(sys, "version_info", Info((3, 14, 0, "final", 0)))
        patched.setattr(sys, "version", "3.14.0 " + rest)
        on_314 = refused(confirm_module().confirm, h)
    with monkeypatch.context() as patched:
        patched.setattr(sys, "version_info", Info((3, 13, 0, "final", 0)))
        patched.setattr(sys, "version", "3.13.0 " + rest)
        on_313 = refused(confirm_module().confirm, h)
    assert on_314.reason == on_313.reason == real.reason == "trace missing"
    assert str(on_314) == str(on_313) == str(real)
    assert "\n" not in str(real)
    assert not any(python in str(real) for python in ("3.13", "3.14", platform.python_version())), str(real)
    assert h.target.runs == runs


# ---------------------------------------------------------------------------
# BK17.10  the six other verbs on 3.14 with no Trace
# ---------------------------------------------------------------------------

SAME = [pytest.param(["findings", "--hunt", "desk-1"], id="findings"),
        pytest.param(["findings", "2", "--hunt", "desk-1", "--json"], id="findings one --json"),
        pytest.param(["replay", "1", "--hunt", "desk-1"], id="replay"),
        pytest.param(["catalog"], id="catalog"),
        pytest.param(["catalog", "--json"], id="catalog --json")]


@pytest.mark.parametrize("words", SAME)
def test_on_3_14_with_no_trace_findings_replay_and_catalog_print_what_they_print_with_trace(
        found: Project, tmp_path: Path, words: list[str]) -> None:
    without = run(found, words, tmp_path / "without", python="3.14.0", **NO_TRACE)
    with_trace = run(found, words, tmp_path / "with", python="3.14.0", **WITH_TRACE)
    assert without.exit == CODES["done"], without
    assert (without.exit, without.out, without.err) == (with_trace.exit, with_trace.out, with_trace.err)


@pytest.mark.parametrize("json_flag", [False, True])
def test_on_3_14_with_no_trace_doctor_is_as_with_trace_but_for_its_trace_note_and_key(
        found: Project, tmp_path: Path, json_flag: bool) -> None:
    words = ["doctor", "--json"] if json_flag else ["doctor"]
    without = run(found, words, tmp_path / "without", python="3.14.0", **NO_TRACE)
    with_trace = run(found, words, tmp_path / "with", python="3.14.0", **WITH_TRACE)
    assert without.exit == with_trace.exit == CODES["done"], (without, with_trace)
    if json_flag:
        a, b = json_document(without), json_document(with_trace)
        assert {k: v for k, v in a.items() if k != "trace"} == {k: v for k, v in b.items() if k != "trace"}
        assert a["trace"] is None
        return
    assert out_lines(without) == out_lines(with_trace)
    extra = [n for n in notes(without) if n not in notes(with_trace)]
    assert [n for n in notes(without) if n not in extra] == notes(with_trace)
    assert len(extra) == 1, notes(without)


def _same_folder(text: str, folder: Path) -> str:
    return text.replace(str(folder.resolve()), "<folder>").replace(str(folder), "<folder>")


@pytest.mark.parametrize("words", [pytest.param(["hunt", "--yes"], id="hunt"),
                                   pytest.param(["init", "--example", "desk"], id="init --example")])
def test_on_3_14_with_no_trace_hunt_and_init_do_what_they_do_with_trace(tmp_path: Path, words: list[str]) -> None:
    """Each in a fresh folder of its own, so the two runs start from the same files."""
    fresh = words[0] == "init"
    without = project(tmp_path / "without", write=not fresh)
    with_trace = project(tmp_path / "with", write=not fresh)
    a = run(without, words, tmp_path / "a", python="3.14.0", **NO_TRACE)
    b = run(with_trace, words, tmp_path / "b", python="3.14.0", **WITH_TRACE)
    assert a.exit == CODES["done"], a
    assert a.exit == b.exit
    assert _same_folder(a.out, without.folder) == _same_folder(b.out, with_trace.folder)
    assert _same_folder(a.err, without.folder) == _same_folder(b.err, with_trace.folder)
    assert sorted(files_of(without.folder)) == sorted(files_of(with_trace.folder))


# ---------------------------------------------------------------------------
# BK17.12  --version's first two words
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("how", [
    pytest.param({}, id="with trace"),
    pytest.param({"hidden": ["poisson-trace"]}, id="no trace metadata"),
    pytest.param({"trace": "missing"}, id="no trace"),
    pytest.param({"hidden": ["poisson-prove"], "blocked": ["poisson_prove"]}, id="no prove"),
    pytest.param({"hidden": ["poisson-prove", "poisson-trace"], "blocked": ["poisson_prove", "poisson_trace"]},
                 id="neither"),
    pytest.param({"python": "3.14.0", "trace": "missing"}, id="3.14 no trace"),
])
def test_version_s_first_two_words_are_poisson_break_and_its_version(tmp_path: Path, how: dict[str, Any]) -> None:
    import poisson_break

    proj = project(tmp_path, write=False)
    ran = cli(proj, "--version", **env(tmp_path, **how))
    assert ran.exit == 0, ran
    lines = ran.out.splitlines()
    assert len(lines) == 1, ran.out
    assert lines[0].split()[:2] == ["poisson-break", poisson_break.__version__]
