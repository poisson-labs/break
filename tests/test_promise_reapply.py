"""What `poisson_break.reapply` makes public is listed on the reference, and the code has exactly that.

The reference's section "Re-applying a condition around one run" is the page another runner builds against. This
file holds the page and the code to each other, name by name and key by key:

- the module's names are its `__all__`; `REAPPLIED_SCHEMA` and `REAPPLIED_KEY` are named with their values;
- a `Conditioned` has `condition`, `last` and `reached`, the last two `None` before the first call;
- a `Reapplied` has the seven fields the page lists, `to_dict()` gives them as keys in that order, and each of its
  `changes` and `calls` has the keys the page lists, as `poisson_break.records.Applied` and `Call`;
- a `Chosen` has the ten fields the page lists, `finding` among them; `why_not` is `None` or one of the three words
  the page gives, and `seed_from` is `None` exactly when `seed` is;
- a `ReapplyError` has `reason`, `suggestion` and `tool`, and its `__cause__` is what the page says it is.
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path
from typing import Any

import pytest

from tests import reapply_targets as targets
from tests.conftest import REPO
from tests.reapply_support import (
    LAB_FINDING,
    apply_module,
    case,
    changes,
    desk_settings,
    finding_text,
    hunt_folder,
    reapply,
    records,
    refusal,
    settings_module,
)
from tests.test_release_words import hits

PAGE = REPO / "docs" / "reference.md"
SECTION = "Re-applying a condition around one run"

NAMES = ["conditioned", "Conditioned", "Reapplied", "chosen", "Chosen", "ReapplyError", "REAPPLIED_SCHEMA",
         "REAPPLIED_KEY"]
WRAPPER = ["condition", "last", "reached"]
RECORD = ["schema", "condition", "seed", "changes", "calls", "landed", "limits"]
APPLIED = ["surface", "tool", "fault", "call", "applied", "applied_call"]
CALL = ["tool", "call", "change", "real_ran"]
CHOSEN = ["finding", "hunt", "condition", "cases", "judged_by", "case", "seed", "seed_from", "pinnable", "why_not"]
WHY_NOT = ["bad condition", "not a tool change", "unknown change"]
ERROR = ["reason", "suggestion", "tool"]


@pytest.fixture(autouse=True)
def _clean() -> None:
    targets.reset()


def _section() -> str:
    text = PAGE.read_text(encoding="utf-8")
    found = re.search(rf"^## {re.escape(SECTION)}\n(.*?)(?=^## )", text, re.MULTILINE | re.DOTALL)
    assert found is not None, f"the reference has no section {SECTION!r}"
    return re.sub(r"\s+", " ", found.group(1))


def _sentence(lead: str) -> str:
    found = re.search(rf"{re.escape(lead)}(.*?)\.(?: |$)", _section())
    assert found is not None, lead
    return found.group(1)


def _listed(lead: str) -> list[str]:
    """The backticked names of the sentence that starts with ``lead``."""
    return re.findall(r"`([A-Za-z_]+)`", _sentence(lead))


def _public(cls: type) -> list[str]:
    return sorted(name for name in vars(cls) if not name.startswith("_"))


# ---------------------------------------------------------------------------
# the module's names
# ---------------------------------------------------------------------------


def test_every_public_name_of_the_module_is_on_the_page() -> None:
    module = reapply()
    assert list(module.__all__) == NAMES
    section = _section()
    for name in NAMES:
        assert f"`{name}`" in section, name


def test_the_two_constants_are_named_with_their_values() -> None:
    module = reapply()
    assert module.REAPPLIED_SCHEMA == "poisson_break.reapplied/1"
    assert module.REAPPLIED_KEY == "poisson_break_reapplied"
    assert "`REAPPLIED_SCHEMA` is the shape's name, `poisson_break.reapplied/1`" in _section()
    assert ("`REAPPLIED_KEY` is the key a returned Episode's `meta` holds the record under, "
            "`poisson_break_reapplied`") in _section()


def test_the_lines_the_section_holds_say_no_word_break_may_not_say() -> None:
    assert hits(_section()) == []


# ---------------------------------------------------------------------------
# the wrapper
# ---------------------------------------------------------------------------


def test_the_page_lists_the_wrapper_s_attributes_and_the_code_has_exactly_those() -> None:
    assert _listed("A `Conditioned` has") == WRAPPER
    assert _public(reapply().Conditioned) == sorted(WRAPPER)


def test_last_and_reached_are_none_before_the_first_call_and_set_after_it(tmp_path: Path) -> None:
    wrapped = reapply().conditioned(targets.desk, "tool:lookup_order#1=timeout", settings=desk_settings(tmp_path))
    assert wrapped.condition == "tool:lookup_order#1=timeout"
    assert wrapped.last is None and wrapped.reached is None
    wrapped(case("lookup_order"), 1)
    assert type(wrapped.last).__name__ == "Reapplied"
    assert wrapped.reached and all(isinstance(one, apply_module().Reached) for one in wrapped.reached)
    assert "Before the first call both are `None`" in _section()


def test_the_page_says_prepare_registers_a_fault_of_your_own_and_when_reached_is_found() -> None:
    section = _section()
    assert ("When the target imports the agent inside itself and the condition names a fault of your own, `prepare` "
            "has to import the module that registers the fault") in section
    assert "so import the module that registers it in `prepare`" in _sentence("`unknown change` is a name")
    assert "so a `wrap` line that ran inside the target counts" in _sentence("as the latest call found them")


def test_the_page_says_the_settings_folder_stays_on_the_import_path() -> None:
    assert "The folder stays on the path, and the tools stay wrapped, for the life of the process" in _section()


# ---------------------------------------------------------------------------
# the record
# ---------------------------------------------------------------------------


def test_the_page_lists_the_record_s_fields_and_its_elements_keys() -> None:
    assert _listed("A `Reapplied` has") == RECORD
    assert _listed("Each of its `changes` has") == APPLIED
    assert _listed("Each of its `calls` has") == CALL
    section = _section()
    assert "`poisson_break.records.Applied`" in section
    assert "`poisson_break.records.Call`" in section


def test_the_record_and_its_elements_have_exactly_the_listed_fields_and_keys(tmp_path: Path) -> None:
    module = reapply()
    assert [field.name for field in dataclasses.fields(module.Reapplied)] == RECORD
    assert [field.name for field in dataclasses.fields(records().Applied)] == APPLIED
    assert [field.name for field in dataclasses.fields(records().Call)] == CALL

    wrapped = module.conditioned(targets.desk, "tool:lookup_order#1=timeout + tool:check_policy~0.5=error",
                                 settings=desk_settings(tmp_path))
    wrapped(case("lookup_order", "lookup_order"), 3)
    record = wrapped.last
    assert all(isinstance(one, records().Applied) for one in record.changes)
    assert all(isinstance(one, records().Call) for one in record.calls)
    plain = record.to_dict()
    assert list(plain) == RECORD
    assert plain["schema"] == module.REAPPLIED_SCHEMA
    assert len(plain["changes"]) == 2 and len(plain["calls"]) == 2
    assert all(list(one) == APPLIED for one in plain["changes"])
    assert all(list(one) == CALL for one in plain["calls"])
    by_tool = {one["tool"]: one for one in plain["changes"]}
    assert (by_tool["lookup_order"]["call"], by_tool["lookup_order"]["applied_call"]) == ("#1", 1)
    assert (by_tool["check_policy"]["call"], by_tool["check_policy"]["applied_call"]) == ("~0.5", None)
    assert [(one["call"], one["change"], one["real_ran"]) for one in plain["calls"]] == [
        (1, "tool:lookup_order#1=timeout", False), (2, None, True)]
    assert isinstance(plain["limits"], list)


# ---------------------------------------------------------------------------
# chosen
# ---------------------------------------------------------------------------


def test_the_page_lists_chosen_s_fields_and_the_code_has_exactly_those() -> None:
    assert _listed("A `Chosen` has") == CHOSEN
    assert [field.name for field in dataclasses.fields(reapply().Chosen)] == CHOSEN


def test_the_page_gives_why_not_s_words_and_seed_from_s_none() -> None:
    assert re.findall(r"`([a-z ]+)`", _sentence("`why_not` is `None` when it does, and otherwise the reason:")) \
        == WHY_NOT
    assert "With no seed, `seed` and `seed_from` are both `None`" in _section()


def test_the_page_says_when_a_finding_on_a_fault_of_your_own_is_not_pinnable() -> None:
    assert ("in a process that has not imported it a finding on that fault has `pinnable` false and `why_not` `unknown "
            "change`, though `conditioned` takes the condition there") in _section()


@pytest.mark.parametrize(("condition", "why_not"), [
    ("tool:lookup_order#1=timeout", None),
    ("tool:lookup_order=timeout", "bad condition"),
    ("input:typos", "not a tool change"),
    ("tools:lookup_order#1=timeout", "unknown change"),
    ("tool:lookup_order#1=lost_write", "unknown change"),
])
def test_why_not_is_none_or_one_of_the_three_words(tmp_path: Path, condition: str, why_not: str | None) -> None:
    path = tmp_path / "finding.toml"
    path.write_text(finding_text(condition=condition), encoding="utf-8")
    got = reapply().chosen(path)
    assert got.why_not == why_not
    assert got.pinnable is (why_not is None)


@pytest.mark.parametrize(("rows", "given"), [
    ([("k1", 10, "failed")], None),
    ([("k1", 10, "ok")], None),
    ([("k2", 20, "ok")], None),
    ([("k1", 10, "ok")], "k3"),
    ([], None),
])
def test_seed_from_is_none_exactly_when_seed_is(tmp_path: Path, rows: list[Any], given: str | None) -> None:
    path = hunt_folder(tmp_path, rows)
    got = reapply().chosen(path, case=given) if given is not None else reapply().chosen(path)
    assert (got.seed is None) == (got.seed_from is None)
    alone = tmp_path / "alone.toml"
    alone.write_text(LAB_FINDING, encoding="utf-8")
    assert (reapply().chosen(alone).seed, reapply().chosen(alone).seed_from) == (None, None)


# ---------------------------------------------------------------------------
# the refusal
# ---------------------------------------------------------------------------


def test_the_page_lists_the_refusal_s_attributes_and_the_code_has_exactly_those() -> None:
    assert _listed("A `ReapplyError` has") == ERROR
    error = reapply().ReapplyError("one line", reason="tool refused", tool="lookup_order")
    assert sorted(vars(error)) == sorted(ERROR)
    assert (error.reason, error.suggestion, error.tool) == ("tool refused", None, "lookup_order")


def test_the_refusal_s_cause_is_what_the_page_says(tmp_path: Path) -> None:
    module = reapply()
    section = _section()
    for named in ("`ChangeError`", "`SettingsError`", "`ToolRefused`", "`__cause__`"):
        assert named in section, named
    desk = desk_settings(tmp_path / "desk")

    bad = refusal(module.conditioned, targets.desk, "tool:lookup_order=timeout", settings=desk)
    assert isinstance(bad.__cause__, changes().ChangeError)
    unknown = refusal(module.conditioned, targets.desk, "tools:lookup_order#1=timeout", settings=desk)
    assert isinstance(unknown.__cause__, changes().ChangeError)
    assert unknown.suggestion == "tool:lookup_order#1=timeout"
    missing = refusal(module.conditioned, targets.desk, "tool:lookup_order#1=timeout",
                      settings=tmp_path / "nowhere" / "break.toml")
    assert missing.reason == "no settings"
    assert isinstance(missing.__cause__, settings_module().SettingsError)
    refused = refusal(module.conditioned, targets.desk, "tool:send_mail#1=timeout", settings=desk)
    assert refused.reason == "tool refused"
    assert isinstance(refused.__cause__, apply_module().ToolRefused)
    assert refused.tool == "send_mail"
