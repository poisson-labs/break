"""Python 3.14, and `--version`'s first two words.

Invariants held here (release compatibility):
- BK17.9   The marker: the wheel requires Trace with `python_version < "3.14"`, and no other requirement carries a
           Python marker. Break's own `Requires-Python` stays `>=3.11` with no cap, and its classifiers name 3.11,
           3.12 and 3.13 only. (Real installs on 3.14 are the release's install check.)
- BK17.10  What a user on Python 3.14 sees, with no Trace installed: `confirm` and `recheck` refuse before any run,
           exit 1, with one `error:` line that names the Pythons Trace runs on (3.11 to 3.13) and the running Python,
           and one `next:` line to an environment on 3.13 with Break installed there; nothing is stored. `init`,
           `doctor`, `hunt`, `findings`, `replay` and `catalog` give what they give on the same interpreter with
           Trace; for `doctor` that is the same verdict, exit code, rows and every `--json` key but `trace`, with the
           one note of `tests/test_release_compat_doctor.py` added. Reported as 3.13 with no Trace, the refusal is the
           line Break gives on a real interpreter Trace runs on, which names no Python; on a real one it does not run
           on, the refusal is the line Break gives when that version is reported.
- BK17.12  `poisson-break --version` prints one line, exits 0, and its first two words are `poisson-break` and
           `poisson_break.__version__`, with Trace installed, with Trace's metadata absent, with Prove's absent, and on
           3.14 with no Trace. The lab's start check reads those two words.

How a child is reported as 3.14 with no Trace: `tests/release_compat_support.py`. A refusal is pinned by its exit
code, its one `error:` line and the facts it carries, never by its sentence.
"""

from __future__ import annotations

import email.parser
import json
import platform
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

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
from tests.conftest import REPO
from tests.release_compat_support import HIGHEST, LOWEST, RECORDED, TRACE_RUNS_HERE, env, files_of, run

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
def wheel_metadata(tmp_path_factory: pytest.TempPathFactory) -> email.message.Message:
    out = tmp_path_factory.mktemp("wheel")
    done = subprocess.run([sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-d", str(out)],
                          cwd=REPO, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stdout + done.stderr
    (wheel,) = out.glob("*.whl")
    with zipfile.ZipFile(wheel) as z:
        name = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
        return email.parser.Parser().parsestr(z.read(name).decode("utf-8"))


def test_trace_alone_carries_the_marker_below_3_14(wheel_metadata: email.message.Message) -> None:
    requires = wheel_metadata.get_all("Requires-Dist") or []
    marked = {r.split(";")[0].strip().split(">")[0].split("=")[0].strip().lower():
              r.split(";", 1)[1].replace(" ", "").replace("'", '"')
              for r in requires if ";" in r and "python_version" in r}
    assert marked == {"poisson-trace": 'python_version<"3.14"'}, requires


def test_breaks_own_python_is_3_11_or_later_uncapped_and_tested_on_3_11_to_3_13(
        wheel_metadata: email.message.Message) -> None:
    assert wheel_metadata["Requires-Python"].replace(" ", "") == ">=3.11"
    pythons = sorted(c.rsplit("::", 1)[1].strip() for c in wheel_metadata.get_all("Classifier") or []
                     if re.fullmatch(r"Programming Language :: Python :: 3\.\d+", c))
    assert pythons == ["3.11", "3.12", "3.13"]


# ---------------------------------------------------------------------------
# BK17.10  confirm and recheck on 3.14 with no Trace
# ---------------------------------------------------------------------------

REFUSED = [pytest.param(["confirm", "--yes", "--hunt", "desk-2"], "desk-2", id="confirm"),
           pytest.param(["recheck", "--yes", "--hunt", "desk-1"], "desk-1", id="recheck")]


@pytest.mark.parametrize("python", ["3.14.0", "3.15.2"])
@pytest.mark.parametrize("words, hunt", REFUSED)
def test_on_3_14_or_later_with_no_trace_the_refusal_names_the_pythons_and_a_next_on_3_13(
        found: Project, tmp_path: Path, words: list[str], hunt: str, python: str) -> None:
    before = files_of(found.hunt(hunt))
    ran = run(found, words, tmp_path, python=python, **NO_TRACE)
    assert ran.exit == CODES["refused"], ran
    assert "Traceback" not in ran.err
    (line,) = errors(ran)
    assert LOWEST in line and HIGHEST in line and python in line, line
    (after,) = nexts(ran)
    assert HIGHEST in after and "poisson-break" in after, after
    assert files_of(found.hunt(hunt)) == before


@pytest.mark.parametrize("words, hunt", REFUSED)
def test_reported_as_3_13_with_no_trace_the_refusal_is_the_one_on_the_real_interpreter(
        found: Project, tmp_path: Path, words: list[str], hunt: str) -> None:
    """On a real interpreter later than any Trace runs on, the two sides are held apart: what is reported as 3.13 is
    refused as 3.11 is, and the real one as its own version is when that is reported."""
    reported = run(found, words, tmp_path / "reported", python="3.13.0", **NO_TRACE)
    real = run(found, words, tmp_path / "real", **NO_TRACE)
    assert reported.exit == real.exit == CODES["refused"], (reported, real)
    assert len(errors(reported)) == 1, reported
    if TRACE_RUNS_HERE:
        assert (errors(reported), nexts(reported)) == (errors(real), nexts(real))
    else:
        oldest = run(found, words, tmp_path / "oldest", python="3.11.0", **NO_TRACE)
        itself = run(found, words, tmp_path / "itself", python=platform.python_version(), **NO_TRACE)
        assert (errors(reported), nexts(reported)) == (errors(oldest), nexts(oldest))
        assert (errors(itself), nexts(itself)) == (errors(real), nexts(real))
        assert platform.python_version() in errors(real)[0] and HIGHEST in errors(real)[0], real
        assert HIGHEST not in errors(reported)[0], reported
    assert "3.13.0" not in errors(reported)[0]


def test_the_library_refuses_confirm_on_3_14_with_no_trace_naming_the_pythons(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The confirm module's own refusal, under the command: `trace missing`, before any run, carrying the range and
    the running Python; reported as 3.13 it is the refusal of a real interpreter Trace runs on, and reported as 3.14
    it is the refusal of a real one it does not."""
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
    assert LOWEST in str(on_314) and HIGHEST in str(on_314) and "3.14.0" in str(on_314), str(on_314)
    assert "\n" not in str(on_314)
    if TRACE_RUNS_HERE:
        assert str(on_313) == str(real)
    else:
        assert str(on_314).replace("3.14.0", platform.python_version()) == str(real)
        assert HIGHEST not in str(on_313) and "3.13.0" not in str(on_313), str(on_313)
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
