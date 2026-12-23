"""A refusal of `poisson_break.reapply` that comes from the catalogue's own `ChangeError` carries it as `__cause__`.

Held here:
- A name the catalogue does not read (`bad condition`), when the wrapper is made, carries the `ChangeError` the
  catalogue raised for it, and the refusal's line says what that error says. A name that is not text, and the
  empty name, which is the control, are this module's own refusals and carry none.
- A surface this version does not have (`unknown change`, when the wrapper is made) and a fault word the catalogue
  still does not hold at the call (`unknown change`, from the call) each carry the `ChangeError` the catalogue
  raised for the name, whose nearest name is the refusal's `suggestion`. The line for an unknown surface lists the
  surfaces there are.
- A tool the settings refuse (`tool refused`) carries the `ToolRefused` whose line and `change` hold the change as it
  was written, a fault word the catalogue does not hold included.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests import reapply_targets as targets
from tests.reapply_support import DESK_SETTINGS, apply_module, case, changes, desk_settings, reapply, records, refusal


@pytest.fixture(autouse=True)
def _clean() -> None:
    targets.reset()


@pytest.fixture
def desk(tmp_path: Path) -> Path:
    return desk_settings(tmp_path / "desk")


def _the_catalogue_s(cause: Any) -> Any:
    assert isinstance(cause, changes().ChangeError), repr(cause)
    return cause


def _said(cause: Any) -> str:
    """The catalogue's line without its "did you mean" ending."""
    text = str(cause)
    if cause.suggestion is not None:
        text = text.removesuffix(f'; did you mean "{cause.suggestion}"')
    return text


@pytest.mark.parametrize("condition", [
    "tool:lookup_order=timeout",
    "tool:lookup_order#1=timeout + ",
    " + tool:lookup_order#1=timeout",
    "lookup_order#1=timeout",
    "tool:x=timeout + input:typos",
    "tool:lookup_order#one=timeout",
])
def test_a_name_the_catalogue_does_not_read_carries_its_change_error(desk: Path, condition: str) -> None:
    error = refusal(reapply().conditioned, targets.desk, condition, settings=desk)
    assert error.reason == "bad condition"
    cause = _the_catalogue_s(error.__cause__)
    assert _said(cause) in str(error)
    assert error.suggestion is None


@pytest.mark.parametrize("condition", [5, None, b"tool:lookup_order#1=timeout", ""])
def test_a_name_that_is_not_text_and_the_empty_name_carry_none(desk: Path, condition: Any) -> None:
    error = refusal(reapply().conditioned, targets.desk, condition, settings=desk)
    assert error.reason == "bad condition"
    assert error.__cause__ is None


def test_an_unknown_surface_when_made_carries_its_change_error(desk: Path) -> None:
    error = refusal(reapply().conditioned, targets.desk, "tools:lookup_order#1=timeout", settings=desk)
    assert error.reason == "unknown change"
    cause = _the_catalogue_s(error.__cause__)
    assert error.suggestion == cause.suggestion == "tool:lookup_order#1=timeout"


@pytest.mark.parametrize(("condition", "suggestion"), [
    ("tool:lookup_order#1=timout", "tool:lookup_order#1=timeout"),
    ("tool:lookup_order#1=lost_write", None),
])
def test_a_fault_word_still_unknown_at_the_call_carries_its_change_error(desk: Path, condition: str,
                                                                        suggestion: str | None) -> None:
    wrapped = reapply().conditioned(targets.desk, condition, settings=desk)
    error = refusal(wrapped, case("lookup_order"), 1)
    assert error.reason == "unknown change"
    cause = _the_catalogue_s(error.__cause__)
    assert error.suggestion == cause.suggestion == suggestion
    assert targets.CALLED == []


@pytest.mark.parametrize(("condition", "written"), [
    ("tool:nobody#1=my_fault", "tool:nobody#1=my_fault"),
    ("tool:nobody#1-1=my_fault", "tool:nobody#1-1=my_fault"),
    ("tool:lookup_order#1=my_fault + tool:nobody~0.50=other_fault", "tool:nobody~0.50=other_fault"),
    ("tool:nobody#1=error", "tool:nobody#1=error"),
])
def test_the_cause_of_a_refused_tool_names_the_change_as_it_was_written(desk: Path, condition: str,
                                                                        written: str) -> None:
    error = refusal(reapply().conditioned, targets.desk, condition, settings=desk)
    assert (error.reason, error.tool) == ("tool refused", "nobody")
    cause = error.__cause__
    assert isinstance(cause, apply_module().ToolRefused)
    assert (cause.tool, cause.change) == ("nobody", written)
    assert str(cause) == str(error) and str(error).startswith(f'"{written}" names "nobody"')


def test_a_waiting_fault_on_a_tool_that_is_off_is_named_as_written_in_the_cause(tmp_path: Path) -> None:
    text = DESK_SETTINGS.replace('check_policy = "read"', 'check_policy = "off"')
    error = refusal(reapply().conditioned, targets.desk, "tool:check_policy#*=my_fault",
                    settings=desk_settings(tmp_path, text))
    assert error.reason == "tool refused"
    assert error.__cause__.change == "tool:check_policy#*=my_fault" and str(error.__cause__) == str(error)


@pytest.mark.parametrize("condition", ["tools:lookup_order#1=timeout", "tools:lookup_order#0=timeout",
                                       "https://example.com?a=1"])
def test_the_line_for_an_unknown_surface_lists_the_ones_there_are(desk: Path, condition: str) -> None:
    error = refusal(reapply().conditioned, targets.desk, condition, settings=desk)
    assert error.reason == "unknown change"
    assert "a change starts with tool, input, user, model or env" in str(error)
    assert records().SURFACES == ("tool", "input", "user", "model", "env")
