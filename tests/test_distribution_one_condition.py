"""What one condition of a mix file may not hold, each refused in one line when the file is read.

- a call range that ends past the settings' `max_call`: the fault would land on calls the settings leave alone;
- two changes that can fall on the same call of one tool: only the first lands there, so the file would say one thing
  and the runs do another. A call, a range, every call and a by-rate change are each held to the calls they can reach;
- two values of one setting: the request holds one;
- one change written twice in one key.

Beside each, the nearest condition that is read.
"""

from __future__ import annotations

import pytest

from tests.distribution_support import document, mix_text, refusal, settings_allow

TIERS = {"tier": ["free", "pro"], "region": ["eu"]}


def said_of(name: str, **settings: object) -> str:
    return refusal(mix_text({"input:typos": "1", name: "1"}), on=settings_allow(**settings) if settings else None)


def read(name: str, **settings: object) -> None:
    from tests.distribution_support import read as loaded

    held = loaded(mix_text({"input:typos": "1", name: "1"}), on=settings_allow(**settings) if settings else None)
    assert name in [one["condition"] for one in held["entries"]]


@pytest.mark.parametrize("name", [
    "tool:lookup_order#1-10=timeout",
    "tool:lookup_order#3-4=timeout",
    "tool:lookup_order#2-99999999999999999999999999999999=error",
    "input:typos + tool:lookup_order#1-4=error",
])
def test_a_call_range_that_ends_past_max_call_is_refused(name: str) -> None:
    said = said_of(name, max_call=3)
    assert "max_call of 3" in said and "tool:lookup_order#" in said


@pytest.mark.parametrize("name", ["tool:lookup_order#1-3=timeout", "tool:lookup_order#2-3=timeout",
                                  "tool:lookup_order#3=timeout", "tool:lookup_order#*=timeout"])
def test_a_range_within_max_call_and_every_call_are_read(name: str) -> None:
    read(name, max_call=3)


SAME_CALL = [
    "tool:a#1=error + tool:a#1=timeout",
    "tool:a#*=error + tool:a#2=timeout",
    "tool:a#*=error + tool:a#*=timeout",
    "tool:a#1-3=error + tool:a#3=timeout",
    "tool:a#1-2=error + tool:a#2-3=timeout",
    "tool:a#2=timeout + tool:a~0.5=error",
    "tool:a#*=error + tool:a~0.5=timeout",
    "tool:a#1-2=error + tool:a~0.5=timeout",
    "input:typos + tool:a#1=error + tool:a#1=timeout + tool:search#1=error",
]


@pytest.mark.parametrize("name", SAME_CALL)
def test_two_changes_that_can_fall_on_the_same_call_of_one_tool_are_refused(name: str) -> None:
    said = refusal(mix_text({"input:padded": "1", name: "1"}))
    assert name in said and '"a"' in said and "same call" in said


@pytest.mark.parametrize("name", [
    "tool:a#1=error + tool:a#2=timeout",
    "tool:a#1-2=error + tool:a#3=timeout",
    "tool:a#1=error + tool:search#1=timeout",
    "tool:a#1=error + tool:search~0.5=timeout",
    "tool:a~0.2=timeout + tool:search~0.03=error",
])
def test_changes_that_cannot_meet_on_one_call_are_read(name: str) -> None:
    assert name in [one["condition"] for one in document({"input:padded": "1", name: "1"})["entries"]]


@pytest.mark.parametrize("name", ["env:tier=free + env:tier=pro", "env:tier=free + env:tier=pro + input:padded"])
def test_two_values_of_one_setting_are_refused(name: str) -> None:
    said = said_of(name, env=TIERS)
    assert name in said and '"tier"' in said


def test_values_of_two_settings_are_read() -> None:
    read("env:region=eu + env:tier=free", env=TIERS)


@pytest.mark.parametrize("name, twice", [
    ("tool:a~0.1=error + tool:a~0.1=error", "tool:a~0.1=error"),
    ("tool:a~0.3=error + tool:a~0.30=error", "tool:a~0.3=error"),
    ("tool:a#2=error + tool:a#2-2=error", "tool:a#2=error"),
    ("input:padded + input:padded", "input:padded"),
    ("tool:a#1=error + input:padded + tool:a#1=error", "tool:a#1=error"),
])
def test_one_change_written_twice_in_one_key_is_refused(name: str, twice: str) -> None:
    said = refusal(mix_text({"input:typos": "1", name: "1"}))
    assert name in said and twice in said and "twice" in said
