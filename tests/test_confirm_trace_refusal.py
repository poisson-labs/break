"""Trace's refusal, read in either form: nothing on stdout, or one document whose verdict is
`refused` or `stopped`.

Trace refuses two runs it cannot compare. Today it prints nothing on stdout when it does; the
shared command-line rules move every tool to printing one document instead, with the verb's
schema, the verdict `refused` (or `stopped` on Ctrl-C), a `sentence` and `next`. Break reads both
the same way, so it keeps working on either side of that change:

- in `confirm`, a candidate whose arm has no case left to compare is `not confirmed` with the
  note `nothing to compare`, whichever form the refusal takes;
- in `confirm` and `recheck`, a refusal while there are cases to compare is no answer
  (`trace answer`), with the same words whichever form it takes, and the runs are kept;
- the document is read by its verdict alone: its schema may be any of Trace's, as Trace's
  Ctrl-C document names `/1` today.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.confirm_support import (
    DEAD,
    PLANTED,
    confirm_module,
    open_scenario,
    ready,
    refused,
    rows,
    stand_in,
)


def _document(verdict: str, schema: str = "poisson-trace.fix-check/2") -> str:
    return json.dumps({"schema": schema, "verdict": verdict,
                       "sentence": "no input is left to compare",
                       "next": ["poisson-trace fix-check --help"]}, indent=2) + "\n"


#: The refusal in each form Break reads, as the stand-in's change to its answer.
FORMS = [
    pytest.param({"stdout": "", "exit": 1}, id="nothing printed"),
    pytest.param({"stdout": _document("refused"), "exit": 1}, id="a refused document"),
    pytest.param({"stdout": _document("stopped"), "exit": 130}, id="a stopped document"),
    pytest.param({"stdout": _document("stopped", "poisson-trace.fix-check/1"), "exit": 130},
                 id="a stopped document under another schema"),
    pytest.param({"stdout": _document("refused"), "exit": 0}, id="a refused document and an exit of 0"),
]


def _not_compared(tested: Any) -> tuple[Any, ...]:
    return (tested.verdict, tested.note, tested.p, tested.adjusted_p, tested.difference, tested.rate)


@pytest.mark.parametrize("patch", FORMS)
def test_a_candidate_trace_refuses_for_want_of_cases_is_nothing_to_compare(tmp_path: Path,
                                                                           monkeypatch: pytest.MonkeyPatch,
                                                                           patch: dict[str, Any]) -> None:
    stand_in(monkeypatch, tmp_path / "plain")
    plain = confirm_module().confirm(ready(tmp_path / "a", DEAD))
    stand_in(monkeypatch, tmp_path / "form", patch={"confirm-1": patch})
    done = confirm_module().confirm(ready(tmp_path / "b", DEAD))
    gone, other = done.tested
    assert _not_compared(gone) == ("not confirmed", "nothing to compare", None, None, None, None)
    assert tuple(gone.no_outcome) == tuple(done.design.cases)
    assert [(t.verdict, t.note, t.p, t.adjusted_p) for t in done.tested] == [
        (t.verdict, t.note, t.p, t.adjusted_p) for t in plain.tested]
    assert other.p is not None


def _confirm_refusal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, patch: dict[str, Any]) -> Any:
    stand_in(monkeypatch, tmp_path, patch={"confirm-2": patch})
    h = ready(tmp_path / "hunts", PLANTED)
    error = refused(confirm_module().confirm, h)
    for arm in ("confirm-control", "confirm-1", "confirm-2", "confirm-3"):
        assert len(rows(h, arm)) == 30, arm
    return error


@pytest.mark.parametrize("patch", FORMS)
def test_confirm_reads_a_refusal_with_cases_to_compare_as_no_answer_in_one_set_of_words(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, patch: dict[str, Any]) -> None:
    empty = _confirm_refusal(tmp_path / "empty", monkeypatch, {"stdout": "", "exit": 1})
    error = _confirm_refusal(tmp_path / "form", monkeypatch, patch)
    assert error.reason == empty.reason == "trace answer"
    assert str(error).replace(str(tmp_path / "form"), "") == str(empty).replace(str(tmp_path / "empty"), "")
    assert "refused" in str(error)


def _recheck_refusal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, patch: dict[str, Any]) -> Any:
    stand_in(monkeypatch, tmp_path, patch={"recheck-1-1": patch})
    assert confirm_module().confirm(ready(tmp_path / "hunts", PLANTED)).findings
    now = open_scenario(tmp_path / "hunts", PLANTED, existing=True)
    error = refused(confirm_module().recheck, now)
    assert len(rows(now, "recheck-1-1")) == 30
    return error


@pytest.mark.parametrize("patch", FORMS)
def test_recheck_reads_a_refusal_as_no_answer_in_one_set_of_words(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                  patch: dict[str, Any]) -> None:
    empty = _recheck_refusal(tmp_path / "empty", monkeypatch, {"stdout": "", "exit": 1})
    error = _recheck_refusal(tmp_path / "form", monkeypatch, patch)
    assert error.reason == empty.reason == "trace answer"
    assert str(error) == str(empty)


@pytest.mark.parametrize("verdict", ["refuse", "Refused", "error"])
def test_another_verdict_word_is_still_no_document_break_can_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                   verdict: str) -> None:
    """Only the two words are a refusal: any other short document is one Break cannot read."""
    empty = _confirm_refusal(tmp_path / "empty", monkeypatch, {"stdout": "", "exit": 1})
    error = _confirm_refusal(tmp_path / "form", monkeypatch, {"stdout": _document(verdict), "exit": 1})
    assert error.reason == "trace answer"
    assert str(error).replace(str(tmp_path / "form"), "") != str(empty).replace(str(tmp_path / "empty"), "")


def test_the_probe_still_takes_only_a_document_it_can_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Before any run, Break's probe of Trace asks for a whole answer: a refusal there is the wrong schema."""
    stand_in(monkeypatch, tmp_path, patch={"*": {"stdout": _document("refused"), "exit": 1}})
    h = ready(tmp_path / "hunts", PLANTED)
    runs = h.target.runs
    assert refused(confirm_module().confirm, h).reason == "trace schema"
    assert h.target.runs == runs
    assert not (Path(h.folder) / "confirm.json").exists()
