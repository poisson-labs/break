"""`doctor` says when Trace is missing or too old for `confirm` and `recheck`, and never refuses for it.

Invariant held here (release compatibility):
- BK17.11  `doctor`'s Trace note. With Trace missing, or older than `TRACE_VERSION`: one note more than with a Trace
           Break takes, carrying `TRACE_VERSION` (that `confirm` and `recheck` need Trace at that version or later),
           the same note on Python 3.14 or later as on 3.13, naming no Python; the verdict and the exit code are what they
           are with Trace, since `hunt` needs no Trace; plain and pretty carry the same facts; `--json`'s `trace` is
           the version Trace's `--version` printed, or null. With a Trace at or above `TRACE_VERSION`, no note. Every
           `doctor` result carries both, ready or not ready. `doctor` asks Trace for `--version` only, never for the
           probe.

The note is found as the one `note:` line the run with a missing or old Trace has and the run with Trace does not;
its facts are read from it, never its words.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, json_document, notes, out_lines, project, verdict
from tests.look_support import TERMINALS, strip
from tests.release_compat_support import env, run, trace_calls

#: The versions a test sets, by what the check makes of them.
OLD = ("0.1.0a1", "0.0.1")
TAKEN = ("0.1.0", "1.0.0")


def _floor() -> str:
    from poisson_break.confirm import TRACE_VERSION

    return str(TRACE_VERSION)


def _names_the_floor(text: str) -> bool:
    """`TRACE_VERSION` as a version of its own, not as the start of a longer one (`0.1.0a1` does not name `0.1.0`)."""
    return re.search(rf"(?<![\w.]){re.escape(_floor())}(?!\.?\w)", text) is not None


def _extra(without: list[str], with_trace: list[str]) -> list[str]:
    """The lines of `without` that `with_trace` does not have, once `with_trace` is all there, in order."""
    extra = [line for line in without if line not in with_trace]
    assert [line for line in without if line not in extra] == with_trace, (without, with_trace)
    return extra


@pytest.fixture
def ready(tmp_path: Path) -> Any:
    return project(tmp_path / "ready")


@pytest.fixture
def not_ready(tmp_path: Path) -> Any:
    return project(tmp_path / "not-ready", write=False)


@pytest.mark.parametrize("trace", ["missing", *OLD])
def test_a_missing_or_old_trace_is_one_note_carrying_the_floor_and_nothing_else_changes(
        ready: Any, tmp_path: Path, trace: str) -> None:
    without = run(ready, ["doctor"], tmp_path / "without", trace=trace)
    with_trace = run(ready, ["doctor"], tmp_path / "with", trace="0.1.0")
    assert without.exit == with_trace.exit == CODES["done"], (without, with_trace)
    assert verdict(without) == verdict(with_trace)
    assert out_lines(without) == out_lines(with_trace)
    (note,) = _extra(notes(without), notes(with_trace))
    assert _names_the_floor(note), note


@pytest.mark.parametrize("trace", TAKEN)
def test_a_trace_at_or_above_the_floor_is_no_note(ready: Any, tmp_path: Path, trace: str) -> None:
    taken = run(ready, ["doctor"], tmp_path / "taken", trace=trace)
    floor = run(ready, ["doctor"], tmp_path / "floor", trace="0.1.0")
    assert taken.exit == CODES["done"], taken
    assert notes(taken) == notes(floor)
    assert not any(_names_the_floor(n) for n in notes(taken)), notes(taken)


@pytest.mark.parametrize("python", ["3.14.0", "3.15.2"])
def test_on_3_14_or_later_the_note_is_the_one_on_3_13(ready: Any, tmp_path: Path, python: str) -> None:
    without = run(ready, ["doctor"], tmp_path / "without", python=python, trace="missing")
    with_trace = run(ready, ["doctor"], tmp_path / "with", python=python, trace="0.1.0")
    on_313 = run(ready, ["doctor"], tmp_path / "3.13", python="3.13.0", trace="missing")
    assert without.exit == with_trace.exit == on_313.exit == CODES["done"]
    (note,) = _extra(notes(without), notes(with_trace))
    assert _names_the_floor(note), note
    assert notes(without) == notes(on_313)
    assert python not in note and "3.13" not in note and "3.11" not in note, note


@pytest.mark.parametrize("trace", ["missing", "0.1.0a1"])
def test_plain_and_pretty_carry_the_same_facts(ready: Any, tmp_path: Path, trace: str) -> None:
    pretty = run(ready, ["doctor"], tmp_path / "pretty", trace=trace, streams=TERMINALS)
    pretty_ok = run(ready, ["doctor"], tmp_path / "pretty-ok", trace="0.1.0", streams=TERMINALS)
    assert pretty.exit == pretty_ok.exit == CODES["done"]
    lines = [line.strip() for line in strip(pretty.out + "\n" + pretty.err).splitlines() if line.strip()]
    lines_ok = [line.strip() for line in strip(pretty_ok.out + "\n" + pretty_ok.err).splitlines() if line.strip()]
    added = " ".join(line for line in lines if line not in lines_ok)
    assert _names_the_floor(added), added


@pytest.mark.parametrize("trace, shown", [("missing", None), ("0.1.0a1", "0.1.0a1"), ("0.0.1", "0.0.1"),
                                          ("0.1.0", "0.1.0"), ("1.0.0", "1.0.0")])
def test_json_s_trace_is_the_version_trace_printed_or_null(ready: Any, not_ready: Any, tmp_path: Path,
                                                           trace: str, shown: str | None) -> None:
    for proj, code in ((ready, CODES["done"]), (not_ready, CODES["check"])):
        ran = run(proj, ["doctor", "--json"], tmp_path / proj.folder.name, trace=trace)
        assert ran.exit == code, ran
        document = json_document(ran)
        assert "trace" in document, document
        assert document["trace"] == shown


@pytest.mark.parametrize("trace", ["missing", "0.1.0a1"])
def test_a_not_ready_doctor_carries_the_note_too_and_its_exit_is_as_with_trace(not_ready: Any, tmp_path: Path,
                                                                               trace: str) -> None:
    without = run(not_ready, ["doctor"], tmp_path / "without", trace=trace)
    with_trace = run(not_ready, ["doctor"], tmp_path / "with", trace="0.1.0")
    assert without.exit == with_trace.exit == CODES["check"], (without, with_trace)
    assert verdict(without) == verdict(with_trace)
    (note,) = _extra(notes(without), notes(with_trace))
    assert _names_the_floor(note), note


@pytest.mark.parametrize("words", [["doctor"], ["doctor", "--json"], ["doctor", "--run", "--yes"]])
def test_doctor_asks_trace_for_its_version_only(ready: Any, tmp_path: Path, words: list[str]) -> None:
    log = tmp_path / "calls.jsonl"
    ran = run(ready, words, tmp_path, trace="0.1.0", log=log)
    assert ran.exit == CODES["done"], ran
    asked = trace_calls(log)
    assert asked, "doctor did not ask Trace for its version"
    assert all(words == ["--version"] for words in asked), asked


def test_the_child_set_up_with_no_trace_has_none(ready: Any, tmp_path: Path) -> None:
    """The tests' own check of `trace="missing"`: in the child, `poisson_trace` cannot be imported, its metadata is
    not found, and `python -m poisson_trace --version` prints nothing."""
    import subprocess
    import sys

    from tests.commands_support import child_env

    body = ("import importlib.metadata as m, subprocess, sys\n"
            "try:\n    import poisson_trace\n    print('imported')\nexcept ImportError:\n    print('no module')\n"
            "try:\n    m.version('poisson-trace')\n    print('metadata')\nexcept m.PackageNotFoundError:\n"
            "    print('no metadata')\n"
            "done = subprocess.run([sys.executable, '-m', 'poisson_trace', '--version'], capture_output=True, "
            "text=True)\nprint('printed' if done.stdout.strip() else 'printed nothing')\n")
    done = subprocess.run([sys.executable, "-c", body], env=child_env(ready, **env(tmp_path, trace="missing")),
                          cwd=ready.folder, capture_output=True, text=True, timeout=120)
    assert done.stdout.split("\n")[:3] == ["no module", "no metadata", "printed nothing"], done
